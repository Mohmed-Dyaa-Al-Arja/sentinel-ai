"""Cancel, Members and Google SSO: the three features added after the front-end merge."""
import uuid

import pytest

from tests.conftest import make_user
from tests.test_scans import start


# ------------------------------------------------------------------ cancel
def _fake_scan(scan_id, project_id, project_path, scan_profile, progress, **kw):
    from app.db.session import SessionLocal
    from app.models import Scan
    on_partial, should_cancel = kw["on_partial"], kw["should_cancel"]
    progress("running semgrep", 30, ["scan_code"])
    on_partial(
        [{"id": "semgrep:py-eval:app.py:5", "title": "Potential issue: eval()", "severity": "HIGH",
          "source_tool": "semgrep", "category": "SAST", "cwe": "CWE-95", "file_path": "app.py",
          "line_start": 5, "line_end": 5, "evidence": "eval(x)", "recommendation": "avoid eval"}],
        [{"tool_name": "semgrep", "status": "success", "reason": "SAST", "findings_count": 1,
          "started_at": None, "finished_at": None}])
    db = SessionLocal()  # the user presses Cancel while the scan is still running
    row = db.get(Scan, uuid.UUID(scan_id))
    row.cancel_requested = True
    db.commit()
    db.close()
    assert should_cancel() is True
    return {"status": "cancelled", "findings": [], "tool_executions": [
        {"tool_name": "osv", "status": "skipped", "reason": "cancelled by the user", "findings_count": 0,
         "started_at": None, "finished_at": None}]}


def test_cancel_mid_scan_keeps_findings_and_report(client, auth, project_id, monkeypatch):
    from app.services import agent_client
    monkeypatch.setattr(agent_client, "run_scan", _fake_scan)
    sid = start(client, auth, project_id)
    s = client.get(f"/api/v1/scans/{sid}", headers=auth).json()
    assert s["status"] == "cancelled"
    assert s["findings_count"] == 1  # what landed before the cancel is kept
    assert {t["tool_name"]: t["status"] for t in s["tool_executions"]} == {"semgrep": "success", "osv": "skipped"}
    assert s["report_id"]  # partial report so the results are readable
    assert client.get("/api/v1/findings", headers=auth).json()["total"] == 1


def test_cancel_endpoint_rules(client, auth, project_id):
    from app.db.session import SessionLocal
    from app.models import Scan
    db = SessionLocal()
    sid = uuid.uuid4()
    pid = uuid.UUID(project_id)
    db.add(Scan(id=sid, project_id=pid, scan_type="quick", status="running", current_step="running semgrep"))
    db.commit()
    db.close()
    r = client.post(f"/api/v1/scans/{sid}/cancel", headers=auth)
    assert r.status_code == 202 and r.json()["status"] == "cancelling"
    db = SessionLocal()
    assert db.get(Scan, sid).cancel_requested is True
    row = db.get(Scan, sid)
    row.status = "completed"
    db.commit()
    db.close()
    assert client.post(f"/api/v1/scans/{sid}/cancel", headers=auth).status_code == 409
    other = make_user(client, "b@example.com")
    assert client.post(f"/api/v1/scans/{sid}/cancel", headers=other).status_code == 404


# ------------------------------------------------------------------ members
def test_members_list_roles_and_removal(client, auth):
    other_headers = make_user(client, "b@example.com")
    me = client.get("/api/v1/auth/me", headers=auth).json()
    them = client.get("/api/v1/auth/me", headers=other_headers).json()
    d = client.get("/api/v1/members", headers=auth).json()
    assert d["total"] == 2 and d["can_manage"] is True  # first account owns the workspace
    roles = {m["email"]: m["role"] for m in d["members"]}
    assert roles[me["email"]] == "owner" and roles[them["email"]] == "member"
    row = next(m for m in d["members"] if m["email"] == them["email"])
    assert row["joined_at"] and row["last_active_at"] and row["is_self"] is False
    assert row["projects_count"] == 0 and row["scans_count"] == 0
    assert next(m for m in d["members"] if m["is_self"])["id"] == me["id"]

    assert client.delete(f"/api/v1/members/{them['id']}", headers=other_headers).status_code == 403
    assert client.delete(f"/api/v1/members/{me['id']}", headers=auth).status_code == 400
    assert client.delete(f"/api/v1/members/{them['id']}", headers=auth).status_code == 204
    assert client.get("/api/v1/members", headers=auth).json()["total"] == 1
    assert client.get("/api/v1/auth/me", headers=other_headers).status_code == 401  # account is gone


def test_removing_a_member_removes_their_projects(client, auth, project_id):
    other = make_user(client, "b@example.com")
    pid = client.post("/api/v1/projects/upload", headers=other, data={"name": "theirs"},
                      files={"file": ("x.zip", __import__("tests.conftest", fromlist=["make_zip"]).make_zip({"a.py": "x"}), "application/zip")}).json()["project_id"]
    owner = client.get("/api/v1/auth/me", headers=auth).json()
    member = client.get("/api/v1/auth/me", headers=other).json()
    assert client.delete(f"/api/v1/members/{member['id']}", headers=auth).status_code == 204
    from app.db.session import SessionLocal
    from app.models import Project
    db = SessionLocal()
    assert db.get(Project, uuid.UUID(pid)) is None
    db.close()
    assert owner["role"] == "owner"


