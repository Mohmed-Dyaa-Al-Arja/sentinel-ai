from app.services.report_ai import build_content, group_findings
from app.services.report_render import to_docx, to_html, to_pdf
from tests.test_project_isolation import API, _project_with_scan


def _report(n):
    findings = [{"title": f"Line too long ({100 + i}/100)", "severity": "LOW", "category": "QUALITY",
                 "source_tool": "pylint", "file_path": "a.py", "description": "طويل " * 40,
                 "recommendation": "wrap"} for i in range(n)]
    return {"id": f"r{n}", "scan_id": "12345678", "project_name": "p", "generated_at": "2026-12-09",
            "findings": findings, "summary": {"low": n}, "tool_executions": []}


def test_repeats_are_grouped_and_all_formats_render():
    assert [g["count"] for g in group_findings(_report(1400)["findings"])] == [1400]
    for lang in ("en", "ar"):
        content = build_content(_report(1400), lang, None)
        assert "1400" in content["summary"][0]
        assert to_pdf(content).startswith(b"%PDF") and to_docx(content)[:2] == b"PK" and to_html(content)


def test_delete_project_is_owner_only_and_keeps_the_other(client, auth):
    from tests.conftest import make_user
    a, sa = _project_with_scan(client, auth, "alpha", "alpha_marker")
    b, _ = _project_with_scan(client, auth, "beta", "beta_marker")
    other = make_user(client, "c@example.com")
    assert client.delete(f"{API}/projects/{a}", headers=other).status_code == 404
    assert client.delete(f"{API}/projects/{a}", headers=auth).status_code == 204
    assert client.get(f"{API}/scans/{sa}", headers=auth).status_code == 404
    assert client.get(f"{API}/projects/{b}", headers=auth).status_code == 200


def test_analyst_finds_the_named_project_and_stays_on_it(client, auth):
    _project_with_scan(client, auth, "alpha", "alpha_marker")
    _, sb = _project_with_scan(client, auth, "beta", "beta_marker")
    cid = client.post(f"{API}/assistant/conversations", headers=auth,
                      json={"assistant_type": "security_analyst"}).json()["id"]
    url = f"{API}/assistant/conversations/{cid}/stream"
    assert client.post(url, headers=auth, json={"content": "explain alpha"}).status_code == 200
    assert client.post(url, headers=auth, json={"content": "more"}).status_code == 200
    assert client.post(url, headers=auth, json={"content": "x", "scan_id": sb}).status_code == 409
