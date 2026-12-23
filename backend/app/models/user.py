import enum
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    Index,
    Integer,
    String,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.application import Application, SavedJob
    from app.models.audit import AdminAuditLog
    from app.models.chat import Conversation, Message
    from app.models.notification import Notification
    from app.models.profile import CandidateProfile, Company
    from app.models.rbac import AdminRole


class UserRole(str, enum.Enum):
    CANDIDATE = "candidate"
    COMPANY = "company"
    # Admins are created only via ADMIN_EMAIL/ADMIN_PASSWORD env or
    # the create_admin script / non-production demo seed — never via
    # public registration (enforced in schemas/auth.py).
    ADMIN = "admin"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        # At most one super admin in the whole system. The partial
        # unique index only covers rows flagged true, on both
        # PostgreSQL and SQLite.
        Index(
            "uq_users_single_super_admin",
            "is_super_admin",
            unique=True,
            sqlite_where=text("is_super_admin = 1"),
            postgresql_where=text("is_super_admin IS TRUE"),
        ),
        CheckConstraint(
            "NOT is_super_admin OR role = 'ADMIN'",
            name="ck_users_super_admin_is_admin",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(255))
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, name="user_role"), default=UserRole.CANDIDATE
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # The single super admin bypasses every RBAC permission check.
    # Regular admins must hold permissions through admin_roles.
    is_super_admin: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    candidate_profile: Mapped["CandidateProfile | None"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    company: Mapped["Company | None"] = relationship(
        back_populates="owner", uselist=False, cascade="all, delete-orphan"
    )
    applications: Mapped[list["Application"]] = relationship(
        back_populates="candidate", cascade="all, delete-orphan"
    )
    saved_jobs: Mapped[list["SavedJob"]] = relationship(
        back_populates="candidate", cascade="all, delete-orphan"
    )
    candidate_conversations: Mapped[list["Conversation"]] = relationship(
        foreign_keys="Conversation.candidate_id",
        back_populates="candidate",
        cascade="all, delete-orphan",
    )
    company_conversations: Mapped[list["Conversation"]] = relationship(
        foreign_keys="Conversation.company_user_id",
        back_populates="company_user",
        cascade="all, delete-orphan",
    )
    sent_messages: Mapped[list["Message"]] = relationship(
        foreign_keys="Message.sender_id",
        back_populates="sender",
        cascade="all, delete-orphan",
    )
    admin_audit_logs: Mapped[list["AdminAuditLog"]] = relationship(
        foreign_keys="AdminAuditLog.admin_id",
        back_populates="admin",
    )
    notifications: Mapped[list["Notification"]] = relationship(
        foreign_keys="Notification.recipient_id",
        back_populates="recipient",
        cascade="all, delete-orphan",
    )
    sent_notifications: Mapped[list["Notification"]] = relationship(
        foreign_keys="Notification.actor_id",
        back_populates="actor",
    )
    admin_roles: Mapped[list["AdminRole"]] = relationship(
        secondary="user_admin_roles", back_populates="users"
    )
