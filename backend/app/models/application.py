import enum
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.user import utcnow

if TYPE_CHECKING:
    from app.models.chat import Conversation
    from app.models.job import Job
    from app.models.user import User


class ApplicationStatus(str, enum.Enum):
    PENDING = "pending"
    REVIEWING = "reviewing"
    INTERVIEW = "interview"
    OFFER = "offer"
    REJECTED = "rejected"


def _enum(enum_cls, name: str) -> Enum:
    # Same convention as app/models/job.py: store lowercase values.
    return Enum(
        enum_cls,
        name=name,
        values_callable=lambda cls: [member.value for member in cls],
    )


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (
        # One application per candidate per job, enforced by the DB as
        # well as the service layer (which turns it into a 409).
        UniqueConstraint(
            "job_id", "candidate_id", name="uq_applications_job_candidate"
        ),
        Index("ix_applications_job_status", "job_id", "status"),
        Index("ix_applications_candidate_created", "candidate_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    job_id: Mapped[int] = mapped_column(
        ForeignKey("jobs.id", ondelete="CASCADE"), index=True
    )
    candidate_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    cover_letter: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Immutable snapshot of the candidate's CV at apply time (migration
    # 0005). All columns are nullable: a candidate who applied without a
    # CV (or an application created before 0005) has no snapshot, and a
    # CV uploaded/replaced/deleted afterwards must never change what the
    # company can download for this application. Listing/detail queries
    # must defer ``cv_data`` and only expose ``has_cv``/metadata.
    cv_filename: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    cv_content_type: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
    cv_size_bytes: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )
    cv_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    cv_data: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    cv_snapshotted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status: Mapped[ApplicationStatus] = mapped_column(
        _enum(ApplicationStatus, "application_status"),
        default=ApplicationStatus.PENDING,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    job: Mapped["Job"] = relationship(back_populates="applications")
    candidate: Mapped["User"] = relationship(back_populates="applications")
    # Withdrawing deletes the application, which cascades to the
    # conversation and its messages.
    conversation: Mapped["Conversation | None"] = relationship(
        back_populates="application",
        uselist=False,
        cascade="all, delete-orphan",
    )


class SavedJob(Base):
    __tablename__ = "saved_jobs"

    candidate_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    job_id: Mapped[int] = mapped_column(
        ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )

    job: Mapped["Job"] = relationship(back_populates="saved_by")
    candidate: Mapped["User"] = relationship(back_populates="saved_jobs")


class CandidateCv(Base):
    """A candidate's current CV, stored as bytes in PostgreSQL.

    Render's free filesystem is ephemeral, so writing uploads to local
    disk would lose them on every restart/redeploy. Storing the bytes
    in the database (capped at 2 MB, one CV per candidate) is
    demo-appropriate and keeps the single-service deployment simple.
    For real production traffic this should move to object storage
    (S3/Cloudinary) and this table would keep only the object key +
    metadata. Listing endpoints must never select ``data``.
    """

    __tablename__ = "candidate_cvs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    candidate_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True
    )
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    data: Mapped[bytes] = mapped_column(LargeBinary)
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
