"""Hardening regressions: read paths must not write, per-user rate
limits on apply/CV upload, and early request-body size rejection."""

from sqlalchemy import delete, select

from app.core.config import settings
from app.models.profile import Company
from app.models.user import User
from tests.conftest import TestingSessionLocal
from tests.test_applications import PDF_BYTES, apply, upload_cv
from tests.test_jobs import create_job, register_and_login


def test_company_dashboard_without_profile_is_zero_and_creates_nothing(client):
    company = register_and_login(client, "company@example.com", "company")
    # Simulate a legacy company account with no profile row yet.
    with TestingSessionLocal() as db:
        user = db.scalar(select(User).where(User.email == "company@example.com"))
        db.execute(delete(Company).where(Company.owner_id == user.id))
        db.commit()

    response = client.get("/api/company/dashboard", headers=company)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total_jobs"] == 0
    assert body["total_applications"] == 0
    assert body["recent_applications"] == []
    assert set(body["jobs_by_status"].values()) == {0}
    assert set(body["applications_by_status"].values()) == {0}

    # The GET must not have created the profile as a side effect.
    with TestingSessionLocal() as db:
        assert db.scalar(select(Company)) is None

    # Listing company jobs is also a pure read.
    jobs = client.get("/api/company/jobs", headers=company)
    assert jobs.status_code == 200
    assert jobs.json()["total"] == 0
    with TestingSessionLocal() as db:
        assert db.scalar(select(Company)) is None


def test_apply_and_cv_upload_rate_limits_are_per_user(client, monkeypatch):
    monkeypatch.setattr(settings, "apply_rate_limit_attempts", 2)
    monkeypatch.setattr(settings, "cv_upload_rate_limit_attempts", 2)
    company = register_and_login(client, "company@example.com", "company")
    candidate = register_and_login(client, "candidate@example.com", "candidate")
    other = register_and_login(client, "other@example.com", "candidate")
    job = create_job(client, company)

    assert apply(client, candidate, job["id"]).status_code == 201
    # Second attempt is a duplicate (409) but still counts.
    assert apply(client, candidate, job["id"]).status_code == 409
    blocked = apply(client, candidate, job["id"])
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) >= 1
    # A different candidate has their own bucket.
    assert apply(client, other, job["id"]).status_code == 201

    assert upload_cv(client, candidate).status_code == 201
    assert upload_cv(client, candidate).status_code == 200
    blocked_upload = upload_cv(client, candidate)
    assert blocked_upload.status_code == 429
    assert int(blocked_upload.headers["Retry-After"]) >= 1
    assert upload_cv(client, other).status_code == 201


def test_oversized_bodies_rejected_before_parsing(client):
    candidate = register_and_login(client, "candidate@example.com", "candidate")

    # CV body far beyond 2 MB + multipart overhead: 413 from the
    # Content-Length pre-check, with the CV-specific message.
    big_cv = upload_cv(client, candidate, data=PDF_BYTES + b"0" * (3 * 1024 * 1024))
    assert big_cv.status_code == 413
    assert big_cv.json()["detail"] == "CV must be at most 2 MB"

    # Non-CV JSON bodies are capped much lower.
    big_json = client.post(
        "/api/jobs/1/applications",
        headers=candidate,
        json={"cover_letter": "x" * (300 * 1024)},
    )
    assert big_json.status_code == 413
    assert big_json.json()["detail"] == "Request body too large"


def test_production_refuses_dev_secret():
    import pytest
    from pydantic import ValidationError

    from app.core.config import Settings

    with pytest.raises(ValidationError):
        Settings(environment="production")
    with pytest.raises(ValidationError):
        Settings(environment="production", secret_key="too-short")
    ok = Settings(environment="production", secret_key="x" * 40)
    assert ok.environment == "production"


def test_chunked_oversized_body_also_413(client):
    candidate = register_and_login(client, "candidate@example.com", "candidate")

    def chunks():
        yield b'{"cover_letter": "'
        yield b"x" * (300 * 1024)
        yield b'"}'

    # Generator content has no Content-Length (chunked encoding).
    response = client.post(
        "/api/jobs/1/applications",
        headers={**candidate, "Content-Type": "application/json"},
        content=chunks(),
    )
    assert response.status_code == 413


def test_cv_filename_with_quotes_is_sanitized(client):
    candidate = register_and_login(client, "candidate@example.com", "candidate")
    uploaded = upload_cv(client, candidate, filename='a"; evil.pdf')
    assert uploaded.status_code == 201, uploaded.text
    assert '"' not in uploaded.json()["filename"]
    assert ";" not in uploaded.json()["filename"]
    download = client.get("/api/candidate/cv/download", headers=candidate)
    assert download.status_code == 200
    # No raw quote can break out of the filename="..." parameter.
    disposition = download.headers["content-disposition"]
    assert disposition.count('filename="') == 1
    assert '"; evil' not in disposition


def test_schema_bounds_reject_garbage(client):
    # Blank full name, oversized salary, javascript: URL, huge page.
    blank = client.post(
        "/api/auth/register",
        json={
            "email": "blank@example.com",
            "password": "password123",
            "full_name": "   ",
            "role": "candidate",
        },
    )
    assert blank.status_code == 422

    company = register_and_login(client, "company@example.com", "company")
    huge_salary = client.post(
        "/api/jobs",
        headers=company,
        json={
            "title": "Job",
            "description": "Desc",
            "location": "Remote",
            "job_type": "remote",
            "experience_level": "mid",
            "salary_min": 9_999_999_999,
        },
    )
    assert huge_salary.status_code == 422

    bad_url = client.patch(
        "/api/company/profile",
        headers=company,
        json={"website": "javascript:alert(1)"},
    )
    assert bad_url.status_code == 422

    assert client.get("/api/jobs", params={"page": 999999}).status_code == 422
