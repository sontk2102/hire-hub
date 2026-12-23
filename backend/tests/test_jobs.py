def register_and_login(client, email, role, full_name="Test User"):
    register = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "password123",
            "full_name": full_name,
            "role": role,
        },
    )
    assert register.status_code == 201
    login = client.post(
        "/api/auth/login", json={"email": email, "password": "password123"}
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def job_payload(**overrides):
    payload = {
        "title": "Fullstack Developer",
        "description": "Build React and FastAPI features.",
        "location": "TP. Hồ Chí Minh",
        "job_type": "full_time",
        "experience_level": "mid",
        "salary_min": 25_000_000,
        "salary_max": 40_000_000,
        "status": "published",
        "application_deadline": "2027-01-31",
        "skills": ["React", "FastAPI"],
    }
    payload.update(overrides)
    return payload


def create_job(client, headers, **overrides):
    response = client.post("/api/jobs", headers=headers, json=job_payload(**overrides))
    assert response.status_code == 201, response.text
    return response.json()


def test_public_list_only_published_with_search_filters_and_pagination(client):
    company = register_and_login(
        client, "company@example.com", "company", "Acme Vietnam"
    )
    create_job(client, company, title="React Developer", skills=["React"])
    create_job(
        client,
        company,
        title="Python Developer",
        description="Django and PostgreSQL services",
        location="Hà Nội",
        job_type="remote",
        experience_level="senior",
        salary_min=35_000_000,
        salary_max=55_000_000,
        skills=["Python", "PostgreSQL"],
    )
    create_job(client, company, title="Draft Secret Job", status="draft")
    create_job(client, company, title="Closed Job", status="closed")

    response = client.get("/api/jobs")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert body["page"] == 1
    assert body["page_size"] == 10
    titles = [item["title"] for item in body["items"]]
    assert "Draft Secret Job" not in titles
    assert "Closed Job" not in titles
    # Newest first.
    assert titles[0] == "Python Developer"
    assert body["items"][0]["company"]["name"] == "Acme Vietnam"
    assert {s["name"] for s in body["items"][0]["skills"]} == {
        "Python",
        "PostgreSQL",
    }

    # Search hits title, description and company name.
    assert client.get("/api/jobs", params={"search": "react"}).json()["total"] == 1
    assert (
        client.get("/api/jobs", params={"search": "Django"}).json()["total"] == 1
    )
    assert client.get("/api/jobs", params={"search": "Acme"}).json()["total"] == 2

    # Filters.
    assert (
        client.get("/api/jobs", params={"location": "Hà Nội"}).json()["total"] == 1
    )
    assert (
        client.get("/api/jobs", params={"job_type": "remote"}).json()["total"] == 1
    )
    assert (
        client.get(
            "/api/jobs", params={"experience_level": "senior"}
        ).json()["total"]
        == 1
    )
    assert client.get("/api/jobs", params={"skill": "python"}).json()["total"] == 1
    # salary_min = "pays at least": only the 35-55tr job reaches 45tr.
    assert (
        client.get(
            "/api/jobs", params={"salary_min": 45_000_000}
        ).json()["total"]
        == 1
    )

    # Pagination.
    page1 = client.get("/api/jobs", params={"page": 1, "page_size": 1}).json()
    page2 = client.get("/api/jobs", params={"page": 2, "page_size": 1}).json()
    assert page1["total"] == page2["total"] == 2
    assert page1["items"][0]["id"] != page2["items"][0]["id"]


def test_public_detail_hides_draft_and_closed(client):
    company = register_and_login(client, "company@example.com", "company")
    published = create_job(client, company)
    draft = create_job(client, company, title="Draft", status="draft")
    closed = create_job(client, company, title="Closed", status="closed")

    assert client.get(f"/api/jobs/{published['id']}").status_code == 200
    assert client.get(f"/api/jobs/{draft['id']}").status_code == 404
    assert client.get(f"/api/jobs/{closed['id']}").status_code == 404
    assert client.get("/api/jobs/999999").status_code == 404


def test_create_job_permissions_and_company_attachment(client):
    candidate = register_and_login(client, "candidate@example.com", "candidate")
    assert (
        client.post("/api/jobs", headers=candidate, json=job_payload()).status_code
        == 403
    )
    assert client.post("/api/jobs", json=job_payload()).status_code == 401

    company = register_and_login(
        client, "company@example.com", "company", "HireHub Labs"
    )
    job = create_job(client, company)
    profile = client.get("/api/company/profile", headers=company).json()
    assert job["company_id"] == profile["id"]
    assert job["company"]["name"] == "HireHub Labs"


def test_patch_and_delete_only_owner(client):
    owner = register_and_login(client, "owner@example.com", "company")
    other = register_and_login(client, "other@example.com", "company")
    candidate = register_and_login(client, "candidate@example.com", "candidate")
    job = create_job(client, owner)

    # Other company: 404 (ownership hidden, anti-enumeration).
    # Candidate: 403 (wrong role).
    for headers, expected in ((other, 404), (candidate, 403)):
        assert (
            client.patch(
                f"/api/jobs/{job['id']}", headers=headers, json={"title": "Hacked"}
            ).status_code
            == expected
        )
        assert (
            client.delete(f"/api/jobs/{job['id']}", headers=headers).status_code
            == expected
        )

    updated = client.patch(
        f"/api/jobs/{job['id']}",
        headers=owner,
        json={"title": "Senior Fullstack Developer", "status": "closed"},
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "Senior Fullstack Developer"
    assert updated.json()["status"] == "closed"
    # Closed jobs disappear from the public detail endpoint.
    assert client.get(f"/api/jobs/{job['id']}").status_code == 404

    assert client.delete(f"/api/jobs/{job['id']}", headers=owner).status_code == 204
    assert client.get("/api/company/jobs", headers=owner).json()["total"] == 0
    assert (
        client.patch(
            "/api/jobs/999999", headers=owner, json={"title": "x"}
        ).status_code
        == 404
    )


def test_salary_validation_on_create_and_patch(client):
    company = register_and_login(client, "company@example.com", "company")

    bad_range = client.post(
        "/api/jobs",
        headers=company,
        json=job_payload(salary_min=50_000_000, salary_max=40_000_000),
    )
    assert bad_range.status_code == 422

    negative = client.post(
        "/api/jobs", headers=company, json=job_payload(salary_min=-1)
    )
    assert negative.status_code == 422

    job = create_job(client, company)  # 25tr - 40tr
    # Patching only one bound must still respect the merged range.
    bad_patch = client.patch(
        f"/api/jobs/{job['id']}", headers=company, json={"salary_min": 45_000_000}
    )
    assert bad_patch.status_code == 422

    cleared = client.patch(
        f"/api/jobs/{job['id']}",
        headers=company,
        json={"salary_min": None, "salary_max": None},
    )
    assert cleared.status_code == 200
    assert cleared.json()["salary_min"] is None


def test_skills_are_normalized_and_deduplicated(client):
    company = register_and_login(client, "company@example.com", "company")
    job = create_job(
        client,
        company,
        skills=[" React ", "react", "REACT", "FastAPI", "fastapi", ""],
    )
    assert {s["name"] for s in job["skills"]} == {"React", "FastAPI"}

    skills = client.get("/api/skills")
    assert skills.status_code == 200
    assert [s["name"] for s in skills.json()] == ["FastAPI", "React"]

    # Reusing an existing skill with different casing must not duplicate it.
    create_job(client, company, title="Another Job", skills=["REACT", "Docker"])
    names = [s["name"] for s in client.get("/api/skills").json()]
    assert names == ["Docker", "FastAPI", "React"]

    # Updating skills replaces the set.
    updated = client.patch(
        f"/api/jobs/{job['id']}", headers=company, json={"skills": ["Python"]}
    )
    assert [s["name"] for s in updated.json()["skills"]] == ["Python"]


def test_company_jobs_includes_all_statuses_and_is_isolated(client):
    owner = register_and_login(client, "owner@example.com", "company")
    other = register_and_login(client, "other@example.com", "company")
    candidate = register_and_login(client, "candidate@example.com", "candidate")

    draft = create_job(client, owner, title="Draft Job", status="draft")
    create_job(client, owner, title="Live Job", status="published")
    create_job(client, owner, title="Done Job", status="closed")
    create_job(client, other, title="Other Company Job", status="published")

    mine = client.get("/api/company/jobs", headers=owner).json()
    assert mine["total"] == 3
    assert {item["status"] for item in mine["items"]} == {
        "draft",
        "published",
        "closed",
    }

    drafts = client.get(
        "/api/company/jobs", headers=owner, params={"status": "draft"}
    ).json()
    assert drafts["total"] == 1
    assert drafts["items"][0]["id"] == draft["id"]

    page = client.get(
        "/api/company/jobs", headers=owner, params={"page": 2, "page_size": 2}
    ).json()
    assert page["total"] == 3
    assert len(page["items"]) == 1

    # Owner can read own draft via company endpoint; others cannot.
    assert (
        client.get(f"/api/company/jobs/{draft['id']}", headers=owner).status_code
        == 200
    )
    assert (
        client.get(f"/api/company/jobs/{draft['id']}", headers=other).status_code
        == 404
    )
    assert client.get("/api/company/jobs", headers=candidate).status_code == 403
    assert client.get("/api/company/jobs").status_code == 401
