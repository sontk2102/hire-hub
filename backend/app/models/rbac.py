"""RBAC for admin accounts.

The primary account type stays on ``users.role``
(candidate/company/admin). These tables only refine what an
``admin`` account may do:

- one ``AdminRole`` has many ``Permission`` rows
  (``admin_role_permissions``);
- one admin user has many ``AdminRole`` rows
  (``user_admin_roles``);
- effective permissions are the union across all assigned roles;
- exactly one user may have ``users.is_super_admin`` and that
  account bypasses every permission check (enforced by a partial
  unique index on ``users``).
"""

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Table,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


admin_role_permissions = Table(
    "admin_role_permissions",
    Base.metadata,
    Column(
        "role_id",
        Integer,
        ForeignKey("admin_roles.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "permission_id",
        Integer,
        ForeignKey("permissions.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)

user_admin_roles = Table(
    "user_admin_roles",
    Base.metadata,
    Column(
        "user_id",
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "role_id",
        Integer,
        ForeignKey("admin_roles.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class Permission(Base):
    __tablename__ = "permissions"
    __table_args__ = (
        CheckConstraint(
            "length(code) >= 3", name="ck_permissions_code_length"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(
        String(100), unique=True, index=True
    )
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    group: Mapped[str] = mapped_column(String(100), index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    roles: Mapped[list["AdminRole"]] = relationship(
        secondary=admin_role_permissions, back_populates="permissions"
    )


class AdminRole(Base):
    __tablename__ = "admin_roles"
    __table_args__ = (
        CheckConstraint(
            "length(slug) >= 2", name="ck_admin_roles_slug_length"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    slug: Mapped[str] = mapped_column(
        String(64), unique=True, index=True
    )
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    permissions: Mapped[list[Permission]] = relationship(
        secondary=admin_role_permissions, back_populates="roles"
    )
    users: Mapped[list["User"]] = relationship(
        secondary=user_admin_roles, back_populates="admin_roles"
    )
