import zipfile, io
from tests.conftest import make_user, make_zip


def test_create_list_detail(client, auth):
    r = client.post("/api/v1/projects", headers=auth, json={"name": "P", "source": {"source_type": "github", "source_ref": "https://github.com/x/y"}})
    assert r.status_code == 201 and r.json()["sources"][0]["source_type"] == "github"
    pid = r.json()["id"]
    assert len(client.get("/api/v1/projects", headers=auth).json()) == 1
    assert client.get(f"/api/v1/projects/{pid}", headers=auth).json()["name"] == "P"


def test_upload_ok(client, project_id, auth):
    assert client.get(f"/api/v1/projects/{project_id}", headers=auth).status_code == 200


def test_isolation_between_users(client, auth, project_id):
    other = make_user(client, "b@example.com")
    assert client.get(f"/api/v1/projects/{project_id}", headers=other).status_code == 404
    assert client.get("/api/v1/projects", headers=other).json() == []
    assert client.post("/api/v1/scans", headers=other, json={"project_id": project_id}).status_code == 404


def test_zip_slip_rejected(client, auth):
    bad = make_zip({"../evil.txt": "x"})
    r = client.post("/api/v1/projects/upload", headers=auth, data={"name": "bad"}, files={"file": ("bad.zip", bad, "application/zip")})
    assert r.status_code == 400 and "traversal" in r.json()["detail"].lower()
    assert client.get("/api/v1/projects", headers=auth).json() == []


def test_not_a_zip_and_wrong_ext(client, auth):
    assert client.post("/api/v1/projects/upload", headers=auth, data={"name": "x"}, files={"file": ("a.txt", b"hi")}).status_code == 400
    assert client.post("/api/v1/projects/upload", headers=auth, data={"name": "x"}, files={"file": ("a.zip", b"notzip")}).status_code == 400


def test_upload_size_limit(client, auth):
    big = make_zip({"a.bin": "x" * 10})  # small zip
    big += b"0" * (2 * 1024 * 1024)  # pad past 1 MB limit
    r = client.post("/api/v1/projects/upload", headers=auth, data={"name": "big"}, files={"file": ("big.zip", big)})
    assert r.status_code == 413


def test_upload_requires_auth(client):
    assert client.post("/api/v1/projects/upload", data={"name": "x"}, files={"file": ("a.zip", b"x")}).status_code == 401
