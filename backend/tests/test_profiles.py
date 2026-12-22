def register_and_login(client, email, role):
    register = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "password123",
            "full_name": "Test User",
            "role": role,
        },
    )
    assert register.status_code == 201
    login = client.post(
        "/api/auth/login", json={"email": email, "password": "password123"}
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_candidate_can_read_and_update_profile(client):
    headers = register_and_login(client, "candidate@example.com", "candidate")

    response = client.get("/api/candidate/profile", headers=headers)
    assert response.status_code == 200
    assert response.json()["headline"] is None

    updated = client.patch(
        "/api/candidate/profile",
        headers=headers,
        json={"headline": "Fullstack Developer", "location": "Ho Chi Minh City"},
    )
    assert updated.status_code == 200
    assert updated.json()["headline"] == "Fullstack Developer"
    assert updated.json()["location"] == "Ho Chi Minh City"


def test_candidate_cannot_access_company_profile(client):
    headers = register_and_login(client, "candidate@example.com", "candidate")
    response = client.get("/api/company/profile", headers=headers)
    assert response.status_code == 403


def test_company_can_read_and_update_profile(client):
    headers = register_and_login(client, "company@example.com", "company")

    response = client.get("/api/company/profile", headers=headers)
    assert response.status_code == 200
    assert response.json()["name"] == "Test User"

    updated = client.patch(
        "/api/company/profile",
        headers=headers,
        json={"name": "HireHub Labs", "website": "https://example.com"},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "HireHub Labs"


def test_profile_requires_login(client):
    assert client.get("/api/candidate/profile").status_code == 401


def test_company_name_cannot_be_cleared(client):
    headers = register_and_login(client, "company@example.com", "company")
    for payload in ({"name": None}, {"name": "   "}):
        response = client.patch(
            "/api/company/profile", headers=headers, json=payload
        )
        assert response.status_code == 422
    # Omitting name still means "no change" and works.
    response = client.patch(
        "/api/company/profile", headers=headers, json={"location": "Ha Noi"}
    )
    assert response.status_code == 200
    assert response.json()["name"] == "Test User"
