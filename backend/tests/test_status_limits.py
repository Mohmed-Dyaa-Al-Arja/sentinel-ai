"""Status health score (optional tools excluded) and the absence of a per-user project cap."""
from tests.conftest import make_user, make_zip

DEMO = {"app.py": "print('hello')\n"}


def _upload(client, headers, name):
    return client.post("/api/v1/projects/upload", headers=headers, data={"name": name},
                       files={"file": ("d.zip", make_zip(DEMO), "application/zip")})


def test_status_marks_optional_tools_and_excludes_them_from_the_score(client, auth):
    r = client.get("/api/v1/system/status", headers=auth)
    assert r.status_code == 200, r.text
    body = r.json()
    by_key = {c["key"]: c for c in body["components"]}

    # codeql and zap are optional: reported, never counted
    for key in ("codeql", "zap"):
        assert by_key[key]["optional"] is True
        assert by_key[key]["status"] in ("optional", "operational")
        assert "optional" in by_key[key]["detail"]
    for key in ("api", "database", "agent", "semgrep", "gitleaks", "osv"):
        assert by_key[key]["optional"] is False

    health = body["health"]
    counted = [c for c in body["components"] if not c["optional"]]
    assert health["total"] == len(counted)
    assert health["operational"] == len([c for c in counted if c["status"] == "operational"])
    assert health["percent"] == round(health["operational"] / health["total"] * 100)
    assert set(health["optional"]) == {"codeql", "zap"}


def test_healthy_required_stack_reads_one_hundred_percent(client, auth, monkeypatch):
    from app.api.v1.endpoints import system

    # every required tool present, agent answering, database up: the score must be exactly 100
    installed = {"semgrep", "gitleaks"}
    monkeypatch.setattr(system, "_which",
                        lambda *names: "/usr/local/bin/" + names[0] if names[0] in installed else None)

    class _Agent:
        status_code = 200

    class _Client:
        def __init__(self, *a, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get(self, url, **kw):
            return _Agent()

    monkeypatch.setattr(system.httpx, "Client", _Client)
    monkeypatch.setattr(system, "get_settings", lambda: type("S", (), {"agent_url": "http://agent:9000"})())

    body = client.get("/api/v1/system/status", headers=auth).json()
    assert body["health"]["percent"] == 100
    assert body["status"] == "operational"
    # codeql and zap are absent, yet the required stack is complete: still 100%
    statuses = {c["key"]: c["status"] for c in body["components"]}
    assert statuses["codeql"] == "optional" and statuses["zap"] == "optional"


def test_owners_and_admins_have_no_project_limit(client, auth):
    owner = auth
    for i in range(6):
        assert _upload(client, owner, f"owner-{i}").status_code == 201, "owner hit a project limit"

    member_h = make_user(client, "member@example.com")
    member = client.get("/api/v1/auth/me", headers=member_h).json()
    assert client.post(f"/api/v1/admin/users/{member['id']}/role", headers=owner,
                       json={"role": "admin"}).status_code == 200
    for i in range(6):
        assert _upload(client, member_h, f"admin-{i}").status_code == 201, "admin hit a project limit"

    assert len(client.get("/api/v1/projects", headers=owner).json()) == 6
    assert len(client.get("/api/v1/projects", headers=member_h).json()) == 6


def test_plain_members_are_not_capped_either(client, auth):
    member_h = make_user(client, "member2@example.com")
    for i in range(5):
        assert _upload(client, member_h, f"m-{i}").status_code == 201
    assert len(client.get("/api/v1/projects", headers=member_h).json()) == 5
