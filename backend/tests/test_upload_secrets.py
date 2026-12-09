"""Secret files in an upload are never stored, are named in the UI, and still become findings."""
import io
import zipfile

from app.core.config import get_settings

SECRET = "SUPERSECRET-should-never-touch-the-disk-7788"

FILES = {
    "app/app.py": "print('hello')\n",
    "app/requirements.txt": "requests==2.19.1\n",
    ".env": f"OPENAI_API_KEY={SECRET}\n",
    ".env.local": f"DB_PASSWORD={SECRET}\n",
    "id_rsa": f"-----BEGIN OPENSSH PRIVATE KEY-----\n{SECRET}\n-----END OPENSSH PRIVATE KEY-----\n",
    "certs/server.pem": f"-----BEGIN CERTIFICATE-----\n{SECRET}\n-----END CERTIFICATE-----\n",
    "config/credentials.json": '{"key": "' + SECRET + '"}\n',
    "sub/.env.production": f"TOKEN={SECRET}\n",
}


def _zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for k, v in FILES.items():
            z.writestr(k, v)
    return buf.getvalue()


def _upload(client, headers):
    r = client.post("/api/v1/projects/upload", headers=headers, data={"name": "secrets"},
                    files={"file": ("s.zip", _zip(), "application/zip")})
    assert r.status_code == 201, r.text
    return r.json()


def test_secret_files_are_not_extracted_or_stored(client, auth):
    body = _upload(client, auth)
    assert body["files_extracted"] == 2  # only the real source files
    assert SECRET not in str(body)  # the response never carries a value

    skipped = set(body["skipped_secret_files"])
    assert skipped == {".env", ".env.local", "id_rsa", "certs/server.pem",
                       "config/credentials.json", "sub/.env.production"}

    storage = get_settings().storage_dir
    import os
    found = []
    for root, _dirs, names in os.walk(storage):
        for n in names:
            found.append(os.path.join(root, n))
    assert not [p for p in found if os.path.basename(p) in (".env", ".env.local", "id_rsa", "server.pem",
                                                            "credentials.json", ".env.production")]
    for p in found:  # no byte of the secret survives anywhere under storage
        with open(p, "rb") as fh:
            assert SECRET.encode() not in fh.read(), p
    assert not [p for p in found if p.endswith("upload.zip")]  # the archive itself is not kept


def test_project_page_lists_the_skipped_files(client, auth):
    pid = _upload(client, auth)["project_id"]
    p = client.get(f"/api/v1/projects/{pid}", headers=auth).json()
    assert ".env" in p["skipped_secret_files"] and "id_rsa" in p["skipped_secret_files"]
    assert SECRET not in str(p)


def test_each_skipped_file_becomes_a_finding_without_its_value(client, auth):
    pid = _upload(client, auth)["project_id"]
    sid = client.post("/api/v1/scans", headers=auth, json={"project_id": pid, "scan_type": "quick"}).json()["scan_id"]
    items = client.get(f"/api/v1/scans/{sid}/findings", headers=auth, params={"page_size": 100}).json()["items"]
    guard = [f for f in items if f["source_tool"] == "upload-guard"]
    assert len(guard) == 6
    assert {f["file_path"] for f in guard} == {".env", ".env.local", "id_rsa", "certs/server.pem",
                                               "config/credentials.json", "sub/.env.production"}
    assert all(f["severity"] == "HIGH" and f["category"] == "SECRETS" for f in guard)
    assert SECRET not in str(items)


def test_reports_export_word_csv_and_rtl_arabic(client, auth):
    pid = _upload(client, auth)["project_id"]
    sid = client.post("/api/v1/scans", headers=auth, json={"project_id": pid, "scan_type": "quick"}).json()["scan_id"]
    scan = client.get(f"/api/v1/scans/{sid}", headers=auth).json()
    rid = scan["report_id"]
    assert rid

    docx = client.get(f"/api/v1/reports/{rid}/export", headers=auth, params={"format": "docx", "lang": "ar"})
    assert docx.status_code == 200 and docx.content[:2] == b"PK"
    assert "wordprocessingml" in docx.headers["content-type"]
    xml = zipfile.ZipFile(io.BytesIO(docx.content)).read("word/document.xml").decode("utf-8")
    assert "تقرير تقييم أمني" in xml          # Arabic title, not transliterated
    assert "w:bidi" in xml and "w:rtl" in xml  # real RTL paragraphs and runs
    assert SECRET not in xml

    en = client.get(f"/api/v1/reports/{rid}/export", headers=auth, params={"format": "docx"})
    assert b"Security Assessment Report" in zipfile.ZipFile(io.BytesIO(en.content)).read("word/document.xml")

    csv = client.get(f"/api/v1/reports/{rid}/export", headers=auth, params={"format": "csv"})
    assert csv.status_code == 200
    assert csv.content.decode("utf-8-sig").splitlines()[0].startswith("severity,tool,category,title")
    assert SECRET not in csv.content.decode("utf-8-sig")
