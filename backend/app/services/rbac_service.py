"""RBAC catalog, seeding and admin-role management.

Rules:
- Exactly one super admin (``users.is_super_admin``) bypasses every
  permission check and needs no roles.
- Every other admin must hold the required permission through one
  or more assigned roles; effective permissions are the union.
- Permissions are always read from the database per request, so
  revoking a role/permission takes effect immediately even for
  tokens issued earlier.
- A non-super actor can never grant permissions they do not hold
  themselves (no privilege escalation through role editing), and
  cannot edit their own role assignment.
- System roles cannot be deleted or re-slugged, and only the super
  admin may modify them.
"""

import json
import logging
import re

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.security import hash_password
from app.models.audit import AdminAuditLog
from app.models.rbac import AdminRole, Permission, user_admin_roles
from app.models.user import User, UserRole
from app.schemas.admin import (
    AdminAccountResponse,
    AdminMePermissionsResponse,
    AdminRoleResponse,
    AdminRoleSummary,
    PermissionResponse,
)

logger = logging.getLogger(__name__)


class RbacNotFoundError(Exception):
    pass


class RbacStateError(Exception):
    """Action not allowed for this target/state (409)."""


class RbacValidationError(Exception):
    """Bad input such as an unknown permission code (422)."""


class RbacPermissionError(Exception):
    """Actor lacks the permission for this grant/action (403)."""


# code, name, group, description
PERMISSION_CATALOG: list[tuple[str, str, str, str]] = [
    ("dashboard.view", "Xem tổng quan", "dashboard", "Xem dashboard quản trị và số liệu tổng hợp"),
    ("users.view", "Xem người dùng", "users", "Xem danh sách và chi tiết người dùng"),
    ("users.lock", "Khóa người dùng", "users", "Khóa tài khoản candidate/company"),
    ("users.unlock", "Mở khóa người dùng", "users", "Mở khóa tài khoản đã bị khóa"),
    ("jobs.view", "Xem tin tuyển dụng", "jobs", "Xem danh sách và chi tiết tin tuyển dụng"),
    ("jobs.close", "Đóng tin tuyển dụng", "jobs", "Đóng tin draft/published"),
    ("jobs.reopen", "Mở lại tin tuyển dụng", "jobs", "Mở lại tin đã đóng"),
    ("moderation.view", "Xem kiểm duyệt", "moderation", "Xem metadata hồ sơ ứng tuyển và hội thoại"),
    ("moderation.view_chat", "Xem nội dung chat", "moderation", "Xem nội dung tin nhắn khi kiểm duyệt (có ghi nhật ký)"),
    ("audit.view", "Xem nhật ký", "audit", "Xem nhật ký hành động quản trị"),
    ("roles.view", "Xem role", "roles", "Xem danh sách role và permission"),
    ("roles.create", "Tạo role", "roles", "Tạo role quản trị mới"),
    ("roles.update", "Sửa role", "roles", "Sửa role và permission của role"),
    ("roles.delete", "Xóa role", "roles", "Xóa role không còn được gán"),
    ("roles.assign", "Gán role", "roles", "Gán/thu hồi role cho admin"),
    ("admins.view", "Xem admin", "admins", "Xem danh sách tài khoản admin và role của họ"),
    ("admins.create", "Tạo admin", "admins", "Tạo tài khoản admin phụ"),
    ("admins.update_roles", "Đổi role của admin", "admins", "Thay đổi role được gán cho admin phụ"),
    ("billing.view", "Xem thanh toán", "billing", "Xem ví, đơn nạp, subscription và doanh thu"),
    ("billing.manage", "Quản lý thanh toán", "billing", "Điều chỉnh ví, hủy/hoàn tiền subscription"),
    ("plans.manage", "Quản lý gói Premium", "billing", "Sửa giá/quota/trạng thái gói Premium"),
]

ALL_PERMISSION_CODES = [code for code, *_ in PERMISSION_CATALOG]

