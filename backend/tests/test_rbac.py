import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.core.security import hash_password
from app.models.rbac import AdminRole, Permission
from app.models.user import User, UserRole
from app.services.admin_service import ensure_admin_from_env
from app.services.rbac_service import (
    ALL_PERMISSION_CODES,
    ensure_rbac_seed,
    ensure_super_admin,
)
from app.services.seed_service import seed_demo_data
from tests.conftest import TestingSessionLocal
from tests.test_admin import make_admin
from tests.test_jobs import create_job, register_and_login

ADMIN_ENDPOINTS = [
    "/api/admin/dashboard",
    "/api/admin/users",
    "/api/admin/jobs",
    "/api/admin/applications",
    "/api/admin/conversations",
    "/api/admin/audit-logs",
    "/api/admin/permissions",
    "/api/admin/roles",
    "/api/admin/admins",
]


def role_id(client, headers, slug):
    roles = client.get("/api/admin/roles", headers=headers).json()
    return next(role["id"] for role in roles if role["slug"] == slug)


def login(client, email, password):
    response = client.post(
        "/api/auth/login", json={"email": email, "password": password}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def create_sub_admin(client, super_headers, email, role_slugs=()):
    response = client.post(
        "/api/admin/admins",
        headers=super_headers,
        json={
            "email": email,
            "full_name": "Sub Admin",
            "password": "sub-admin-password-1",
            "role_ids": [
                role_id(client, super_headers, slug)
                for slug in role_slugs
            ],
        },
    )
    assert response.status_code == 201, response.text
    return response.json(), login(client, email, "sub-admin-password-1")


def test_super_admin_bypasses_without_any_role(client):
    super_admin = make_admin(client)
    me = client.get("/api/auth/me", headers=super_admin).json()
    assert me["is_super_admin"] is True
    assert me["admin_roles"] == []
    assert set(me["permissions"]) == set(ALL_PERMISSION_CODES)

    mine = client.get(
        "/api/admin/me/permissions", headers=super_admin
    ).json()
    assert mine["is_super_admin"] is True
    assert mine["roles"] == []
    assert set(mine["permissions"]) == set(ALL_PERMISSION_CODES)

    for path in ADMIN_ENDPOINTS:
        assert client.get(path, headers=super_admin).status_code == 200, path

    permissions = client.get(
        "/api/admin/permissions", headers=super_admin
    ).json()
    assert {item["code"] for item in permissions} == set(
        ALL_PERMISSION_CODES
    )
    roles = client.get("/api/admin/roles", headers=super_admin).json()
    assert {role["slug"] for role in roles} == {
        "viewer",
        "moderator",
        "user_manager",
        "auditor",
    }
    assert all(role["is_system"] for role in roles)


def test_regular_admin_without_role_is_blocked_everywhere(client):
    make_admin(client)  # super admin exists first
    regular = make_admin(client, "plain-admin@example.com")

    mine = client.get("/api/admin/me/permissions", headers=regular)
    assert mine.status_code == 200
    assert mine.json()["is_super_admin"] is False
    assert mine.json()["permissions"] == []

    for path in ADMIN_ENDPOINTS:
        response = client.get(path, headers=regular)
        assert response.status_code == 403, path
        assert "permission" in response.json()["detail"].lower()

    candidate = register_and_login(
        client, "cand@example.com", "candidate", "Candidate"
    )
    company = register_and_login(
        client, "comp@example.com", "company", "Company"
    )
    for path in ADMIN_ENDPOINTS + ["/api/admin/me/permissions"]:
        assert client.get(path).status_code == 401, path
        assert client.get(path, headers=candidate).status_code == 403
        assert client.get(path, headers=company).status_code == 403


def test_multiple_roles_union_and_revocation_is_immediate(client):
    super_admin = make_admin(client)
    candidate = register_and_login(
        client, "victim@example.com", "candidate", "Victim"
    )
    candidate_id = client.get("/api/auth/me", headers=candidate).json()["id"]

    account, sub = create_sub_admin(
        client, super_admin, "sub@example.com", ["viewer"]
    )
    assert account["is_super_admin"] is False
    assert [role["slug"] for role in account["roles"]] == ["viewer"]

    # Viewer: can look, cannot act.
    assert client.get("/api/admin/dashboard", headers=sub).status_code == 200
    assert client.get("/api/admin/users", headers=sub).status_code == 200
    assert client.get("/api/admin/audit-logs", headers=sub).status_code == 403
    assert (
        client.patch(
            f"/api/admin/users/{candidate_id}/status",
            headers=sub,
            json={"is_active": False},
        ).status_code
        == 403
    )

    # Adding a second role unions permissions (same token).
    viewer = role_id(client, super_admin, "viewer")
    user_manager = role_id(client, super_admin, "user_manager")
    updated = client.put(
        f"/api/admin/admins/{account['id']}/roles",
        headers=super_admin,
        json={"role_ids": [viewer, user_manager]},
    )
    assert updated.status_code == 200, updated.text
    assert {role["slug"] for role in updated.json()["roles"]} == {
        "viewer",
        "user_manager",
    }
    assert "users.lock" in updated.json()["permissions"]
    assert (
        client.patch(
            f"/api/admin/users/{candidate_id}/status",
            headers=sub,
            json={"is_active": False, "reason": "spam"},
        ).status_code
        == 200
    )

    # Revoking all roles takes effect immediately for the old token.
    client.put(
        f"/api/admin/admins/{account['id']}/roles",
        headers=super_admin,
        json={"role_ids": []},
    )
    assert client.get("/api/admin/dashboard", headers=sub).status_code == 403
    assert (
        client.patch(
            f"/api/admin/users/{candidate_id}/status",
            headers=sub,
            json={"is_active": True},
        ).status_code
        == 403
    )


def test_permission_granularity_per_endpoint(client):
    super_admin = make_admin(client)
    company = register_and_login(
        client, "co@example.com", "company", "Acme"
    )
    job = create_job(client, company)
    candidate = register_and_login(
        client, "cand2@example.com", "candidate", "Cand"
    )
    candidate_id = client.get("/api/auth/me", headers=candidate).json()["id"]

    # Moderator closes jobs and reads chat metadata, but cannot
    # lock users or read the audit log.
    _account, moderator = create_sub_admin(
        client, super_admin, "mod@example.com", ["moderator"]
    )
    assert (
        client.patch(
            f"/api/admin/jobs/{job['id']}/status",
            headers=moderator,
            json={"status": "closed", "reason": "vi phạm"},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/admin/jobs/{job['id']}/status",
            headers=moderator,
            json={"status": "published"},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/admin/users/{candidate_id}/status",
            headers=moderator,
            json={"is_active": False},
        ).status_code
        == 403
    )
    assert (
        client.get("/api/admin/audit-logs", headers=moderator).status_code
        == 403
    )
    assert (
        client.get("/api/admin/conversations", headers=moderator).status_code
        == 200
    )

    # Dashboard recent lists respect their own view permissions:
    # viewer has no audit.view, so recent audit logs stay empty
    # even though rows exist.
    _account, viewer = create_sub_admin(
        client, super_admin, "viewer@example.com", ["viewer"]
    )
    dashboard = client.get("/api/admin/dashboard", headers=viewer).json()
    assert dashboard["recent_users"]
    assert dashboard["recent_audit_logs"] == []

    # Custom role with users.lock but not users.unlock.
    role = client.post(
        "/api/admin/roles",
        headers=super_admin,
        json={
            "slug": "locker",
            "name": "Chỉ khóa",
            "permission_codes": ["dashboard.view", "users.view", "users.lock"],
        },
    ).json()
    account, locker = create_sub_admin(
        client, super_admin, "locker@example.com", []
    )
    client.put(
        f"/api/admin/admins/{account['id']}/roles",
        headers=super_admin,
        json={"role_ids": [role["id"]]},
    )
    assert (
        client.patch(
            f"/api/admin/users/{candidate_id}/status",
            headers=locker,
            json={"is_active": False},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/admin/users/{candidate_id}/status",
            headers=locker,
            json={"is_active": True},
        ).status_code
        == 403
    )


def test_role_crud_rules(client):
    super_admin = make_admin(client)

    created = client.post(
        "/api/admin/roles",
        headers=super_admin,
        json={
            "slug": "support",
            "name": "Hỗ trợ",
            "description": "Xem và khóa user",
            "permission_codes": ["users.view", "users.lock"],
        },
    )
    assert created.status_code == 201, created.text
    role = created.json()
    assert role["permission_codes"] == ["users.lock", "users.view"]
    assert role["is_system"] is False

    # Duplicate slug and unknown permission are rejected.
    assert (
        client.post(
            "/api/admin/roles",
            headers=super_admin,
            json={"slug": "support", "name": "Trùng"},
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/admin/roles",
            headers=super_admin,
            json={
                "slug": "bad-perm",
                "name": "Bad",
                "permission_codes": ["nope.view"],
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/admin/roles",
            headers=super_admin,
            json={"slug": "Bad Slug!", "name": "Bad"},
        ).status_code
        == 422
    )

    # Update permissions atomically.
    updated = client.patch(
        f"/api/admin/roles/{role['id']}",
        headers=super_admin,
        json={"permission_codes": ["dashboard.view"]},
    )
    assert updated.json()["permission_codes"] == ["dashboard.view"]

    # Assigned role cannot be deleted; unassigned can.
    account, _sub = create_sub_admin(
        client, super_admin, "support@example.com", []
    )
    client.put(
        f"/api/admin/admins/{account['id']}/roles",
        headers=super_admin,
        json={"role_ids": [role["id"]]},
    )
    assert (
        client.delete(
            f"/api/admin/roles/{role['id']}", headers=super_admin
        ).status_code
        == 409
    )
    client.put(
        f"/api/admin/admins/{account['id']}/roles",
        headers=super_admin,
        json={"role_ids": []},
    )
    assert (
        client.delete(
            f"/api/admin/roles/{role['id']}", headers=super_admin
        ).status_code
        == 204
    )

    # System roles: no delete, no slug change.
    viewer = role_id(client, super_admin, "viewer")
    assert (
        client.delete(
            f"/api/admin/roles/{viewer}", headers=super_admin
        ).status_code
        == 409
    )
    assert (
        client.patch(
            f"/api/admin/roles/{viewer}",
            headers=super_admin,
            json={"slug": "renamed"},
        ).status_code
        == 409
    )


def test_create_admin_rules_and_super_protection(client):
    super_admin = make_admin(client)
    super_id = client.get("/api/auth/me", headers=super_admin).json()["id"]

    # Weak temporary password and duplicate email are rejected.
    assert (
        client.post(
            "/api/admin/admins",
            headers=super_admin,
            json={
                "email": "weak@example.com",
                "full_name": "Weak",
                "password": "short",
            },
        ).status_code
        == 422
    )
    account, _sub = create_sub_admin(
        client, super_admin, "sub2@example.com", ["viewer"]
    )
    assert (
        client.post(
            "/api/admin/admins",
            headers=super_admin,
            json={
                "email": "sub2@example.com",
                "full_name": "Dup",
                "password": "another-password-1",
            },
        ).status_code
        == 409
    )
    assert "password" not in account
    assert "password_hash" not in account

    # Roles only for admin accounts; super admin roles are not editable.
    candidate = register_and_login(
        client, "plain@example.com", "candidate", "Plain"
    )
    candidate_id = client.get("/api/auth/me", headers=candidate).json()["id"]
    viewer = role_id(client, super_admin, "viewer")
    assert (
        client.put(
            f"/api/admin/admins/{candidate_id}/roles",
            headers=super_admin,
            json={"role_ids": [viewer]},
        ).status_code
        == 409
    )
    assert (
        client.put(
            f"/api/admin/admins/{super_id}/roles",
            headers=super_admin,
            json={"role_ids": [viewer]},
        ).status_code
        == 409
    )
    # Super admin cannot be locked.
    assert (
        client.patch(
            f"/api/admin/users/{super_id}/status",
            headers=super_admin,
            json={"is_active": False},
        ).status_code
        == 409
    )

    admins = client.get("/api/admin/admins", headers=super_admin).json()
    assert admins[0]["is_super_admin"] is True
    assert sum(1 for item in admins if item["is_super_admin"]) == 1


def test_no_privilege_escalation_for_regular_admin(client):
    super_admin = make_admin(client)
    # Role manager who only holds role-management + dashboard perms.
    manager_role = client.post(
        "/api/admin/roles",
        headers=super_admin,
        json={
            "slug": "role_manager",
            "name": "Quản lý role",
            "permission_codes": [
                "dashboard.view",
                "roles.view",
                "roles.create",
                "roles.update",
                "roles.assign",
                "admins.view",
                "admins.update_roles",
            ],
        },
    ).json()
    account, manager = create_sub_admin(
        client, super_admin, "manager@example.com", []
    )
    client.put(
        f"/api/admin/admins/{account['id']}/roles",
        headers=super_admin,
        json={"role_ids": [manager_role["id"]]},
    )

    # Cannot create a role granting permissions they do not hold.
    assert (
        client.post(
            "/api/admin/roles",
            headers=manager,
            json={
                "slug": "sneaky",
                "name": "Sneaky",
                "permission_codes": ["audit.view"],
            },
        ).status_code
        == 403
    )
    # Cannot assign the auditor role (holds audit.view) to anyone.
    auditor = role_id(client, super_admin, "auditor")
    other, _other_headers = create_sub_admin(
        client, super_admin, "other@example.com", []
    )
    assert (
        client.put(
            f"/api/admin/admins/{other['id']}/roles",
            headers=manager,
            json={"role_ids": [auditor]},
        ).status_code
        == 403
    )
    # Cannot edit own role assignment.
    assert (
        client.put(
            f"/api/admin/admins/{account['id']}/roles",
            headers=manager,
            json={"role_ids": []},
        ).status_code
        == 409
    )
    # Cannot modify system roles even with roles.update.
    viewer = role_id(client, super_admin, "viewer")
    assert (
        client.patch(
            f"/api/admin/roles/{viewer}",
            headers=manager,
            json={"permission_codes": ["dashboard.view"]},
        ).status_code
        == 403
    )


def test_transfer_super_admin_keeps_exactly_one(client):
    super_admin = make_admin(client)
    super_id = client.get("/api/auth/me", headers=super_admin).json()["id"]
    account, sub = create_sub_admin(
        client, super_admin, "heir@example.com", []
    )

    # Regular admin cannot take or receive via self-service.
    assert (
        client.post(
            f"/api/admin/admins/{account['id']}/transfer-super-admin",
            headers=sub,
        ).status_code
        == 403
    )

    transferred = client.post(
        f"/api/admin/admins/{account['id']}/transfer-super-admin",
        headers=super_admin,
    )
    assert transferred.status_code == 200, transferred.text
    assert transferred.json()["is_super_admin"] is True

    # New super bypasses with no roles; old super loses bypass.
    assert client.get("/api/admin/dashboard", headers=sub).status_code == 200
    assert (
        client.get("/api/admin/dashboard", headers=super_admin).status_code
        == 403
    )
    with TestingSessionLocal() as db:
        supers = db.scalars(
            select(User).where(User.is_super_admin.is_(True))
        ).all()
        assert [user.id for user in supers] == [account["id"]]

    # Old super cannot transfer it back.
    assert (
        client.post(
            f"/api/admin/admins/{super_id}/transfer-super-admin",
            headers=super_admin,
        ).status_code
        == 403
    )


def test_rbac_audit_log(client):
    super_admin = make_admin(client)
    role = client.post(
        "/api/admin/roles",
        headers=super_admin,
        json={
            "slug": "temp_role",
            "name": "Tạm",
            "permission_codes": ["dashboard.view"],
        },
    ).json()
    client.patch(
        f"/api/admin/roles/{role['id']}",
        headers=super_admin,
        json={"permission_codes": ["dashboard.view", "users.view"]},
    )
    account, _sub = create_sub_admin(
        client, super_admin, "audited@example.com", []
    )
    client.put(
        f"/api/admin/admins/{account['id']}/roles",
        headers=super_admin,
        json={"role_ids": [role["id"]]},
    )
    client.put(
        f"/api/admin/admins/{account['id']}/roles",
        headers=super_admin,
        json={"role_ids": []},
    )
    client.delete(f"/api/admin/roles/{role['id']}", headers=super_admin)

    audit = client.get(
        "/api/admin/audit-logs", headers=super_admin, params={"page_size": 50}
    ).json()
    actions = [item["action"] for item in audit["items"]]
    for expected in (
        "role.create",
        "role.update",
        "role.delete",
        "admin.create",
        "admin.roles_update",
    ):
        assert expected in actions
    # Passwords never land in audit details.
    assert "sub-admin-password" not in str(audit)


def test_seed_idempotent_and_oldest_admin_becomes_super(client):
    with TestingSessionLocal() as db:
        ensure_rbac_seed(db)
        ensure_rbac_seed(db)
        assert db.scalar(select(func.count()).select_from(Permission)) == len(
            ALL_PERMISSION_CODES
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(AdminRole)
                .where(AdminRole.is_system.is_(True))
            )
            == 4
        )

    # Two pre-existing admins, none super: oldest active wins.
    with TestingSessionLocal() as db:
        older = User(
            email="older@example.com",
            password_hash=hash_password("older-password-1"),
            full_name="Older",
            role=UserRole.ADMIN,
            is_active=True,
        )
        newer = User(
            email="newer@example.com",
            password_hash=hash_password("newer-password-1"),
            full_name="Newer",
            role=UserRole.ADMIN,
            is_active=True,
        )
        db.add_all([older, newer])
        db.commit()
        chosen = ensure_super_admin(db)
        db.commit()
        assert chosen.email == "older@example.com"
        # A second super admin violates the partial unique index.
        newer.is_super_admin = True
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_env_and_demo_admin_super_rules(client, monkeypatch):
    # Env admin becomes super when none exists...
    monkeypatch.setattr(settings, "admin_email", "root@example.com")
    monkeypatch.setattr(settings, "admin_password", "root-password-123")
    with TestingSessionLocal() as db:
        admin = ensure_admin_from_env(db)
        assert admin.is_super_admin is True

    # ...but a second env admin never becomes a second super.
    monkeypatch.setattr(settings, "admin_email", "second@example.com")
    with TestingSessionLocal() as db:
        second = ensure_admin_from_env(db)
        assert second.role == UserRole.ADMIN
        assert second.is_super_admin is False

    # Demo admin is super in a fresh local database.
    from tests.conftest import Base, engine

    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    monkeypatch.setattr(settings, "environment", "development")
    with TestingSessionLocal() as db:
        seed_demo_data(db)
        demo = db.scalar(
            select(User).where(User.email == "admin@hirehub.demo")
        )
        assert demo.is_super_admin is True
