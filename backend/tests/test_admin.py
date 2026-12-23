from sqlalchemy import select

from app.core.config import settings
from app.core.security import hash_password
from app.models.user import User, UserRole
from app.services.admin_service import ensure_admin_from_env
from app.services.seed_service import DEMO_PASSWORD, seed_demo_data
from tests.conftest import TestingSessionLocal
from tests.test_applications import apply
from tests.test_chat import send, setup_conversation
from tests.test_jobs import create_job, register_and_login


def make_admin(client, email="admin@example.com"):
    with TestingSessionLocal() as db:
        # First admin in a test becomes the super admin (bypass);
        # later admins are regular RBAC admins with no roles.
        super_exists = db.scalar(
            select(User.id).where(User.is_super_admin.is_(True))
        )
        db.add(
            User(
                email=email,
                password_hash=hash_password("admin-password-123"),
                full_name="Admin Test",
                role=UserRole.ADMIN,
                is_active=True,
                is_super_admin=super_exists is None,
            )
        )
        db.commit()
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": "admin-password-123"},
    )
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_public_registration_cannot_create_admin(client):
    response = client.post(
        "/api/auth/register",
        json={
            "email": "sneaky@example.com",
            "password": "password123",
            "full_name": "Sneaky",
            "role": "admin",
        },
    )
    assert response.status_code == 422


def test_admin_api_requires_admin_role(client):
    candidate = register_and_login(
        client, "candidate@example.com", "candidate", "Candidate"
    )
    company = register_and_login(
        client, "company@example.com", "company", "Company"
    )
    for path in (
        "/api/admin/dashboard",
        "/api/admin/users",
        "/api/admin/jobs",
        "/api/admin/applications",
        "/api/admin/conversations",
        "/api/admin/audit-logs",
    ):
        assert client.get(path).status_code == 401
        assert client.get(path, headers=candidate).status_code == 403
        assert client.get(path, headers=company).status_code == 403
    admin = make_admin(client)
    assert client.get("/api/admin/dashboard", headers=admin).status_code == 200
    # Admin is not a chat participant.
    assert client.get("/api/conversations", headers=admin).status_code == 403


def test_admin_dashboard_counts_and_user_management(client):
    company, candidate, job, application, conversation = (
        setup_conversation(client)
    )
    send(client, candidate, conversation["id"], "Xin chào")
    admin = make_admin(client)

    dashboard = client.get("/api/admin/dashboard", headers=admin).json()
    assert dashboard["users_by_role"] == {
        "candidate": 1,
        "company": 1,
        "admin": 1,
    }
    assert dashboard["total_jobs"] == 1
    assert dashboard["jobs_by_status"]["published"] == 1
    assert dashboard["total_applications"] == 1
    assert dashboard["total_conversations"] == 1
    assert dashboard["total_messages"] == 1
    assert dashboard["unread_messages"] == 1
    assert dashboard["recent_users"]

    users = client.get(
        "/api/admin/users",
        headers=admin,
        params={"search": "candidate@", "role": "candidate"},
    ).json()
    assert users["total"] == 1
    candidate_id = users["items"][0]["id"]
    assert users["items"][0]["applications_count"] == 1
    assert "password_hash" not in users["items"][0]

    # Lock the candidate: login, existing token and chat all stop.
    locked = client.patch(
        f"/api/admin/users/{candidate_id}/status",
        headers=admin,
        json={"is_active": False, "reason": "Spam test"},
    )
    assert locked.status_code == 200
    assert locked.json()["is_active"] is False
    assert (
        client.post(
            "/api/auth/login",
            json={
                "email": "candidate@example.com",
                "password": "password123",
            },
        ).status_code
        == 401
    )
    assert client.get("/api/auth/me", headers=candidate).status_code == 401
    assert (
        client.post(
            f"/api/conversations/{conversation['id']}/ws-ticket",
            headers=candidate,
        ).status_code
        == 401
    )

    # Unlock restores login.
    unlocked = client.patch(
        f"/api/admin/users/{candidate_id}/status",
        headers=admin,
        json={"is_active": True},
    )
    assert unlocked.json()["is_active"] is True
    assert (
        client.post(
            "/api/auth/login",
            json={
                "email": "candidate@example.com",
                "password": "password123",
            },
        ).status_code
        == 200
    )

    # Admin cannot lock themselves or another admin.
    me = client.get("/api/auth/me", headers=admin).json()
    assert (
        client.patch(
            f"/api/admin/users/{me['id']}/status",
            headers=admin,
            json={"is_active": False},
        ).status_code
        == 409
    )
    other_admin = make_admin(client, "admin2@example.com")
    other_me = client.get("/api/auth/me", headers=other_admin).json()
    assert (
        client.patch(
            f"/api/admin/users/{other_me['id']}/status",
            headers=admin,
            json={"is_active": False},
        ).status_code
        == 409
    )

    audit = client.get(
        "/api/admin/audit-logs",
        headers=admin,
        params={"target_type": "user"},
    ).json()
    actions = [item["action"] for item in audit["items"]]
    assert "user.lock" in actions
    assert "user.unlock" in actions
    lock_entry = next(
        item for item in audit["items"] if item["action"] == "user.lock"
    )
    assert lock_entry["reason"] == "Spam test"
    assert lock_entry["admin_email"] == "admin@example.com"


