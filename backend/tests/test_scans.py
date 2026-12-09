import uuid
from tests.conftest import make_user


def start(client, auth, pid, t="full"):
    r = client.post("/api/v1/scans", headers=auth, json={"project_id": pid, "scan_type": t})
    assert r.status_code == 202, r.text
    return r.json()["scan_id"]


def test_scan_lifecycle_and_findings(client, auth, project_id):
    sid = start(client, auth, project_id)
    s = client.get(f"/api/v1/scans/{sid}", headers=auth).json()  # background task already ran in TestClient
    assert s["status"] == "completed" and s["progress"] == 100 and s["selected_tools"]
    assert {t["tool_name"] for t in s["tool_executions"]} == {"builtin-sast", "builtin-deps", "builtin-secrets"}
    f = client.get(f"/api/v1/scans/{sid}/findings", headers=auth).json()
    assert f["total"] >= 3
    secret = [x for x in f["items"] if x["category"] == "SECRETS"][0]
    assert "abcdef123456" not in (secret["evidence"] or "")  # masked
    assert client.get(f"/api/v1/findings/{secret['id']}", headers=auth).json()["id"] == secret["id"]


def test_filters_and_pagination(client, auth, project_id):
    sid = start(client, auth, project_id)
    base = f"/api/v1/scans/{sid}/findings"
    sast = client.get(base, headers=auth, params={"category": "sast"}).json()
    assert sast["total"] >= 1 and all(i["category"] == "SAST" for i in sast["items"])
    hi = client.get(base, headers=auth, params={"severity": "high"}).json()
    assert all(i["severity"] == "HIGH" for i in hi["items"])
    tool = client.get(base, headers=auth, params={"tool": "builtin-deps"}).json()
    assert tool["total"] == 1
    p = client.get(base, headers=auth, params={"page": 1, "page_size": 1}).json()
    assert len(p["items"]) == 1 and p["total"] > 1


def test_quick_profile_skips_sast(client, auth, project_id):
    sid = start(client, auth, project_id, "quick")
    s = client.get(f"/api/v1/scans/{sid}", headers=auth).json()
    assert "builtin-sast" not in s["selected_tools"]


def test_scan_isolation(client, auth, project_id):
    sid = start(client, auth, project_id)
    other = make_user(client, "b@example.com")
    assert client.get(f"/api/v1/scans/{sid}", headers=other).status_code == 404
    assert client.get(f"/api/v1/scans/{sid}/findings", headers=other).status_code == 404
    fid = client.get(f"/api/v1/scans/{sid}/findings", headers=auth).json()["items"][0]["id"]
    assert client.get(f"/api/v1/findings/{fid}", headers=other).status_code == 404


def test_scan_without_files_conflict(client, auth):
    pid = client.post("/api/v1/projects", headers=auth, json={"name": "empty"}).json()["id"]
    assert client.post("/api/v1/scans", headers=auth, json={"project_id": pid}).status_code == 409


def test_agent_failure_marks_failed(client, auth, project_id, monkeypatch):
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "agent_url", "http://127.0.0.1:1")
    sid = start(client, auth, project_id)
    s = client.get(f"/api/v1/scans/{sid}", headers=auth).json()
    assert s["status"] == "failed" and s["error_message"]


def test_scan_rejects_source_from_another_project(client, auth, project_id):
    import uuid

    from app.db.session import SessionLocal
    from app.models import ProjectSource

    other_project = client.post("/api/v1/projects", headers=auth, json={"name": "other-project"})
    assert other_project.status_code == 201, other_project.text
    other_id = uuid.UUID(other_project.json()["id"])
    source_id = uuid.uuid4()

    db = SessionLocal()
    try:
        db.add(ProjectSource(
            id=source_id, project_id=other_id, source_type="zip_upload", source_ref="other.zip"
        ))
        db.commit()
    finally:
        db.close()

    response = client.post(
        "/api/v1/scans", headers=auth,
        json={"project_id": project_id, "source_id": str(source_id), "scan_type": "quick"},
    )
    assert response.status_code == 404


def test_delete_scan_removes_results_but_keeps_audit(client, auth, project_id):
    from sqlalchemy import select

    from app.db.session import SessionLocal
    from app.models import AuditEvent, Finding, Report, Scan, ToolExecution

    sid = start(client, auth, project_id)
    response = client.delete(f"/api/v1/scans/{sid}", headers=auth)
    assert response.status_code == 204, response.text
    assert client.get(f"/api/v1/scans/{sid}", headers=auth).status_code == 404

    db = SessionLocal()
    try:
        assert db.scalar(select(Finding).where(Finding.scan_id == uuid.UUID(sid))) is None
        assert db.scalar(select(ToolExecution).where(ToolExecution.scan_id == uuid.UUID(sid))) is None
        assert db.scalar(select(Report).where(Report.scan_id == uuid.UUID(sid))) is None
        event = db.scalar(select(AuditEvent).where(AuditEvent.action == "scan.delete", AuditEvent.target_id == sid))
        assert event is not None
    finally:
        db.close()


def test_delete_scan_cannot_delete_another_users_scan(client, auth, project_id):
    sid = start(client, auth, project_id)
    other = make_user(client, "scan-delete-other@example.com")
    assert client.delete(f"/api/v1/scans/{sid}", headers=other).status_code == 404
    assert client.get(f"/api/v1/scans/{sid}", headers=auth).status_code == 200
