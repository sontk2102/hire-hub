"""create applications, saved_jobs and candidate_cvs tables

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-22

CV bytes live in candidate_cvs.data (BYTEA on PostgreSQL): Render's
free filesystem is ephemeral, so local-disk uploads would vanish on
restart. One CV per candidate, capped at 2 MB by the API. Production
should move files to object storage (S3/Cloudinary) later.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    application_status = sa.Enum(
        "pending",
        "reviewing",
        "interview",
        "offer",
        "rejected",
        name="application_status",
    )

    op.create_table(
        "applications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("candidate_id", sa.Integer(), nullable=False),
        sa.Column("cover_letter", sa.Text(), nullable=True),
        sa.Column("status", application_status, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["candidate_id"], ["users.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "job_id", "candidate_id", name="uq_applications_job_candidate"
        ),
    )
    op.create_index(
        "ix_applications_id", "applications", ["id"], unique=False
    )
    op.create_index(
        "ix_applications_job_id", "applications", ["job_id"], unique=False
    )
    op.create_index(
        "ix_applications_candidate_id",
        "applications",
        ["candidate_id"],
        unique=False,
    )
    op.create_index(
        "ix_applications_status", "applications", ["status"], unique=False
    )
    op.create_index(
        "ix_applications_job_status",
        "applications",
        ["job_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_applications_candidate_created",
        "applications",
        ["candidate_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "saved_jobs",
        sa.Column("candidate_id", sa.Integer(), nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["candidate_id"], ["users.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("candidate_id", "job_id"),
    )
    op.create_index(
        "ix_saved_jobs_job_id", "saved_jobs", ["job_id"], unique=False
    )

    op.create_table(
        "candidate_cvs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("candidate_id", sa.Integer(), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=100), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["candidate_id"], ["users.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("candidate_id"),
    )
    op.create_index(
        "ix_candidate_cvs_id", "candidate_cvs", ["id"], unique=False
    )
    op.create_index(
        "ix_candidate_cvs_candidate_id",
        "candidate_cvs",
        ["candidate_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_candidate_cvs_candidate_id", table_name="candidate_cvs"
    )
    op.drop_index("ix_candidate_cvs_id", table_name="candidate_cvs")
    op.drop_table("candidate_cvs")
    op.drop_index("ix_saved_jobs_job_id", table_name="saved_jobs")
    op.drop_table("saved_jobs")
    op.drop_index(
        "ix_applications_candidate_created", table_name="applications"
    )
    op.drop_index("ix_applications_job_status", table_name="applications")
    op.drop_index("ix_applications_status", table_name="applications")
    op.drop_index(
        "ix_applications_candidate_id", table_name="applications"
    )
    op.drop_index("ix_applications_job_id", table_name="applications")
    op.drop_index("ix_applications_id", table_name="applications")
    op.drop_table("applications")
    sa.Enum(name="application_status").drop(op.get_bind(), checkfirst=True)