# ------------------------------------------------------------------ google sso
def test_google_disabled_says_exactly_what_is_missing(client):
    st = client.get("/api/v1/auth/google/status").json()
    assert st["enabled"] is False
    assert "GOOGLE_CLIENT_ID" in st["reason"] and "GOOGLE_CLIENT_SECRET" in st["reason"]
    r = client.get("/api/v1/auth/google/login", follow_redirects=False)
    assert r.status_code == 400 and "GOOGLE_CLIENT_ID" in r.json()["detail"]


def test_google_login_redirects_when_configured(client, monkeypatch):
    from app.core.config import get_settings
    s = get_settings()
    monkeypatch.setattr(s, "google_client_id", "test-client-id.apps.googleusercontent.com")
    monkeypatch.setattr(s, "google_client_secret", "test-secret")
    assert client.get("/api/v1/auth/google/status").json()["enabled"] is True
    r = client.get("/api/v1/auth/google/login", follow_redirects=False)
    assert r.status_code == 307
    loc = r.headers["location"]
    assert loc.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    assert "client_id=test-client-id" in loc and "state=" in loc
    assert "redirect_uri=http%3A%2F%2Flocalhost%3A8000%2Fapi%2Fv1%2Fauth%2Fgoogle%2Fcallback" in loc
    assert "scope=openid+email+profile" in loc


def test_google_callback_creates_then_reuses_user(client, monkeypatch):
    from app.api.v1.endpoints import sso
    from app.core.config import get_settings
    s = get_settings()
    monkeypatch.setattr(s, "google_client_id", "cid")
    monkeypatch.setattr(s, "google_client_secret", "secret")
    monkeypatch.setattr(s, "frontend_url", "http://localhost:5173")

    class R:
        def __init__(self, payload, code=200):
            self._p, self.status_code = payload, code
            self.text = str(payload)
        def json(self): return self._p
        def raise_for_status(self):
            if self.status_code >= 400:
                raise sso.httpx.HTTPStatusError("boom", request=None, response=self)

    info = {"sub": "google-sub-1", "email": "google.user@example.com", "name": "Google User", "picture": "https://x/a.png"}
    monkeypatch.setattr(sso.httpx, "post", lambda *a, **k: R({"access_token": "ya29.fake"}))
    monkeypatch.setattr(sso.httpx, "get", lambda *a, **k: R(info))

    state = client.get("/api/v1/auth/google/login", follow_redirects=False).headers["location"].split("state=")[1].split("&")[0]
    r = client.get(f"/api/v1/auth/google/callback?code=abc123&state={state}", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("http://localhost:5173/auth/callback?token=")
    token = r.headers["location"].split("token=")[1]
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).json()
    assert me["email"] == "google.user@example.com" and me["role"] == "owner"

    state2 = client.get("/api/v1/auth/google/login", follow_redirects=False).headers["location"].split("state=")[1].split("&")[0]
    token2 = client.get(f"/api/v1/auth/google/callback?code=abc123&state={state2}", follow_redirects=False).headers["location"].split("token=")[1]
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token2}"}).json()["id"] == me["id"]
    assert client.get("/api/v1/members", headers={"Authorization": f"Bearer {token2}"}).json()["total"] == 1


def test_google_callback_rejects_bad_state_and_reports_google_error(client, monkeypatch):
    from app.api.v1.endpoints import sso
    from app.core.config import get_settings
    s = get_settings()
    monkeypatch.setattr(s, "google_client_id", "cid")
    monkeypatch.setattr(s, "google_client_secret", "secret")
    assert client.get("/api/v1/auth/google/callback?code=abc123&state=forged").status_code == 400

    class Bad:
        status_code = 400
        text = '{"error":"invalid_grant"}'
        def json(self): return {"error": "invalid_grant"}
        def raise_for_status(self): raise sso.httpx.HTTPStatusError("bad", request=None, response=self)
    monkeypatch.setattr(sso.httpx, "post", lambda *a, **k: Bad())
    state = client.get("/api/v1/auth/google/login", follow_redirects=False).headers["location"].split("state=")[1].split("&")[0]
    r = client.get(f"/api/v1/auth/google/callback?code=abc123&state={state}")
    assert r.status_code == 400 and "redirect URI" in r.json()["detail"]


# ------------------------------------------------------------------ provider errors
def test_gemini_default_model_is_current():
    from app.api.v1.endpoints.settings import DEFAULT_MODELS
    assert DEFAULT_MODELS["gemini"] == "gemini-3.8-flash"


def test_probe_shows_googles_own_message(client, auth, monkeypatch):
    from app.api.v1.endpoints import settings as settings_ep

    class R:
        status_code = 404
        text = '{"error": {"code": 404, "message": "models/gemini-2.5-flash is not found for API version v1beta", "status": "NOT_FOUND"}}'
        def json(self): return {"error": {"code": 404, "message": "models/gemini-2.5-flash is not found for API version v1beta", "status": "NOT_FOUND"}}

    class C:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def post(self, *a, **k): return R()
    monkeypatch.setattr(settings_ep.httpx, "Client", C)
    r = client.post("/api/v1/settings/llm-key/test", headers=auth,
                    json={"provider": "gemini", "api_key": "AIza-not-a-real-key", "model": "gemini-2.5-flash"})
    body = r.json()
    assert body["ok"] is False
    assert "models/gemini-2.5-flash is not found for API version v1beta" in body["message"]
    assert client.get("/api/v1/settings/llm-key/defaults", headers=auth).json()["default_models"]["gemini"] == "gemini-3.8-flash"
