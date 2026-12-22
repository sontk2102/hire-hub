def register(client, email="candidate@example.com", role="candidate"):
    return client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "password123",
            "full_name": "Test User",
            "role": role,
        },
    )


def test_register_login_and_me(client):
    response = register(client)
    assert response.status_code == 201
    assert response.json()["email"] == "candidate@example.com"
    assert "password_hash" not in response.json()

    login = client.post(
        "/api/auth/login",
        json={"email": "candidate@example.com", "password": "password123"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["role"] == "candidate"


def test_register_duplicate_email_returns_409(client):
    assert register(client).status_code == 201
    assert register(client).status_code == 409


def test_login_wrong_password_returns_401(client):
    register(client)
    response = client.post(
        "/api/auth/login",
        json={"email": "candidate@example.com", "password": "wrong-password"},
    )
    assert response.status_code == 401