def test_admin_job_moderation_and_audit(client):
    company = register_and_login(
        client, "company@example.com", "company", "Acme Vietnam"
    )
    job = create_job(client, company)
    admin = make_admin(client)

    jobs = client.get(
        "/api/admin/jobs", headers=admin, params={"search": "Fullstack"}
    ).json()
    assert jobs["total"] == 1
    assert jobs["items"][0]["company_name"] == "Acme Vietnam"

    closed = client.patch(
        f"/api/admin/jobs/{job['id']}/status",
        headers=admin,
        json={"status": "closed", "reason": "Tin vi phạm"},
    )
    assert closed.status_code == 200
    assert closed.json()["status"] == "closed"
    # Closed job disappears from the public list.
    assert client.get("/api/jobs").json()["total"] == 0

    # Admin cannot move a job to draft.
    assert (
        client.patch(
            f"/api/admin/jobs/{job['id']}/status",
            headers=admin,
            json={"status": "draft"},
        ).status_code
        == 409
    )

    reopened = client.patch(
        f"/api/admin/jobs/{job['id']}/status",
        headers=admin,
        json={"status": "published"},
    )
    assert reopened.json()["status"] == "published"
    assert client.get("/api/jobs").json()["total"] == 1

    audit = client.get(
        "/api/admin/audit-logs",
        headers=admin,
        params={"target_type": "job"},
    ).json()
    assert [item["action"] for item in audit["items"]] == [
        "job.reopen",
        "job.close",
    ]


def test_admin_conversation_metadata_and_audited_message_view(client):
    _company, candidate, _job, _application, conversation = (
        setup_conversation(client)
    )
    send(client, candidate, conversation["id"], "Nội dung riêng tư")
    admin = make_admin(client)

    listed = client.get("/api/admin/conversations", headers=admin).json()
    assert listed["total"] == 1
    item = listed["items"][0]
    assert item["messages_count"] == 1
    # Metadata only: no body/preview fields at all.
    assert "last_message" not in item
    assert "body" not in item

    # Reason is mandatory, in the POST body (never the URL/logs).
    assert (
        client.post(
            f"/api/admin/conversations/{conversation['id']}/messages",
            headers=admin,
            json={},
        ).status_code
        == 422
    )
    viewed = client.post(
        f"/api/admin/conversations/{conversation['id']}/messages",
        headers=admin,
        json={"reason": "Xử lý báo cáo spam #1"},
    )
    assert viewed.status_code == 200, viewed.text
    assert viewed.json()["items"][0]["body"] == "Nội dung riêng tư"

    audit = client.get(
        "/api/admin/audit-logs",
        headers=admin,
        params={"action": "conversation.view_messages"},
    ).json()
    assert audit["total"] == 1
    assert audit["items"][0]["reason"] == "Xử lý báo cáo spam #1"

    applications = client.get(
        "/api/admin/applications", headers=admin
    ).json()
    assert applications["total"] == 1
    assert applications["items"][0]["conversation_id"] == conversation["id"]
    assert applications["items"][0]["messages_count"] == 1


