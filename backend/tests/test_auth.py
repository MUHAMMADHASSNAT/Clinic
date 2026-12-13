async def test_register_login_me(client):
    r = await client.post("/api/auth/register", json={"name": "Jane Doe", "email": "Jane@Example.com", "password": "Secret123", "role": "patient"})
    assert r.status_code == 201
    body = r.json()
    assert body["user"]["email"] == "jane@example.com"
    assert body["user"]["role"] == "patient"
    assert "password_hash" not in body["user"]

    r = await client.post("/api/auth/login", json={"email": "jane@example.com", "password": "Secret123"})
    assert r.status_code == 200
    token = r.json()["access_token"]

    r = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200 and r.json()["name"] == "Jane Doe"


async def test_duplicate_email_rejected(client):
    payload = {"name": "A B", "email": "dup@test.com", "password": "Secret123", "role": "patient"}
    assert (await client.post("/api/auth/register", json=payload)).status_code == 201
    assert (await client.post("/api/auth/register", json=payload)).status_code == 409


async def test_wrong_password_and_weak_password(client):
    await client.post("/api/auth/register", json={"name": "A B", "email": "a@test.com", "password": "Secret123"})
    r = await client.post("/api/auth/login", json={"email": "a@test.com", "password": "nope"})
    assert r.status_code == 401
    r = await client.post("/api/auth/register", json={"name": "A B", "email": "b@test.com", "password": "short"})
    assert r.status_code == 422


async def test_requires_token_and_role(client, patient):
    assert (await client.get("/api/auth/me")).status_code == 401
    assert (await client.get("/api/auth/me", headers={"Authorization": "Bearer garbage"})).status_code == 401
    # patients cannot use doctor endpoints
    assert (await client.get("/api/questions", headers=patient)).status_code == 403
    assert (await client.get("/api/reports", headers=patient)).status_code == 403
