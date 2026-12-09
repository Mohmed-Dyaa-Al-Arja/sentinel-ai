"""Two projects, one user (and a second user): nothing may cross between them."""
from tests.conftest import make_user, make_zip

API = "/api/v1"


def _project_with_scan(client, auth, name, marker):
    files = {f"{marker}.py": f"result = eval({marker})\n"}
    pid = client.post(f"{API}/projects/upload", headers=auth, data={"name": name},
                      files={"file": ("p.zip", make_zip(files), "application/zip")}).json()["project_id"]
    sid = client.post(f"{API}/scans", headers=auth, json={"project_id": pid, "scan_type": "full"}).json()["scan_id"]
    return pid, sid


def _analyst(client, auth):
    return client.post(f"{API}/assistant/conversations", headers=auth,
                       json={"assistant_type": "security_analyst"}).json()["id"]


def _say(client, auth, cid, sid, route):
    return client.post(f"{API}/assistant/conversations/{cid}/{route}", headers=auth,
                       json={"content": "explain", "scan_id": sid})


def test_findings_and_reports_stay_in_their_project(client, auth):
    a, sa = _project_with_scan(client, auth, "alpha", "alpha_marker")
    b, sb = _project_with_scan(client, auth, "beta", "beta_marker")
    items = client.get(f"{API}/findings", headers=auth, params={"project_id": a}).json()["items"]
    assert items and "beta_marker" not in str(items)
    report = client.get(f"{API}/reports/by-scan/{sa}", headers=auth).json()
    assert report["project_id"] == a and report["findings"] and "beta_marker" not in str(report)
    mixed = client.get(f"{API}/findings", headers=auth, params={"project_id": a, "scan_id": sb}).json()
    assert mixed["total"] == 0
    other = make_user(client, "b@example.com")
    for url in (f"/projects/{a}", f"/scans/{sa}", f"/scans/{sa}/findings", f"/reports/by-scan/{sa}"):
        assert client.get(API + url, headers=other).status_code == 404, url


def test_analyst_conversation_is_bound_to_one_project(client, auth):
    _, sa = _project_with_scan(client, auth, "alpha", "alpha_marker")
    _, sb = _project_with_scan(client, auth, "beta", "beta_marker")
    for route in ("messages", "stream"):
        cid = _analyst(client, auth)
        assert _say(client, auth, cid, sa, route).status_code == 200
        assert _say(client, auth, cid, sa, route).status_code == 200
        assert _say(client, auth, cid, sb, route).status_code == 409
        saved = client.get(f"{API}/assistant/conversations/{cid}/messages", headers=auth).json()["messages"]
        assert len(saved) == 4  # the rejected message was not stored


def test_html_report_covers_only_its_scan(client, auth):
    _, sa = _project_with_scan(client, auth, "alpha", "alpha_marker")
    _project_with_scan(client, auth, "beta", "beta_marker")
    rid = client.get(f"{API}/reports/by-scan/{sa}", headers=auth).json()["id"]
    for lang in ("en", "ar"):
        r = client.get(f"{API}/reports/{rid}/export", headers=auth, params={"format": "html", "lang": lang})
        assert r.status_code == 200 and "<h2" in r.text
        assert "alpha_marker" in r.text and "beta" not in r.text
