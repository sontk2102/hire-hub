"""snapshot CV onto applications

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-22

Each application now carries an immutable copy of the candidate's CV
as it was at apply time (bytes + filename/content_type/size/sha256),
instead of the company downloading whatever the candidate's current
CV happens to be later. ``cv_data`` is LargeBinary, i.e. BYTEA on
PostgreSQL and BLOB on SQLite.

All columns are nullable and existing rows are intentionally NOT
backfilled: for an application created before this migration we do
not know whether a CV existed at apply time, and backfilling from
the candidate's current CV would expose a CV that may have been
uploaded after applying. Such legacy applications simply have no
snapshot (``has_cv`` is false, company CV download returns 404).
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_COLUMNS = (
    sa.Column("cv_filename", sa.String(length=255), nullable=True),
    sa.Column("cv_content_type", sa.String(length=100), nullable=True),
    sa.Column("cv_size_bytes", sa.Integer(), nullable=True),
    sa.Column("cv_sha256", sa.String(length=64), nullable=True),
    sa.Column("cv_data", sa.LargeBinary(), nullable=True),
    sa.Column("cv_snapshotted_at", sa.DateTime(timezone=True), nullable=True),
)


def upgrade() -> None:
    for column in _COLUMNS:
        op.add_column("applications", column.copy())


def downgrade() -> None:
    # Batch mode so SQLite (which historically cannot DROP COLUMN in
    # place) recreates the table; on PostgreSQL this is a plain
    # ALTER TABLE ... DROP COLUMN per column.
    with op.batch_alter_table("applications") as batch_op:
        for column in reversed(_COLUMNS):
            batch_op.drop_column(column.name)