SYSTEM_ROLES: dict[str, dict] = {
    "viewer": {
        "name": "Chỉ xem",
        "description": "Xem tổng quan, người dùng, tin tuyển dụng và metadata kiểm duyệt.",
        "permissions": [
            "dashboard.view",
            "users.view",
            "jobs.view",
            "moderation.view",
        ],
    },
    "moderator": {
        "name": "Kiểm duyệt viên",
        "description": "Kiểm duyệt tin tuyển dụng và hội thoại, gồm xem nội dung chat có ghi nhật ký.",
        "permissions": [
            "dashboard.view",
            "users.view",
            "jobs.view",
            "jobs.close",
            "jobs.reopen",
            "moderation.view",
            "moderation.view_chat",
        ],
    },
    "user_manager": {
        "name": "Quản lý người dùng",
        "description": "Xem, khóa và mở khóa tài khoản người dùng.",
        "permissions": [
            "dashboard.view",
            "users.view",
            "users.lock",
            "users.unlock",
        ],
    },
    "auditor": {
        "name": "Kiểm toán",
        "description": "Xem tổng quan, nhật ký quản trị và metadata kiểm duyệt.",
        "permissions": [
            "dashboard.view",
            "users.view",
            "jobs.view",
            "moderation.view",
            "audit.view",
            "billing.view",
        ],
    },
}

_SLUG_RE = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")


def _audit(db, actor, action, target_type, target_id, details=None):
    log = AdminAuditLog(
        admin_id=actor.id,
        admin_email=actor.email,
        action=action,
        target_type=target_type,
        target_id=target_id,
        details=json.dumps(details) if details else None,
    )
    db.add(log)
    return log


# ------------------------------------------------------------------- seeding


def ensure_super_admin(db: Session) -> User | None:
    """If admins exist but none is super, promote the oldest active
    admin (falling back to the oldest admin). This keeps the
    pre-RBAC production admin in full control after migration.
    Never creates a second super admin."""
    existing = db.scalar(
        select(User).where(User.is_super_admin.is_(True))
    )
    if existing is not None:
        return existing
    candidate = db.scalar(
        select(User)
        .where(User.role == UserRole.ADMIN, User.is_active.is_(True))
        .order_by(User.created_at, User.id)
        .limit(1)
    ) or db.scalar(
        select(User)
        .where(User.role == UserRole.ADMIN)
        .order_by(User.created_at, User.id)
        .limit(1)
    )
    if candidate is None:
        return None
    candidate.is_super_admin = True
    db.flush()
    return candidate


def ensure_rbac_seed(db: Session, *, commit: bool = True) -> None:
    """Idempotent permission catalog + system roles + super admin.

    Existing system roles keep their current permission set (an
    operator may have customized them); permissions are only set
    when a system role is first created. No role is auto-assigned
    to existing regular admins.
    """
    try:
        permissions: dict[str, Permission] = {}
        for code, name, group, description in PERMISSION_CATALOG:
            permission = db.scalar(
                select(Permission).where(Permission.code == code)
            )
            if permission is None:
                permission = Permission(code=code)
                db.add(permission)
            permission.name = name
            permission.group = group
            permission.description = description
            permissions[code] = permission
        db.flush()

        for slug, spec in SYSTEM_ROLES.items():
            role = db.scalar(
                select(AdminRole).where(AdminRole.slug == slug)
            )
            if role is None:
                role = AdminRole(
                    slug=slug,
                    name=spec["name"],
                    description=spec["description"],
                    is_system=True,
                )
                role.permissions = [
                    permissions[code] for code in spec["permissions"]
                ]
                db.add(role)
            elif not role.is_system:
                role.is_system = True
        db.flush()
        ensure_super_admin(db)
        if commit:
            db.commit()
    except IntegrityError:
        # A concurrent instance seeded first; the catalog is the
        # same, so just make sure a super admin exists.
        db.rollback()
        ensure_super_admin(db)
        if commit:
            db.commit()


# ------------------------------------------------------------- authorization


def get_user_admin_roles(db: Session, user: User) -> list[AdminRole]:
    if user.role != UserRole.ADMIN:
        return []
    return list(
        db.scalars(
            select(AdminRole)
            .join(
                user_admin_roles,
                user_admin_roles.c.role_id == AdminRole.id,
            )
            .where(user_admin_roles.c.user_id == user.id)
            .options(selectinload(AdminRole.permissions))
            .order_by(AdminRole.slug)
        ).unique()
    )


