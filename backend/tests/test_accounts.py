from app.core.config import get_settings
from app.services.seed import seed_demo
from tests.conftest import make_user

API = "/api/v1"


def test_demo_admin_can_view_but_not_change_or_delete(client, auth, monkeypatch):
    monkeypatch.setattr(get_settings(), "demo_email", "demo@example.com")
    monkeypatch.setattr(get_settings(), "demo_password", "demo-pass-123")
    make_user(client, "someone@example.com")
    seed_demo()
    token = client.post(f"{API}/auth/login", json={"email": "demo@example.com", "password": "demo-pass-123"}).json()
    demo = {"Authorization": f"Bearer {token['access_token']}"}
    users = client.get(f"{API}/admin/users", headers=demo).json()["users"]
    for u in users:
        if u["email"] != "demo@example.com":
            assert client.post(f"{API}/admin/users/{u['id']}/suspend", headers=demo).status_code == 403
            assert client.delete(f"{API}/members/{u['id']}", headers=demo).status_code == 403


def _demo_and_admin(client, monkeypatch):
    from app.services.seed import seed_admin
    s = get_settings()
    monkeypatch.setattr(s, "demo_email", "demo@example.com")
    monkeypatch.setattr(s, "demo_password", "demo-pass-123")
    monkeypatch.setattr(s, "admin_email", "boss@example.com")
    monkeypatch.setattr(s, "admin_password", "boss-pass-12345")
    make_user(client, "someone@example.com")
    seed_admin()
    seed_demo()
    tok = lambda e, p: {"Authorization": "Bearer " + client.post(
        f"{API}/auth/login", json={"email": e, "password": p}).json()["access_token"]}
    return tok("demo@example.com", "demo-pass-123"), tok("boss@example.com", "boss-pass-12345")


def test_demo_is_owner_and_can_manage_its_own_key(client, monkeypatch):
    demo, _ = _demo_and_admin(client, monkeypatch)
    assert client.get(f"{API}/admin/users", headers=demo).json()["you"]["role"] == "owner"
    r = client.put(f"{API}/settings/llm-key", headers=demo,
                   json={"provider": "gemini", "api_key": "AQ.demo-own-gemini-key-123", "model": None})
    assert r.status_code == 200 and r.json()["configured"] is True
    assert client.delete(f"{API}/settings/llm-key", headers=demo).status_code == 200


def test_demo_never_sees_the_admin_account(client, monkeypatch):
    demo, boss = _demo_and_admin(client, monkeypatch)
    boss_id = next(u["id"] for u in client.get(f"{API}/admin/users", headers=boss).json()["users"]
                   if u["email"] == "boss@example.com")
    # the admin and a normal member still see everyone
    assert "boss@example.com" in [u["email"] for u in client.get(f"{API}/admin/users", headers=boss).json()["users"]]
    # the demo login does not see the admin anywhere
    admin_view = client.get(f"{API}/admin/users", headers=demo).json()
    assert "boss@example.com" not in [u["email"] for u in admin_view["users"]]
    assert "boss@example.com" not in [m["email"] for m in client.get(f"{API}/members", headers=demo).json()["members"]]
    assert client.get(f"{API}/admin/users/{boss_id}", headers=demo).status_code == 404
    events = client.get(f"{API}/admin/audit", headers=demo).json()["events"]
    assert "boss@example.com" not in str(events) and boss_id not in str(events)
    # still view-only for other accounts
    assert client.delete(f"{API}/members/{boss_id}", headers=demo).status_code == 403
    assert client.post(f"{API}/admin/users/{boss_id}/suspend", headers=demo).status_code == 403
