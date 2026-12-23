"""RBAC for admins: permissions, admin_roles, assignments, super admin

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-23

- ``users.is_super_admin``: exactly one account (partial unique
  index) bypasses every permission check.
- ``permissions`` / ``admin_roles`` / ``admin_role_permissions`` /
  ``user_admin_roles``: one role has many permissions, one admin
  user has many roles, effective permissions are the union.
- Seeds the permission catalog and system roles (viewer,
  moderator, user_manager, auditor), and promotes the oldest
  active existing admin to super admin so the pre-RBAC
  production admin keeps full access. No role is auto-assigned
  to other existing admins.
- Downgrade drops all RBAC tables and the super-admin flag;
  role assignments and custom roles are lost.
"""

from datetime import datetime, timezone
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: Union[str, None] = "0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PERMISSIONS = [('dashboard.view', 'Xem tổng quan', 'dashboard', 'Xem dashboard quản trị và số liệu tổng hợp'), ('users.view', 'Xem người dùng', 'users', 'Xem danh sách và chi tiết người dùng'), ('users.lock', 'Khóa người dùng', 'users', 'Khóa tài khoản candidate/company'), ('users.unlock', 'Mở khóa người dùng', 'users', 'Mở khóa tài khoản đã bị khóa'), ('jobs.view', 'Xem tin tuyển dụng', 'jobs', 'Xem danh sách và chi tiết tin tuyển dụng'), ('jobs.close', 'Đóng tin tuyển dụng', 'jobs', 'Đóng tin draft/published'), ('jobs.reopen', 'Mở lại tin tuyển dụng', 'jobs', 'Mở lại tin đã đóng'), ('moderation.view', 'Xem kiểm duyệt', 'moderation', 'Xem metadata hồ sơ ứng tuyển và hội thoại'), ('moderation.view_chat', 'Xem nội dung chat', 'moderation', 'Xem nội dung tin nhắn khi kiểm duyệt (có ghi nhật ký)'), ('audit.view', 'Xem nhật ký', 'audit', 'Xem nhật ký hành động quản trị'), ('roles.view', 'Xem role', 'roles', 'Xem danh sách role và permission'), ('roles.create', 'Tạo role', 'roles', 'Tạo role quản trị mới'), ('roles.update', 'Sửa role', 'roles', 'Sửa role và permission của role'), ('roles.delete', 'Xóa role', 'roles', 'Xóa role không còn được gán'), ('roles.assign', 'Gán role', 'roles', 'Gán/thu hồi role cho admin'), ('admins.view', 'Xem admin', 'admins', 'Xem danh sách tài khoản admin và role của họ'), ('admins.create', 'Tạo admin', 'admins', 'Tạo tài khoản admin phụ'), ('admins.update_roles', 'Đổi role của admin', 'admins', 'Thay đổi role được gán cho admin phụ')]

SYSTEM_ROLES = {'viewer': {'name': 'Chỉ xem', 'description': 'Xem tổng quan, người dùng, tin tuyển dụng và metadata kiểm duyệt.', 'permissions': ['dashboard.view', 'users.view', 'jobs.view', 'moderation.view']}, 'moderator': {'name': 'Kiểm duyệt viên', 'description': 'Kiểm duyệt tin tuyển dụng và hội thoại, gồm xem nội dung chat có ghi nhật ký.', 'permissions': ['dashboard.view', 'users.view', 'jobs.view', 'jobs.close', 'jobs.reopen', 'moderation.view', 'moderation.view_chat']}, 'user_manager': {'name': 'Quản lý người dùng', 'description': 'Xem, khóa và mở khóa tài khoản người dùng.', 'permissions': ['dashboard.view', 'users.view', 'users.lock', 'users.unlock']}, 'auditor': {'name': 'Kiểm toán', 'description': 'Xem tổng quan, nhật ký quản trị và metadata kiểm duyệt.', 'permissions': ['dashboard.view', 'users.view', 'jobs.view', 'moderation.view', 'audit.view']}}


def _admin_role_condition(users):
    # ``users.role`` is a native PostgreSQL enum (``user_role``)
    # whose labels are the enum member names (ADMIN, ...). The
    # lightweight table below declares the column as String, so a
    # plain comparison binds the parameter as VARCHAR and
    # PostgreSQL rejects ``user_role = character varying``.
    # Casting the enum to TEXT works on PostgreSQL and is a no-op
    # style cast on SQLite, where the value is stored as text.
    return sa.cast(users.c.role, sa.Text) == "ADMIN"


