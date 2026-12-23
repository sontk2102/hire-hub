"""Admin audit log (migration 0007).

Every sensitive admin action (locking a user, closing/reopening a
job, viewing chat content for moderation) appends one row here.
Rows are never updated or deleted by the application.
"""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.user import utcnow

if TYPE_CHECKING:
    from app.models.user import User


class AdminAuditLog(Base):
    __tablename__ = "admin_audit_logs"
    __table_args__ = (
        Index("ix_admin_audit_created", "created_at", "id"),
        Index(
            "ix_admin_audit_target", "target_type", "target_id", "created_at"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    # SET NULL + email snapshot: the audit trail must survive even if
    # the admin account is later removed.
    admin_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    admin_email: Mapped[str] = mapped_column(String(255))
    action: Mapped[str] = mapped_column(String(100), index=True)
    target_type: Mapped[str] = mapped_column(String(50))
    target_id: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Small JSON object encoded as text (portable SQLite/PostgreSQL).
    details: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )

    admin: Mapped["User | None"] = relationship(
        foreign_keys=[admin_id], back_populates="admin_audit_logs"
    )
