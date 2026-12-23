"""add admin role and admin audit log

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-23

users.role is a native PostgreSQL enum (values stored uppercase:
CANDIDATE/COMPANY, see 0001) and a CHECK-constrained VARCHAR on
SQLite, so the two dialects need different DDL. Downgrading while
admin users exist will fail on PostgreSQL (values cannot be cast
back) — demote/delete admins first; that is intentional, silently
turning admins into candidates would be worse.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: Union[str, None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _is_postgresql() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    if _is_postgresql():
        # ADD VALUE cannot run inside a transaction block on older
        # PostgreSQL; autocommit_block is the supported Alembic way.
        with op.get_context().autocommit_block():
            op.execute(
                "ALTER TYPE user_role ADD VALUE IF NOT EXISTS 'ADMIN'"
            )
    else:
        with op.batch_alter_table("users") as batch_op:
            batch_op.alter_column(
                "role",
                existing_type=sa.Enum(
                    "CANDIDATE", "COMPANY", name="user_role"
                ),
                type_=sa.Enum(
                    "CANDIDATE", "COMPANY", "ADMIN", name="user_role"
                ),
                existing_nullable=False,
            )

    op.create_table(
        "admin_audit_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("admin_id", sa.Integer(), nullable=True),
        sa.Column("admin_email", sa.String(length=255), nullable=False),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("target_type", sa.String(length=50), nullable=False),
        sa.Column("target_id", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("details", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["admin_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_admin_audit_logs_id", "admin_audit_logs", ["id"], unique=False
    )
    op.create_index(
        "ix_admin_audit_logs_admin_id",
        "admin_audit_logs",
        ["admin_id"],
        unique=False,
    )
    op.create_index(
        "ix_admin_audit_logs_action",
        "admin_audit_logs",
        ["action"],
        unique=False,
    )
    op.create_index(
        "ix_admin_audit_created",
        "admin_audit_logs",
        ["created_at", "id"],
        unique=False,
    )
    op.create_index(
        "ix_admin_audit_target",
        "admin_audit_logs",
        ["target_type", "target_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_table("admin_audit_logs")
    if _is_postgresql():
        # PostgreSQL cannot drop an enum value; recreate the type.
        # Fails if any user still has role=ADMIN (see module docstring).
        op.execute("ALTER TYPE user_role RENAME TO user_role_old")
        op.execute(
            "CREATE TYPE user_role AS ENUM ('CANDIDATE', 'COMPANY')"
        )
        op.execute(
            "ALTER TABLE users ALTER COLUMN role TYPE user_role "
            "USING role::text::user_role"
        )
        op.execute("DROP TYPE user_role_old")
    else:
        with op.batch_alter_table("users") as batch_op:
            batch_op.alter_column(
                "role",
                existing_type=sa.Enum(
                    "CANDIDATE", "COMPANY", "ADMIN", name="user_role"
                ),
                type_=sa.Enum(
                    "CANDIDATE", "COMPANY", name="user_role"
                ),
                existing_nullable=False,
            )
