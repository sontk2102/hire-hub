"""In-app notifications (migration 0008).

A notification is a durable inbox row for exactly one recipient.
Realtime WebSocket delivery is only a push of an already-committed
row; clients can always recover the same state over REST.

Idempotency/aggregation:
- ``dedupe_key`` is unique when present and identifies one logical
  event occurrence (for example one application creation). It is
  kept after the recipient reads or deletes the row, so a retry of
  the originating action cannot resurrect a dismissed notification.
- ``aggregation_key`` is unique while a chat notification is still
  unread. It is cleared when that row is read/deleted (or the chat
  itself is marked read), allowing the next message to create a
  fresh notification instead of updating a dismissed one.

Deletion is a soft delete (``deleted_at``) for the same reason:
the recipient no longer sees the row, but its dedupe key remains
reserved. ``metadata`` is a small, service-sanitised JSON object;
admin reasons, emails, tokens and other sensitive values must never
be put there. Links are internal paths only.
"""

import enum
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.user import utcnow

if TYPE_CHECKING:
    from app.models.application import Application
    from app.models.chat import Conversation
    from app.models.job import Job
    from app.models.user import User


class NotificationType(str, enum.Enum):
    APPLICATION_CREATED = "application_created"
    APPLICATION_STATUS_CHANGED = "application_status_changed"
    CHAT_MESSAGE = "chat_message"
    APPLICATION_WITHDRAWN = "application_withdrawn"
    ADMIN_JOB_CLOSED = "admin_job_closed"
    ADMIN_JOB_REOPENED = "admin_job_reopened"
    ADMIN_USER_LOCKED = "admin_user_locked"
    ADMIN_USER_UNLOCKED = "admin_user_unlocked"
    SAVED_SEARCH_JOB_MATCH = "saved_search_job_match"


def _enum(enum_cls, name: str) -> Enum:
    return Enum(
        enum_cls,
        name=name,
        values_callable=lambda cls: [member.value for member in cls],
    )


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint(
            "dedupe_key", name="uq_notifications_dedupe_key"
        ),
        UniqueConstraint(
            "aggregation_key", name="uq_notifications_aggregation_key"
        ),
        CheckConstraint(
            "length(title) >= 1 AND length(title) <= 255",
            name="ck_notifications_title_length",
        ),
        CheckConstraint(
            "length(body) >= 1 AND length(body) <= 2000",
            name="ck_notifications_body_length",
        ),
        # Internal links only: one leading slash, never a scheme or
        # protocol-relative "//host" URL. The service validates the
        # same rule (plus control characters) before inserting.
        CheckConstraint(
            "link IS NULL OR (link LIKE '/%' AND link NOT LIKE '//%')",
            name="ck_notifications_internal_link",
        ),
        Index(
            "ix_notifications_recipient_created",
            "recipient_id",
            "created_at",
            "id",
        ),
        Index(
            "ix_notifications_recipient_activity",
            "recipient_id",
            "activity_at",
            "id",
        ),
        Index(
            "ix_notifications_recipient_read_created",
            "recipient_id",
            "read_at",
            "created_at",
        ),
        Index(
            "ix_notifications_recipient_deleted_read",
            "recipient_id",
            "deleted_at",
            "read_at",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    recipient_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    actor_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    type: Mapped[NotificationType] = mapped_column(
        _enum(NotificationType, "notification_type"), index=True
    )
    title: Mapped[str] = mapped_column(String(255))
    body: Mapped[str] = mapped_column(Text)
    link: Mapped[str | None] = mapped_column(String(500), nullable=True)
    application_id: Mapped[int | None] = mapped_column(
        ForeignKey("applications.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    job_id: Mapped[int | None] = mapped_column(
        ForeignKey("jobs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    conversation_id: Mapped[int | None] = mapped_column(
        ForeignKey("conversations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    # ``metadata`` is reserved by SQLAlchemy's declarative API, so
    # the Python attribute is metadata_json while the column and the
    # API field keep the contract name "metadata".
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        "metadata",
        JSON().with_variant(JSONB(), "postgresql"),
        default=dict,
    )
    dedupe_key: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    aggregation_key: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    read_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Inbox ordering key: set at creation and bumped only when a
    # chat aggregate gains a new message. Read/delete update
    # updated_at but must not make the row jump to the top.
    activity_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    recipient: Mapped["User"] = relationship(
        foreign_keys=[recipient_id], back_populates="notifications"
    )
    actor: Mapped["User | None"] = relationship(
        foreign_keys=[actor_id], back_populates="sent_notifications"
    )
    application: Mapped["Application | None"] = relationship(
        foreign_keys=[application_id]
    )
    job: Mapped["Job | None"] = relationship(foreign_keys=[job_id])
    conversation: Mapped["Conversation | None"] = relationship(
        foreign_keys=[conversation_id]
    )