def effective_permissions(db: Session, user: User) -> set[str]:
    """Union of permissions across all roles. The super admin
    effectively holds the whole catalog (bypass)."""
    if user.role != UserRole.ADMIN:
        return set()
    if user.is_super_admin:
        return set(ALL_PERMISSION_CODES)
    codes: set[str] = set()
    for role in get_user_admin_roles(db, user):
        codes.update(p.code for p in role.permissions)
    return codes


def has_permission(db: Session, user: User, code: str) -> bool:
    if user.role != UserRole.ADMIN:
        return False
    if user.is_super_admin:
        return True
    return code in effective_permissions(db, user)


def _check_can_grant(db: Session, actor: User, codes: set[str]) -> None:
    """Non-super actors may only grant permissions they hold."""
    if actor.is_super_admin:
        return
    missing = codes - effective_permissions(db, actor)
    if missing:
        raise RbacPermissionError(
            "You cannot grant permissions you do not hold: "
            + ", ".join(sorted(missing))
        )


# ------------------------------------------------------------- serialization


def permission_response(permission: Permission) -> PermissionResponse:
    return PermissionResponse(
        id=permission.id,
        code=permission.code,
        name=permission.name,
        description=permission.description,
        group=permission.group,
    )


def list_permissions(db: Session) -> list[PermissionResponse]:
    rows = db.scalars(
        select(Permission).order_by(Permission.group, Permission.code)
    )
    return [permission_response(row) for row in rows]


def _role_response(
    db: Session, role: AdminRole, users_count: int | None = None
) -> AdminRoleResponse:
    if users_count is None:
        users_count = (
            db.scalar(
                select(func.count())
                .select_from(user_admin_roles)
                .where(user_admin_roles.c.role_id == role.id)
            )
            or 0
        )
    permissions = sorted(role.permissions, key=lambda p: p.code)
    return AdminRoleResponse(
        id=role.id,
        slug=role.slug,
        name=role.name,
        description=role.description,
        is_system=role.is_system,
        permissions=[permission_response(p) for p in permissions],
        permission_codes=[p.code for p in permissions],
        users_count=users_count,
        created_at=role.created_at,
        updated_at=role.updated_at,
    )


def list_roles(db: Session) -> list[AdminRoleResponse]:
    roles = list(
        db.scalars(
            select(AdminRole)
            .options(selectinload(AdminRole.permissions))
            .order_by(AdminRole.is_system.desc(), AdminRole.slug)
        ).unique()
    )
    counts = dict(
        db.execute(
            select(user_admin_roles.c.role_id, func.count()).group_by(
                user_admin_roles.c.role_id
            )
        ).all()
    )
    return [
        _role_response(db, role, counts.get(role.id, 0))
        for role in roles
    ]


def _get_role(db: Session, role_id: int) -> AdminRole:
    role = db.scalar(
        select(AdminRole)
        .options(selectinload(AdminRole.permissions))
        .where(AdminRole.id == role_id)
    )
    if role is None:
        raise RbacNotFoundError(role_id)
    return role


def get_role(db: Session, role_id: int) -> AdminRoleResponse:
    return _role_response(db, _get_role(db, role_id))


def _resolve_permissions(
    db: Session, codes: list[str]
) -> list[Permission]:
    unique_codes = list(dict.fromkeys(codes))
    if not unique_codes:
        return []
    rows = list(
        db.scalars(
            select(Permission).where(Permission.code.in_(unique_codes))
        )
    )
    found = {row.code for row in rows}
    unknown = [code for code in unique_codes if code not in found]
    if unknown:
        raise RbacValidationError(
            "Unknown permission codes: " + ", ".join(sorted(unknown))
        )
    by_code = {row.code: row for row in rows}
    return [by_code[code] for code in unique_codes]


def _resolve_roles(db: Session, role_ids: list[int]) -> list[AdminRole]:
    unique_ids = list(dict.fromkeys(role_ids))
    if not unique_ids:
        return []
    roles = list(
        db.scalars(
            select(AdminRole)
            .options(selectinload(AdminRole.permissions))
            .where(AdminRole.id.in_(unique_ids))
        ).unique()
    )
    found = {role.id for role in roles}
    unknown = [rid for rid in unique_ids if rid not in found]
    if unknown:
        raise RbacValidationError(
            "Unknown role ids: " + ", ".join(str(i) for i in unknown)
        )
    by_id = {role.id: role for role in roles}
    return [by_id[rid] for rid in unique_ids]


