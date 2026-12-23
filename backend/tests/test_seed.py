from sqlalchemy import func, select

from app.models.application import Application
from app.models.chat import Conversation, Message
from app.models.job import Job, JobStatus, Skill
from app.models.profile import CandidateProfile, Company
from app.models.user import User, UserRole
from app.services.auth_service import authenticate_user
from app.services.seed_service import DEMO_PASSWORD, seed_demo_data
from tests.conftest import TestingSessionLocal


def test_seed_demo_data_creates_roles_jobs_and_is_idempotent(client):
    with TestingSessionLocal() as db:
        seed_demo_data(db)
        seed_demo_data(db)  # second run must not duplicate or fail

        # candidate + company + demo admin (non-production seed only)
        assert db.scalar(select(func.count()).select_from(User)) == 3
        assert db.scalar(select(func.count()).select_from(CandidateProfile)) == 1
        assert db.scalar(select(func.count()).select_from(Company)) == 1
        # Demo jobs/skills are seeded once, not duplicated on re-run.
        assert db.scalar(select(func.count()).select_from(Job)) == 5
        assert db.scalar(select(func.count()).select_from(Skill)) == 13
        published = db.scalars(
            select(Job).where(Job.status == JobStatus.PUBLISHED)
        ).all()
        assert len(published) == 5
        assert all(job.skills for job in published)
        assert len({job.location for job in published}) >= 3
        assert len({job.job_type for job in published}) >= 3

        candidate = authenticate_user(
            db, "candidate@hirehub.demo", DEMO_PASSWORD
        )
        assert candidate is not None
        assert candidate.role == UserRole.CANDIDATE
        assert candidate.candidate_profile.headline

        company = authenticate_user(db, "company@hirehub.demo", DEMO_PASSWORD)
        assert company is not None
        assert company.role == UserRole.COMPANY
        assert company.company.name == "TechDemo Vietnam"


def test_demo_accounts_can_login_via_api(client):
    with TestingSessionLocal() as db:
        seed_demo_data(db)

    response = client.post(
        "/api/auth/login",
        json={"email": "candidate@hirehub.demo", "password": DEMO_PASSWORD},
    )
    assert response.status_code == 200
    assert response.json()["access_token"]
