from tests.conftest import make_user
from tests.test_scans import start


def test_report_json_and_pdf(client, auth, project_id):
    sid = start(client, auth, project_id)
    rid = client.get(f"/api/v1/scans/{sid}", headers=auth).json()["report_id"]
    r = client.get(f"/api/v1/reports/{rid}", headers=auth).json()
    assert r["scan_id"] == sid and r["findings"] and "potential" in r["executive_summary"].lower()
    assert sum(r["summary"].values()) == len(r["findings"])
    assert {"ran", "found_nothing", "skipped", "failed"} <= set(r["tool_coverage"])
    assert client.get(f"/api/v1/reports/by-scan/{sid}", headers=auth).json()["id"] == rid
    pdf = client.get(f"/api/v1/reports/{rid}/export", headers=auth, params={"format": "pdf"})
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert "report-" in pdf.headers["content-disposition"]
    pdf_ar = client.get(f"/api/v1/reports/{rid}/export", headers=auth,
                        params={"format": "pdf", "lang": "ar"})
    assert pdf_ar.status_code == 200 and pdf_ar.content.startswith(b"%PDF")
    docx_ar = client.get(f"/api/v1/reports/{rid}/export", headers=auth,
                         params={"format": "docx", "lang": "ar"})
    assert docx_ar.status_code == 200 and docx_ar.content.startswith(b"PK")
    docx_en = client.get(f"/api/v1/reports/{rid}/export", headers=auth,
                         params={"format": "docx", "lang": "en"})
    assert docx_en.status_code == 200 and docx_en.content.startswith(b"PK")
    assert client.get(f"/api/v1/reports/{rid}/export", headers=auth,
                      params={"format": "pdf", "lang": "fr"}).status_code == 400
    assert client.get(f"/api/v1/reports/{rid}/export", headers=auth, params={"format": "xml"}).status_code == 400


def test_report_isolation(client, auth, project_id):
    sid = start(client, auth, project_id)
    rid = client.get(f"/api/v1/scans/{sid}", headers=auth).json()["report_id"]
    other = make_user(client, "b@example.com")
    assert client.get(f"/api/v1/reports/{rid}", headers=other).status_code == 404
    assert client.get(f"/api/v1/reports/by-scan/{sid}", headers=other).status_code == 404


def test_report_and_project_queries_reject_cross_project_finding_rows(client, auth, project_id):
    """A malformed finding row must never leak into another project's report or metrics."""
    import uuid

    from app.db.session import SessionLocal
    from app.models import Finding, User
    from app.services.project_rag import retrieve_user_context

    scan_id = start(client, auth, project_id)
    scan = client.get(f"/api/v1/scans/{scan_id}", headers=auth).json()
    report_id = scan["report_id"]
    before = client.get(f"/api/v1/reports/{report_id}", headers=auth).json()

    # Create a second project owned by the same user. A bad/legacy row then points
    # at Project B while referencing Project A's scan_id.
    second = client.post("/api/v1/projects", headers=auth, json={"name": "project-b"})
    assert second.status_code == 201, second.text
    second_project_id = uuid.UUID(second.json()["id"])

    db = SessionLocal()
    try:
        db.add(Finding(
            scan_id=uuid.UUID(scan_id), project_id=second_project_id,
            external_id="cross-project-regression-marker", title="MUST_NOT_LEAK_PROJECT_B_CROSSPROJECTMARKER",
            severity="CRITICAL", status="open", source_tool="test", category="SAST",
            description="cross-project isolation regression fixture",
        ))
        db.commit()
        owner = db.query(User).filter(User.email == "a@example.com").one()
        rag_context = retrieve_user_context(
            db, owner.id, "CROSSPROJECTMARKER", project_id=__import__("uuid").UUID(project_id)
        )
        assert "CROSSPROJECTMARKER" not in rag_context
    finally:
        db.close()

    report = client.get(f"/api/v1/reports/{report_id}", headers=auth).json()
    assert all("MUST_NOT_LEAK_PROJECT_B" not in f["title"] for f in report["findings"])
    assert report["summary"] == before["summary"]

    scan_findings = client.get(f"/api/v1/scans/{scan_id}/findings", headers=auth).json()
    assert all("MUST_NOT_LEAK_PROJECT_B" not in f["title"] for f in scan_findings["items"])

    project_findings = client.get(
        "/api/v1/findings", headers=auth, params={"project_id": project_id}
    ).json()
    assert all("MUST_NOT_LEAK_PROJECT_B" not in f["title"] for f in project_findings["items"])
    summary = client.get(
        "/api/v1/findings/summary", headers=auth, params={"project_id": project_id}
    ).json()
    assert summary["total"] == before["summary"]["critical"] + before["summary"]["high"] + before["summary"]["medium"] + before["summary"]["low"] + before["summary"]["info"]
