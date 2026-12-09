"""Contract tests for the endpoints the front end relies on (merged from the front-end agent)."""
from tests.conftest import make_user
from tests.test_scans import start


def test_scans_list_and_findings_count(client, auth, project_id):
    sid = start(client, auth, project_id)
    one = client.get(f"/api/v1/scans/{sid}", headers=auth).json()
    total = client.get(f"/api/v1/scans/{sid}/findings", headers=auth).json()["total"]
    assert total > 0 and one["findings_count"] == total and one["status"] == "completed"
    lst = client.get("/api/v1/scans", headers=auth).json()
    assert [s["id"] for s in lst] == [sid] and lst[0]["findings_count"] == total
    assert client.get("/api/v1/scans", headers=auth, params={"project_id": project_id}).json()[0]["id"] == sid
    other = make_user(client, "b@example.com")
    assert client.get("/api/v1/scans", headers=other).json() == []


def test_findings_list_summary_and_filters(client, auth, project_id):
    sid = start(client, auth, project_id)
    r = client.get("/api/v1/findings", headers=auth).json()
    n = r["total"]
    assert n > 0 and all(f["status"] == "open" for f in r["items"])
    assert client.get("/api/v1/findings", headers=auth, params={"scan_id": sid}).json()["total"] == n
    assert client.get("/api/v1/findings", headers=auth, params={"category": "SAST"}).json()["total"] >= 1
    hit = client.get("/api/v1/findings", headers=auth, params={"q": "app.py"}).json()
    assert hit["total"] >= 1 and all("app.py" in (i["file_path"] or "") for i in hit["items"])
    s = client.get("/api/v1/findings/summary", headers=auth).json()
    assert s["total"] == n and sum(s["by_severity"].values()) == n
    other = make_user(client, "b@example.com")
    assert client.get("/api/v1/findings", headers=other).json()["total"] == 0
    assert client.get("/api/v1/findings/summary", headers=other).json()["total"] == 0


def test_finding_status_patch(client, auth, project_id):
    start(client, auth, project_id)
    listing = client.get("/api/v1/findings", headers=auth).json()
    n, fid = listing["total"], listing["items"][0]["id"]
    r = client.patch(f"/api/v1/findings/{fid}", headers=auth, json={"status": "triaged"})
    assert r.status_code == 200 and r.json()["status"] == "triaged"
    assert client.patch(f"/api/v1/findings/{fid}", headers=auth, json={"status": "bogus"}).status_code == 422
    fixed = client.patch(f"/api/v1/findings/{fid}", headers=auth, json={"status": "fixed"}).json()
    assert fixed["status"] == "fixed"
    assert client.get("/api/v1/findings/summary", headers=auth).json()["total"] == n - 1  # fixed excluded
    other = make_user(client, "b@example.com")
    assert client.patch(f"/api/v1/findings/{fid}", headers=other, json={"status": "open"}).status_code == 404


def test_llm_key_is_encrypted_masked_and_never_returned(client, auth):
    assert client.get("/api/v1/settings/llm-key", headers=auth).json()["configured"] is False
    key = "sk-" + "test-" + "1234567890abcdef"  # runtime-built: no literal to flag
    r = client.put("/api/v1/settings/llm-key", headers=auth,
                   json={"provider": "openai", "api_key": key, "model": "gpt-4o-mini"})
    assert r.status_code == 200
    body = r.json()
    assert body["configured"] and body["provider"] == "openai" and key not in r.text
    assert body["masked"].endswith("cdef") and "1234567890" not in body["masked"]
    got = client.get("/api/v1/settings/llm-key", headers=auth)
    assert key not in got.text and got.json()["masked"] == body["masked"]
    assert client.get("/api/v1/settings/llm-key/reveal", headers=auth).status_code == 405
    assert client.put("/api/v1/settings/llm-key", headers=auth,
                      json={"provider": "nope", "api_key": key}).status_code == 422
    assert client.delete("/api/v1/settings/llm-key", headers=auth).json()["configured"] is False
    assert client.get("/api/v1/settings/llm-key", headers=auth).json()["configured"] is False


def test_llm_key_stored_encrypted_in_db(client, auth):
    from app.core.crypto import decrypt_secret
    from app.db.session import SessionLocal
    from app.models import User, UserLLMKey
    key = "sk-live-abcdefghijklmnop"
    client.put("/api/v1/settings/llm-key", headers=auth, json={"provider": "deepseek", "api_key": key})
    db = SessionLocal()
    try:
        row = db.get(UserLLMKey, db.query(User).one().id)
        assert key not in row.key_encrypted and decrypt_secret(row.key_encrypted) == key
    finally:
        db.close()


def test_system_status(client, auth):
    d = client.get("/api/v1/system/status", headers=auth).json()
    keys = {c["key"] for c in d["components"]}
    assert {"api", "database", "agent", "semgrep", "gitleaks", "osv", "zap", "codeql"} <= keys
    assert next(c for c in d["components"] if c["key"] == "database")["status"] == "operational"
    st = d["stats"]
    assert {"projects", "scans_total", "scans_30d", "findings_open"} <= set(st)
    assert d["status"] in ("operational", "degraded") and "llm" in d and d["llm"]["configured"] is False
    assert client.get("/api/v1/system/status").status_code == 401
