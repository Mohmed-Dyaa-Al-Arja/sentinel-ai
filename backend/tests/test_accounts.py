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
