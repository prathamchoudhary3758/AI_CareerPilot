from fastapi.testclient import TestClient
from backend.main import app

client = TestClient(app)


def test_auth_register_login_and_me():
    email = "auth_tester@example.com"
    username = "auth_tester"
    password = "secret_password_123"

    # 1. Register new user
    reg_res = client.post(
        "/api/auth/register",
        json={"username": username, "email": email, "password": password},
    )
    assert reg_res.status_code == 201
    reg_data = reg_res.json()
    assert reg_data["token_type"] == "bearer"
    assert reg_data["access_token"]
    assert reg_data["user"]["username"] == username
    assert reg_data["user"]["email"] == email

    # 2. Duplicate email should fail with 409
    dup_res = client.post(
        "/api/auth/register",
        json={"username": username, "email": email, "password": password},
    )
    assert dup_res.status_code == 409

    # 3. Login with email, username, and password
    login_res = client.post(
        "/api/auth/login",
        json={"username": username, "email": email, "password": password},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]

    # 4. Verify /api/auth/me with Bearer JWT
    me_res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    assert me_res.json()["email"] == email
    assert me_res.json()["username"] == username

    # 5. Wrong password should fail with 401
    bad_login = client.post(
        "/api/auth/login",
        json={"username": username, "email": email, "password": "wrongpassword"},
    )
    assert bad_login.status_code == 401

    # 6. Missing/invalid token on /me should fail with 401
    unauth = client.get("/api/auth/me")
    assert unauth.status_code == 401