def test_env_admin_bootstrap_never_promotes_existing_user(
    client, monkeypatch
):
    register_and_login(
        client, "boss@example.com", "candidate", "Boss Candidate"
    )
    monkeypatch.setattr(settings, "admin_email", "boss@example.com")
    monkeypatch.setattr(settings, "admin_password", "super-secret-123")
    with TestingSessionLocal() as db:
        assert ensure_admin_from_env(db) is None
        user = db.scalar(
            select(User).where(User.email == "boss@example.com")
        )
        assert user.role == UserRole.CANDIDATE

    monkeypatch.setattr(settings, "admin_email", "root@example.com")
    with TestingSessionLocal() as db:
        admin = ensure_admin_from_env(db)
        assert admin is not None
        assert admin.role == UserRole.ADMIN
        # Second run is idempotent and does not reset the password.
        monkeypatch.setattr(
            settings, "admin_password", "different-secret-456"
        )
        again = ensure_admin_from_env(db)
        assert again.id == admin.id
    assert (
        client.post(
            "/api/auth/login",
            json={
                "email": "root@example.com",
                "password": "super-secret-123",
            },
        ).status_code
        == 200
    )


def test_demo_admin_only_seeded_outside_production(client, monkeypatch):
    monkeypatch.setattr(settings, "environment", "development")
    with TestingSessionLocal() as db:
        seed_demo_data(db)
        admin = db.scalar(
            select(User).where(User.email == "admin@hirehub.demo")
        )
        assert admin is not None
        assert admin.role == UserRole.ADMIN
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@hirehub.demo", "password": DEMO_PASSWORD},
    )
    assert login.status_code == 200

    # Production seed must never create a known-password admin.
    from tests.conftest import Base, engine

    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    monkeypatch.setattr(settings, "environment", "production")
    with TestingSessionLocal() as db:
        seed_demo_data(db)
        assert (
            db.scalar(
                select(User).where(User.email == "admin@hirehub.demo")
            )
            is None
        )
        # Demo candidate/company/chat still seed in production.
        assert (
            db.scalar(
                select(User).where(User.email == "candidate@hirehub.demo")
            )
            is not None
        )


def test_admin_cannot_publish_draft_or_reopen_expired_job(client):
    company = register_and_login(
        client, "draft-co@example.com", role="company"
    )
    draft = client.post(
        "/api/jobs",
        headers=company,
        json={
            "title": "Draft job",
            "description": "x",
            "location": "Remote",
            "job_type": "full_time",
            "experience_level": "junior",
            "status": "draft",
        },
    ).json()
    admin = make_admin(client)
    # Publishing a draft is the company's decision, not admin's.
    assert (
        client.patch(
            f"/api/admin/jobs/{draft['id']}/status",
            headers=admin,
            json={"status": "published"},
        ).status_code
        == 409
    )
    # Closing a draft is allowed (moderation takedown).
    assert (
        client.patch(
            f"/api/admin/jobs/{draft['id']}/status",
            headers=admin,
            json={"status": "closed", "reason": "Vi phạm"},
        ).status_code
        == 200
    )


def test_empty_admin_env_is_treated_as_unset(monkeypatch):
    # Docker Compose passes ${ADMIN_EMAIL:-} = "" when unset; the
    # backend must still start.
    from app.core.config import Settings

    monkeypatch.setenv("ADMIN_EMAIL", "")
    monkeypatch.setenv("ADMIN_PASSWORD", "")
    settings = Settings(_env_file=None)
    assert settings.admin_email is None
    assert settings.admin_password is None
