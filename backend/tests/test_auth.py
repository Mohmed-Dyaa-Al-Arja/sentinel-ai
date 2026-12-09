def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_register_login_me(client):
    r = client.post("/api/v1/auth/register", json={"name": "Y", "email": "Y@Example.com", "password": "Passw0rd!x"})
    assert r.status_code == 201 and "password" not in r.text
    assert client.post("/api/v1/auth/register", json={"name": "Y", "email": "y@example.com", "password": "Passw0rd!x"}).status_code == 409
    tok = client.post("/api/v1/auth/login", json={"email": "y@example.com", "password": "Passw0rd!x"}).json()["access_token"]
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok}"})
    assert me.status_code == 200 and me.json()["email"] == "y@example.com"


def test_bad_login_and_no_token(client):
    client.post("/api/v1/auth/register", json={"name": "Y", "email": "y@example.com", "password": "Passw0rd!x"})
    assert client.post("/api/v1/auth/login", json={"email": "y@example.com", "password": "wrong-pass"}).status_code == 401
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer junk"}).status_code == 401


def test_short_password_rejected(client):
    assert client.post("/api/v1/auth/register", json={"name": "Y", "email": "y@example.com", "password": "short"}).status_code == 422