def create_role(
    db: Session,
    actor: User,
    *,
    slug: str,
    name: str,
    description: str | None,
    permission_codes: list[str],
) -> AdminRoleResponse:
    slug = slug.strip().lower()
    if not _SLUG_RE.match(slug):
        raise RbacValidationError(
            "Slug must start with a letter and contain only lowercase "
            "letters, digits, '-' or '_'"
        )
    permissions = _resolve_permissions(db, permission_codes)
    _check_can_grant(db, actor, {p.code for p in permissions})
    if db.scalar(select(AdminRole.id).where(AdminRole.slug == slug)):
        raise RbacStateError(f"Role slug '{slug}' already exists")
    role = AdminRole(
        slug=slug,
        name=name.strip(),
        description=(description or "").strip() or None,
        is_system=False,
    )
    role.permissions = permissions
    db.add(role)
    try:
        db.flush()
        _audit(
            db,
            actor,
            "role.create",
            "admin_role",
            role.id,
            details={
                "slug": slug,
                "permissions": sorted(p.code for p in permissions),
            },
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise RbacStateError(
            f"Role slug '{slug}' already exists"
        ) from exc
    return _role_response(db, _get_role(db, role.id))


def update_role(
    db: Session,
    actor: User,
    role_id: int,
    *,
    name: str | None,
    slug: str | None,
    description: str | None,
    permission_codes: list[str] | None,
) -> AdminRoleResponse:
    role = _get_role(db, role_id)
    if role.is_system and not actor.is_super_admin:
        raise RbacPermissionError(
            "Only the super admin may modify system roles"
        )
    changes: dict = {}
    if slug is not None and slug.strip().lower() != role.slug:
        if role.is_system:
            raise RbacStateError("System role slugs cannot be changed")
        new_slug = slug.strip().lower()
        if not _SLUG_RE.match(new_slug):
            raise RbacValidationError("Invalid role slug")
        if db.scalar(
            select(AdminRole.id).where(
                AdminRole.slug == new_slug, AdminRole.id != role.id
            )
        ):
            raise RbacStateError(
                f"Role slug '{new_slug}' already exists"
            )
        changes["slug"] = {"from": role.slug, "to": new_slug}
        role.slug = new_slug
    if name is not None and name.strip() != role.name:
        changes["name"] = {"from": role.name, "to": name.strip()}
        role.name = name.strip()
    if description is not None:
        new_description = description.strip() or None
        if new_description != role.description:
            changes["description"] = True
            role.description = new_description
    if permission_codes is not None:
        permissions = _resolve_permissions(db, permission_codes)
        _check_can_grant(db, actor, {p.code for p in permissions})
        old_codes = sorted(p.code for p in role.permissions)
        new_codes = sorted(p.code for p in permissions)
        if old_codes != new_codes:
            changes["permissions"] = {
                "from": old_codes,
                "to": new_codes,
            }
            role.permissions = permissions
    if changes:
        _audit(
            db,
            actor,
            "role.update",
            "admin_role",
            role.id,
            details={"slug": role.slug, "changes": changes},
        )
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise RbacStateError("Role slug already exists") from exc
    return _role_response(db, _get_role(db, role.id))


def delete_role(db: Session, actor: User, role_id: int) -> None:
    role = _get_role(db, role_id)
    if role.is_system:
        raise RbacStateError("System roles cannot be deleted")
    assigned = (
        db.scalar(
            select(func.count())
            .select_from(user_admin_roles)
            .where(user_admin_roles.c.role_id == role.id)
        )
        or 0
    )
    if assigned:
        raise RbacStateError(
            f"Role '{role.slug}' is still assigned to {assigned} "
            "admin(s); unassign it first"
        )
    slug = role.slug
    codes = sorted(p.code for p in role.permissions)
    _audit(
        db,
        actor,
        "role.delete",
        "admin_role",
        role.id,
        details={"slug": slug, "permissions": codes},
    )
    db.delete(role)
    db.commit()


# ------------------------------------------------------------------- admins


def _admin_response(db: Session, user: User) -> AdminAccountResponse:
    roles = get_user_admin_roles(db, user)
    return AdminAccountResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        is_super_admin=user.is_super_admin,
        roles=[
            AdminRoleSummary(
                id=role.id,
                slug=role.slug,
                name=role.name,
                is_system=role.is_system,
            )
            for role in roles
        ],
        permissions=sorted(effective_permissions(db, user)),
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


def list_admins(db: Session) -> list[AdminAccountResponse]:
    admins = list(
        db.scalars(
            select(User)
            .where(User.role == UserRole.ADMIN)
            .order_by(
                User.is_super_admin.desc(),
                User.created_at,
                User.id,
            )
        )
    )
    return [_admin_response(db, admin) for admin in admins]


def me_permissions(db: Session, user: User) -> AdminMePermissionsResponse:
    roles = get_user_admin_roles(db, user)
    return AdminMePermissionsResponse(
        user_id=user.id,
        email=user.email,
        is_super_admin=user.is_super_admin,
        roles=[
            AdminRoleSummary(
                id=role.id,
                slug=role.slug,
                name=role.name,
                is_system=role.is_system,
            )
            for role in roles
        ],
        permissions=sorted(effective_permissions(db, user)),
    )


def create_admin(
    db: Session,
    actor: User,
    *,
    email: str,
    full_name: str,
    password: str,
    role_ids: list[int],
) -> AdminAccountResponse:
    """Create a regular admin. Never creates a super admin."""
    email = email.strip().lower()
    roles = _resolve_roles(db, role_ids)
    _check_can_grant(
        db,
        actor,
        {p.code for role in roles for p in role.permissions},
    )
    if db.scalar(select(User.id).where(User.email == email)):
        raise RbacStateError("Email is already registered")
    admin = User(
        email=email,
        password_hash=hash_password(password),
        full_name=full_name.strip(),
        role=UserRole.ADMIN,
        is_active=True,
        is_super_admin=False,
    )
    admin.admin_roles = roles
    db.add(admin)
    try:
        db.flush()
        _audit(
            db,
            actor,
            "admin.create",
            "user",
            admin.id,
            details={
                "email": email,
                "roles": sorted(role.slug for role in roles),
            },
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise RbacStateError("Email is already registered") from exc
    db.refresh(admin)
    return _admin_response(db, admin)


def set_admin_roles(
    db: Session, actor: User, user_id: int, role_ids: list[int]
) -> AdminAccountResponse:
    target = db.get(User, user_id)
    if target is None:
        raise RbacNotFoundError(user_id)
    if target.role != UserRole.ADMIN:
        raise RbacStateError(
            "Admin roles can only be assigned to admin accounts"
        )
    if target.is_super_admin:
        raise RbacStateError(
            "The super admin bypasses permissions and has no roles "
            "to edit"
        )
    if target.id == actor.id and not actor.is_super_admin:
        raise RbacStateError(
            "You cannot change your own role assignment"
        )
    roles = _resolve_roles(db, role_ids)
    _check_can_grant(
        db,
        actor,
        {p.code for role in roles for p in role.permissions},
    )
    old_slugs = sorted(
        role.slug for role in get_user_admin_roles(db, target)
    )
    new_slugs = sorted(role.slug for role in roles)
    if old_slugs != new_slugs:
        target.admin_roles = roles
        _audit(
            db,
            actor,
            "admin.roles_update",
            "user",
            target.id,
            details={
                "email": target.email,
                "from": old_slugs,
                "to": new_slugs,
            },
        )
        db.commit()
    return _admin_response(db, target)


def transfer_super_admin(
    db: Session, actor: User, user_id: int
) -> AdminAccountResponse:
    """Only the current super admin may hand over the flag, in one
    transaction, so there is always exactly one super admin."""
    if not actor.is_super_admin:
        raise RbacPermissionError(
            "Only the super admin can transfer super admin rights"
        )
    target = db.get(User, user_id)
    if target is None:
        raise RbacNotFoundError(user_id)
    if target.id == actor.id:
        raise RbacStateError("You are already the super admin")
    if target.role != UserRole.ADMIN or not target.is_active:
        raise RbacStateError(
            "Super admin rights can only go to an active admin account"
        )
    actor.is_super_admin = False
    db.flush()
    target.is_super_admin = True
    _audit(
        db,
        actor,
        "admin.transfer_super",
        "user",
        target.id,
        details={"from": actor.email, "to": target.email},
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise RbacStateError(
            "Super admin transfer conflicted; reload and try again"
        ) from exc
    return _admin_response(db, target)
