"""Realtime chat bound to a job application (migration 0006).

One conversation per application, between exactly the candidate who
applied and the user who owns the company that posted the job. There
is deliberately no free-form user-to-user chat: the application is
the consent/context boundary, and every read/write re-checks that
the caller is one of the two participants.

Messages are stored in PostgreSQL so history survives reconnects and
redeploys; the WebSocket layer only pushes new rows to whoever is
online right now (see app/services/chat_realtime.py).
"""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.user import utcnow

if TYPE_CHECKING:
    from app.models.application import Application
    from app.models.user import User

# Keep in sync with the service/schema validation. The DB check is
# defence in depth so a buggy code path cannot store empty/huge rows.
MAX_MESSAGE_LENGTH = 2000


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (
        UniqueConstraint(
            "application_id", name="uq_conversations_application"
        ),
        Index(
            "ix_conversations_candidate_activity",
            "candidate_id",
            "last_message_at",
        ),
        Index(
            "ix_conversations_company_activity",
            "company_user_id",
            "last_message_at",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), index=True
    )
    # Denormalised participants: authorisation checks and the
    # conversation list stay one indexed query instead of joining
    # applications -> jobs -> companies on every message.
    candidate_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    company_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    last_message_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    application: Mapped["Application"] = relationship(
        back_populates="conversation"
    )
    candidate: Mapped["User"] = relationship(
        foreign_keys=[candidate_id], back_populates="candidate_conversations"
    )
    company_user: Mapped["User"] = relationship(
        foreign_keys=[company_user_id],
        back_populates="company_conversations",
    )
    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="Message.id",
    )

    def other_participant_id(self, user_id: int) -> int:
        return (
            self.company_user_id
            if user_id == self.candidate_id
            else self.candidate_id
        )

    def is_participant(self, user_id: int) -> bool:
        return user_id in (self.candidate_id, self.company_user_id)


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        # Idempotent sends: a client retrying after a dropped
        # WebSocket reuses its client_message_id and gets the
        # already-stored row back instead of a duplicate.
        UniqueConstraint(
            "conversation_id",
            "sender_id",
            "client_message_id",
            name="uq_messages_client_id",
        ),
        CheckConstraint(
            f"length(body) >= 1 AND length(body) <= {MAX_MESSAGE_LENGTH}",
            name="ck_messages_body_length",
        ),
        Index(
            "ix_messages_conversation_created",
            "conversation_id",
            "created_at",
            "id",
        ),
        # Unread counts / mark-read: other party's unread rows.
        Index(
            "ix_messages_conversation_sender_read",
            "conversation_id",
            "sender_id",
            "read_at",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    sender_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    body: Mapped[str] = mapped_column(Text)
    client_message_id: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )
    # Set when the other participant has seen the message (read
    # receipt). NULL = unread.
    read_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )

    conversation: Mapped[Conversation] = relationship(
        back_populates="messages"
    )
    sender: Mapped["User"] = relationship(
        foreign_keys=[sender_id], back_populates="sent_messages"
    )