def upgrade() -> None:
    # batch mode so SQLite can add the check constraint too
    # (it recreates the table); PostgreSQL uses plain ALTER.
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(
            sa.Column(
                "is_super_admin",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch_op.create_check_constraint(
            "ck_users_super_admin_is_admin",
            "NOT is_super_admin OR role = 'ADMIN'",
        )
    op.create_index(
        "uq_users_single_super_admin",
        "users",
        ["is_super_admin"],
        unique=True,
        sqlite_where=sa.text("is_super_admin = 1"),
        postgresql_where=sa.text("is_super_admin IS TRUE"),
    )
    op.create_table(
        "permissions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("group", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "length(code) >= 3", name="ck_permissions_code_length"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_permissions_code"),
    )
    op.create_index("ix_permissions_id", "permissions", ["id"])
    op.create_index("ix_permissions_code", "permissions", ["code"])
    op.create_index("ix_permissions_group", "permissions", ["group"])
    op.create_table(
        "admin_roles",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("slug", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "is_system",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "length(slug) >= 2", name="ck_admin_roles_slug_length"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug", name="uq_admin_roles_slug"),
    )
    op.create_index("ix_admin_roles_id", "admin_roles", ["id"])
    op.create_index("ix_admin_roles_slug", "admin_roles", ["slug"])
    op.create_table(
        "admin_role_permissions",
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("permission_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["role_id"], ["admin_roles.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["permission_id"], ["permissions.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("role_id", "permission_id"),
    )
    op.create_table(
        "user_admin_roles",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["role_id"], ["admin_roles.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("user_id", "role_id"),
    )

    bind = op.get_bind()
    now = datetime.now(timezone.utc)
    permissions = sa.table(
        "permissions",
        sa.column("id", sa.Integer),
        sa.column("code", sa.String),
        sa.column("name", sa.String),
        sa.column("description", sa.Text),
        sa.column("group", sa.String),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    permission_ids = {}
    for code, name, group, description in PERMISSIONS:
        result = bind.execute(
            permissions.insert()
            .values(
                code=code,
                name=name,
                description=description,
                group=group,
                created_at=now,
                updated_at=now,
            )
            .returning(permissions.c.id)
        )
        permission_ids[code] = result.scalar_one()

    roles = sa.table(
        "admin_roles",
        sa.column("id", sa.Integer),
        sa.column("slug", sa.String),
        sa.column("name", sa.String),
        sa.column("description", sa.Text),
        sa.column("is_system", sa.Boolean),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    role_permissions = sa.table(
        "admin_role_permissions",
        sa.column("role_id", sa.Integer),
        sa.column("permission_id", sa.Integer),
    )
    for slug, spec in SYSTEM_ROLES.items():
        result = bind.execute(
            roles.insert()
            .values(
                slug=slug,
                name=spec["name"],
                description=spec["description"],
                is_system=True,
                created_at=now,
                updated_at=now,
            )
            .returning(roles.c.id)
        )
        role_id = result.scalar_one()
        for code in spec["permissions"]:
            bind.execute(
                role_permissions.insert().values(
                    role_id=role_id,
                    permission_id=permission_ids[code],
                )
            )

    # Oldest active existing admin becomes the super admin.
    users = sa.table(
        "users",
        sa.column("id", sa.Integer),
        sa.column("role", sa.String),
        sa.column("is_active", sa.Boolean),
        sa.column("is_super_admin", sa.Boolean),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )
    candidate = bind.execute(
        sa.select(users.c.id)
        .where(_admin_role_condition(users), users.c.is_active.is_(True))
        .order_by(users.c.created_at, users.c.id)
        .limit(1)
    ).scalar_one_or_none()
    if candidate is None:
        candidate = bind.execute(
            sa.select(users.c.id)
            .where(_admin_role_condition(users))
            .order_by(users.c.created_at, users.c.id)
            .limit(1)
        ).scalar_one_or_none()
    if candidate is not None:
        bind.execute(
            users.update()
            .where(users.c.id == candidate)
            .values(is_super_admin=True)
        )


def downgrade() -> None:
    # RBAC data (custom roles, assignments, super flag) is lost.
    op.drop_table("user_admin_roles")
    op.drop_table("admin_role_permissions")
    op.drop_table("admin_roles")
    op.drop_table("permissions")
    op.drop_index("uq_users_single_super_admin", table_name="users")
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_constraint(
            "ck_users_super_admin_is_admin", type_="check"
        )
        batch_op.drop_column("is_super_admin")
