"""create notifications inbox

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-23

One durable inbox row per recipient/event. ``dedupe_key`` stays
reserved after read/delete (soft delete via ``deleted_at``) so a
retried originating action cannot resurrect a dismissed row;
``aggregation_key`` is unique only while a chat notification is
unread and is cleared on read/delete so the next message creates
a fresh row. ``metadata`` is JSONB on PostgreSQL, JSON on SQLite.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008"
down_revision: Union[str, None] = "0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NOTIFICATION_TYPES = (
    "application_created",
    "application_status_changed",
    "chat_message",
    "application_withdrawn",
    "admin_job_closed",
    "admin_job_reopened",
    "admin_user_locked",
    "admin_user_unlocked",
)


def upgrade() -> None:
    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("recipient_id", sa.Integer(), nullable=False),
        sa.Column("actor_id", sa.Integer(), nullable=True),
        sa.Column(
            "type",
            sa.Enum(*NOTIFICATION_TYPES, name="notification_type"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("link", sa.String(length=500), nullable=True),
        sa.Column("application_id", sa.Integer(), nullable=True),
        sa.Column("job_id", sa.Integer(), nullable=True),
        sa.Column("conversation_id", sa.Integer(), nullable=True),
        sa.Column(
            "metadata",
            sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
            nullable=False,
        ),
        sa.Column("dedupe_key", sa.String(length=255), nullable=True),
        sa.Column("aggregation_key", sa.String(length=255), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "activity_at", sa.DateTime(timezone=True), nullable=False
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False
        ),
        sa.CheckConstraint(
            "length(title) >= 1 AND length(title) <= 255",
            name="ck_notifications_title_length",
        ),
        sa.CheckConstraint(
            "length(body) >= 1 AND length(body) <= 2000",
            name="ck_notifications_body_length",
        ),
        sa.CheckConstraint(
            "link IS NULL OR (link LIKE '/%' AND link NOT LIKE '//%')",
            name="ck_notifications_internal_link",
        ),
        sa.ForeignKeyConstraint(
            ["recipient_id"], ["users.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["application_id"], ["applications.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["job_id"], ["jobs.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "dedupe_key", name="uq_notifications_dedupe_key"
        ),
        sa.UniqueConstraint(
            "aggregation_key", name="uq_notifications_aggregation_key"
        ),
    )
    for name, columns in [
        ("ix_notifications_id", ["id"]),
        ("ix_notifications_recipient_id", ["recipient_id"]),
        ("ix_notifications_actor_id", ["actor_id"]),
        ("ix_notifications_type", ["type"]),
        ("ix_notifications_application_id", ["application_id"]),
        ("ix_notifications_job_id", ["job_id"]),
        ("ix_notifications_conversation_id", ["conversation_id"]),
        (
            "ix_notifications_recipient_created",
            ["recipient_id", "created_at", "id"],
        ),
        (
            "ix_notifications_recipient_activity",
            ["recipient_id", "activity_at", "id"],
        ),
        (
            "ix_notifications_recipient_read_created",
            ["recipient_id", "read_at", "created_at"],
        ),
        (
            "ix_notifications_recipient_deleted_read",
            ["recipient_id", "deleted_at", "read_at"],
        ),
    ]:
        op.create_index(name, "notifications", columns, unique=False)


def downgrade() -> None:
    op.drop_table("notifications")
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP TYPE IF EXISTS notification_type")
