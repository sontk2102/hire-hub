"""Applications, saved jobs, CV storage and dashboards (Tuần 3).

Ownership rules, enforced here rather than in routes:
- a candidate only ever sees/withdraws their own applications and
  saved jobs, and only downloads their own CV;
- a company only sees applicants (and their CVs) for jobs it owns,
  and only updates the status of those applications;
- draft/closed jobs are invisible to candidates, exactly like the
  public job detail endpoint, so applying/saving one is a 404.
"""

import hashlib
import io
import re
from dataclasses import dataclass
from pathlib import PurePosixPath, PureWindowsPath

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, defer, joinedload

from app.models.application import (
    Application,
    ApplicationStatus,
    CandidateCv,
    SavedJob,
)
from app.models.job import Job, JobStatus
from app.models.user import User, utcnow
from app.schemas.application import (
    ApplicationCreate,
    ApplicationResponse,
    CandidateDashboardResponse,
    CandidateSummary,
    CompanyDashboardResponse,
    CvMetadataResponse,
    JobSummary,
    SavedJobResponse,
)
from app.schemas.job import JobResponse
from app.models.chat import Conversation
from app.models.notification import Notification, NotificationType
from app.services import notification_service
from app.services.job_service import get_owned_job
from app.services.notification_service import (
    NotificationPublishEvent,
    PendingNotificationEvent,
)
from app.services.profile_service import get_company

STATUS_LABELS = {
    ApplicationStatus.PENDING: "đang chờ xử lý",
    ApplicationStatus.REVIEWING: "đang được xem xét",
    ApplicationStatus.INTERVIEW: "được mời phỏng vấn",
    ApplicationStatus.OFFER: "nhận được đề nghị việc làm (offer)",
    ApplicationStatus.REJECTED: "chưa phù hợp ở thời điểm này",
}

MAX_CV_SIZE_BYTES = 2 * 1024 * 1024  # 2 MB
PDF_MAGIC = b"%PDF-"

# Company-driven status state machine. ``offer``/``rejected`` are
# terminal; moving backwards or skipping a stage is a 409. Re-sending
# the current status is idempotent (200, no change) so retries and
# double-clicks in the UI do not error. There is no "withdrawn"
# status: a candidate withdraws by deleting a still-pending
# application (see withdraw_application).
ALLOWED_STATUS_TRANSITIONS: dict[ApplicationStatus, frozenset[ApplicationStatus]] = {
    ApplicationStatus.PENDING: frozenset(
        {ApplicationStatus.REVIEWING, ApplicationStatus.REJECTED}
    ),
    ApplicationStatus.REVIEWING: frozenset(
        {ApplicationStatus.INTERVIEW, ApplicationStatus.REJECTED}
    ),
    ApplicationStatus.INTERVIEW: frozenset(
        {ApplicationStatus.OFFER, ApplicationStatus.REJECTED}
    ),
    ApplicationStatus.OFFER: frozenset(),
    ApplicationStatus.REJECTED: frozenset(),
}


class ApplicationNotFoundError(Exception):
    pass


class ApplicationOwnershipError(Exception):
    pass


class DuplicateApplicationError(Exception):
    pass


class ApplicationStateError(Exception):
    """The application exists and is yours, but its state forbids this."""


class CvNotFoundError(Exception):
    pass


class CvValidationError(Exception):
    pass


class CvTooLargeError(Exception):
    pass


def _application_query():
    return select(Application).options(
        # Never load snapshot CV bytes for list/detail responses.
        defer(Application.cv_data),
        joinedload(Application.job).joinedload(Job.company),
        joinedload(Application.candidate).joinedload(User.candidate_profile),
    )


def _has_cv_ids(db: Session, candidate_ids: set[int]) -> set[int]:
    """Which candidates have a CV, selecting only ids — never CV bytes."""
    if not candidate_ids:
        return set()
    return set(
        db.scalars(
            select(CandidateCv.candidate_id).where(
                CandidateCv.candidate_id.in_(candidate_ids)
            )
        )
    )


def _to_response(application: Application, db: Session | None = None) -> ApplicationResponse:
    profile = application.candidate.candidate_profile
    return ApplicationResponse(
        id=application.id,
        job_id=application.job_id,
        candidate_id=application.candidate_id,
        cover_letter=application.cover_letter,
        status=application.status,
        # Snapshot semantics: true only if a CV was attached to this
        # application at apply time, whatever the candidate's current
        # CV looks like now.
        has_cv=application.cv_size_bytes is not None,
        cv_filename=application.cv_filename,
        cv_size_bytes=application.cv_size_bytes,
        job=JobSummary.model_validate(application.job),
        candidate=CandidateSummary(
            id=application.candidate.id,
            full_name=application.candidate.full_name,
            email=application.candidate.email,
            headline=profile.headline if profile else None,
            location=profile.location if profile else None,
            is_premium=(
                __import__("app.services.billing_service", fromlist=["is_premium"]).is_premium(db, application.candidate)
                if db is not None else False
            ),
            skills=[skill.name for skill in profile.skills] if profile else [],
        ),
        created_at=application.created_at,
        updated_at=application.updated_at,
    )


def _responses(
    db: Session, applications: list[Application]
) -> list[ApplicationResponse]:
    return [_to_response(a, db) for a in applications]


def _paginate_applications(db: Session, query, page: int, page_size: int):
    total = db.scalar(
        select(func.count()).select_from(
            query.with_only_columns(Application.id).subquery()
        )
    )
    items = list(
        db.scalars(
            query.order_by(Application.created_at.desc(), Application.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).unique()
    )
    return _responses(db, items), total or 0


def _get_published_job(db: Session, job_id: int) -> Job:
    job = db.scalar(
        select(Job).where(Job.id == job_id, Job.status == JobStatus.PUBLISHED)
    )
    if job is None:
        # Draft/closed look exactly like missing jobs to candidates.
        raise ApplicationNotFoundError(job_id)
    return job


# ---------------------------------------------------------------- applications


def apply_to_job(
    db: Session, user: User, job_id: int, data: ApplicationCreate
) -> tuple[ApplicationResponse, list[NotificationPublishEvent]]:
    job = _get_published_job(db, job_id)
    if (
        job.application_deadline is not None
        and utcnow().date() > job.application_deadline
    ):
        # Date semantics in UTC: applying on the deadline day itself
        # is still allowed. Saving an expired job stays allowed; only
        # applying is rejected (409, same family as duplicate/state).
        raise ApplicationStateError(
            "The application deadline for this job has passed"
        )
    existing = db.scalar(
        select(Application.id).where(
            Application.job_id == job.id,
            Application.candidate_id == user.id,
        )
    )
    if existing is not None:
        # Duplicate apply: no new application, no new notification.
        raise DuplicateApplicationError(job_id)
    # Snapshot the candidate's current CV (if any) onto the
    # application. Later replace/delete of the current CV, or a first
    # upload after applying, must not affect this application.
    current_cv = db.scalar(
        select(CandidateCv).where(CandidateCv.candidate_id == user.id)
    )
    application = Application(
        job_id=job.id,
        candidate_id=user.id,
        cover_letter=data.cover_letter,
        status=ApplicationStatus.PENDING,
        cv_filename=current_cv.filename if current_cv else None,
        cv_content_type=current_cv.content_type if current_cv else None,
        cv_size_bytes=current_cv.size_bytes if current_cv else None,
        cv_sha256=(
            hashlib.sha256(current_cv.data).hexdigest()
            if current_cv
            else None
        ),
        cv_data=bytes(current_cv.data) if current_cv else None,
        cv_snapshotted_at=utcnow() if current_cv else None,
    )
    db.add(application)
    pending: list[PendingNotificationEvent] = []
    try:
        db.flush()  # assign application.id inside the transaction
        company = job.company
        notification, created = notification_service.create_notification(
            db,
            recipient_id=company.owner_id,
            actor_id=user.id,
            type=NotificationType.APPLICATION_CREATED,
            title="Có hồ sơ ứng tuyển mới",
            body=(
                f"{user.full_name} đã nộp hồ sơ cho vị trí "
                f"“{job.title}”."
            ),
            link=f"/company/applications/{application.id}",
            application_id=application.id,
            job_id=job.id,
            metadata={
                "job_title": job.title,
                "company_name": company.name,
                "candidate_name": user.full_name,
                "status": ApplicationStatus.PENDING.value,
            },
            dedupe_key=(
                f"application_created:{application.id}:"
                f"{application.created_at.isoformat()}"
                f":recipient:{company.owner_id}"
            ),
        )
        event = notification_service.pending_event(
            notification, created=created
        )
        if event is not None:
            pending.append(event)
        db.commit()
    except IntegrityError as exc:  # race on the unique constraint
        # Application and notification roll back together; nothing
        # is published for the losing duplicate.
        db.rollback()
        raise DuplicateApplicationError(job_id) from exc
    created_application = db.scalar(
        _application_query().where(Application.id == application.id)
    )
    if created_application is None:  # withdrawn in the instant after commit
        raise ApplicationNotFoundError(application.id)
    # Publish payloads are built only now, after the commit.
    events = notification_service.materialize_events(db, pending)
    return _responses(db, [created_application])[0], events


def list_candidate_applications(
    db: Session,
    user: User,
    *,
    status: ApplicationStatus | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[ApplicationResponse], int]:
    query = _application_query().where(Application.candidate_id == user.id)
    if status is not None:
        query = query.where(Application.status == status)
    return _paginate_applications(db, query, page, page_size)


def withdraw_application(
    db: Session, user: User, application_id: int
) -> list[NotificationPublishEvent]:
    """A candidate may withdraw (delete) only their own pending
    application. The company owner is notified with a snapshot of
    the job/candidate names and a link that stays valid after the
    application (and its conversation) are deleted."""
    application = db.scalar(
        select(Application)
        .options(
            defer(Application.cv_data),
            joinedload(Application.job).joinedload(Job.company),
            joinedload(Application.candidate),
        )
        .where(Application.id == application_id)
    )
    if application is None:
        raise ApplicationNotFoundError(application_id)
    if application.candidate_id != user.id:
        raise ApplicationOwnershipError(application_id)
    if application.status != ApplicationStatus.PENDING:
        raise ApplicationStateError(
            "Only a pending application can be withdrawn"
        )
    job = application.job
    company = job.company
    candidate_name = application.candidate.full_name
    conversation_id = db.scalar(
        select(Conversation.id).where(
            Conversation.application_id == application_id
        )
    )
    # Repoint earlier notifications for this application/conversation
    # at pages that survive the deletion, and drop their FKs, so no
    # inbox row links to a deleted application or conversation.
    # Same transaction: if the conditional delete below loses a
    # race, everything here rolls back with it.
    stale = list(
        db.scalars(
            select(Notification).where(
                or_(
                    Notification.application_id == application_id,
                    Notification.conversation_id == conversation_id
                    if conversation_id is not None
                    else Notification.id.is_(None),
                )
            )
        )
    )
    for notification in stale:
        if notification.type == NotificationType.CHAT_MESSAGE:
            notification.link = "/messages"
        elif notification.recipient_id == company.owner_id:
            notification.link = f"/company/jobs/{job.id}/applications"
        elif notification.recipient_id == user.id:
            notification.link = "/candidate/applications"
        notification.application_id = None
        notification.conversation_id = None
        notification.aggregation_key = None
    # Conditional delete: if the company moved the application out of
    # "pending" between our read and this delete, rowcount is 0 and we
    # must not delete a reviewing/interview application.
    result = db.execute(
        delete(Application).where(
            Application.id == application_id,
            Application.candidate_id == user.id,
            Application.status == ApplicationStatus.PENDING,
        )
    )
    if result.rowcount == 0:
        db.rollback()
        current = db.get(Application, application_id)
        if current is None:
            raise ApplicationNotFoundError(application_id)
        raise ApplicationStateError(
            "Only a pending application can be withdrawn"
        )
    notification, created = notification_service.create_notification(
        db,
        recipient_id=company.owner_id,
        actor_id=user.id,
        type=NotificationType.APPLICATION_WITHDRAWN,
        title="Ứng viên đã rút hồ sơ",
        body=(
            f"{candidate_name} đã rút hồ sơ ứng tuyển vị trí "
            f"“{job.title}”."
        ),
        # Never link to the deleted application/conversation.
        link=f"/company/jobs/{job.id}/applications",
        application_id=None,
        job_id=job.id,
        conversation_id=None,
        metadata={
            "withdrawn_application_id": application_id,
            "job_title": job.title,
            "company_name": company.name,
            "candidate_name": candidate_name,
        },
        dedupe_key=(
            f"application_withdrawn:{application_id}:"
            f"{application.created_at.isoformat()}"
            f":recipient:{company.owner_id}"
        ),
    )
    pending: list[PendingNotificationEvent] = []
    event = notification_service.pending_event(
        notification, created=created
    )
    if event is not None:
        pending.append(event)
    db.commit()
    return notification_service.materialize_events(db, pending)


def list_job_applications(
    db: Session,
    user: User,
    job_id: int,
    *,
    status: ApplicationStatus | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[ApplicationResponse], int]:
    # Raises JobNotFoundError / JobOwnershipError for other companies.
    get_owned_job(db, user, job_id)
    query = _application_query().where(Application.job_id == job_id)
    if status is not None:
        query = query.where(Application.status == status)
    return _paginate_applications(db, query, page, page_size)


def _get_company_application(
    db: Session, user: User, application_id: int
) -> Application:
    application = db.scalar(
        _application_query().where(Application.id == application_id)
    )
    if application is None:
        raise ApplicationNotFoundError(application_id)
    company = get_company(db, user)
    if company is None or application.job.company_id != company.id:
        raise ApplicationOwnershipError(application_id)
    return application


def get_company_application(
    db: Session, user: User, application_id: int
) -> ApplicationResponse:
    application = _get_company_application(db, user, application_id)
    return _responses(db, [application])[0]


def update_application_status(
    db: Session, user: User, application_id: int, status: ApplicationStatus
) -> tuple[ApplicationResponse, list[NotificationPublishEvent]]:
    application = _get_company_application(db, user, application_id)
    pending: list[PendingNotificationEvent] = []
    if status != application.status:
        allowed = ALLOWED_STATUS_TRANSITIONS[application.status]
        if status not in allowed:
            allowed_text = (
                ", ".join(sorted(member.value for member in allowed))
                or "none (terminal status)"
            )
            raise ApplicationStateError(
                f"Cannot move application from "
                f"'{application.status.value}' to '{status.value}'; "
                f"allowed next statuses: {allowed_text}"
            )
        previous_status = application.status
        # Conditional update on the status we validated: if a
        # concurrent request already moved (or the candidate withdrew)
        # the application, rowcount is 0 instead of silently applying
        # a transition that was never validated from the new state.
        result = db.execute(
            update(Application)
            .where(
                Application.id == application_id,
                Application.status == previous_status,
            )
            .values(status=status, updated_at=utcnow())
        )
        if result.rowcount == 0:
            db.rollback()
            current = db.get(Application, application_id)
            if current is None:
                raise ApplicationNotFoundError(application_id)
            if current.status != status:
                raise ApplicationStateError(
                    "Application status changed concurrently; "
                    "reload and try again"
                )
            # Another request already set exactly this status (and
            # already notified): idempotent, no second notification.
        else:
            # Only the request that actually performed the
            # transition creates the notification, in the same
            # transaction. Re-sending the current status above
            # never reaches here.
            job = application.job
            notification, created = (
                notification_service.create_notification(
                    db,
                    recipient_id=application.candidate_id,
                    actor_id=user.id,
                    type=NotificationType.APPLICATION_STATUS_CHANGED,
                    title="Hồ sơ ứng tuyển đã được cập nhật",
                    body=(
                        f"Hồ sơ của bạn cho vị trí “{job.title}” tại "
                        f"{job.company.name} hiện "
                        f"{STATUS_LABELS[status]}."
                    ),
                    link="/candidate/applications",
                    application_id=application_id,
                    job_id=job.id,
                    metadata={
                        "job_title": job.title,
                        "company_name": job.company.name,
                        "previous_status": previous_status.value,
                        "status": status.value,
                    },
                    dedupe_key=(
                        f"application_status_changed:{application_id}:"
                        f"{application.created_at.isoformat()}:"
                        f"{previous_status.value}->{status.value}"
                        f":recipient:{application.candidate_id}"
                    ),
                )
            )
            event = notification_service.pending_event(
                notification, created=created
            )
            if event is not None:
                pending.append(event)
            db.commit()
    refreshed = db.scalar(
        _application_query().where(Application.id == application_id)
    )
    if refreshed is None:
        raise ApplicationNotFoundError(application_id)
    events = notification_service.materialize_events(db, pending)
    return _responses(db, [refreshed])[0], events


# ------------------------------------------------------------------ saved jobs


def _saved_job_response(saved: SavedJob) -> SavedJobResponse:
    return SavedJobResponse(
        job=JobResponse.model_validate(saved.job), saved_at=saved.created_at
    )


def _saved_job_query():
    return select(SavedJob).options(
        joinedload(SavedJob.job).joinedload(Job.company),
        joinedload(SavedJob.job).selectinload(Job.skills),
    )


def save_job(
    db: Session, user: User, job_id: int
) -> tuple[SavedJobResponse, bool]:
    """Idempotent: saving twice returns the same row, created=False."""
    job = _get_published_job(db, job_id)
    # Saving stays allowed after the deadline; only applying is blocked.
    existing = db.scalar(
        _saved_job_query().where(
            SavedJob.candidate_id == user.id, SavedJob.job_id == job.id
        )
    )
    if existing is not None:
        return _saved_job_response(existing), False
    saved = SavedJob(candidate_id=user.id, job_id=job.id)
    db.add(saved)
    try:
        db.commit()
    except IntegrityError:  # concurrent duplicate save
        db.rollback()
        existing = db.scalar(
            _saved_job_query().where(
                SavedJob.candidate_id == user.id, SavedJob.job_id == job.id
            )
        )
        if existing is None:
            # The job was deleted between the failed insert and the
            # re-read; report it exactly like a missing job.
            raise ApplicationNotFoundError(job_id)
        return _saved_job_response(existing), False
    created = db.scalar(
        _saved_job_query().where(
            SavedJob.candidate_id == user.id, SavedJob.job_id == job.id
        )
    )
    if created is None:  # unsaved/deleted in the instant after commit
        raise ApplicationNotFoundError(job_id)
    return _saved_job_response(created), True


def unsave_job(db: Session, user: User, job_id: int) -> None:
    """Idempotent, and still works after the job is closed."""
    saved = db.get(SavedJob, (user.id, job_id))
    if saved is not None:
        db.delete(saved)
        db.commit()


def list_saved_job_ids(db: Session, user: User) -> list[int]:
    """Ids only, so job cards can render save-button state cheaply."""
    return list(
        db.scalars(
            select(SavedJob.job_id).where(SavedJob.candidate_id == user.id)
        )
    )


def list_applied_job_ids(db: Session, user: User) -> list[int]:
    return list(
        db.scalars(
            select(Application.job_id).where(
                Application.candidate_id == user.id
            )
        )
    )


def list_saved_jobs(
    db: Session, user: User, *, page: int = 1, page_size: int = 10
) -> tuple[list[SavedJobResponse], int]:
    query = _saved_job_query().where(SavedJob.candidate_id == user.id)
    total = db.scalar(
        select(func.count()).select_from(
            query.with_only_columns(SavedJob.job_id).subquery()
        )
    )
    items = list(
        db.scalars(
            query.order_by(SavedJob.created_at.desc(), SavedJob.job_id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).unique()
    )
    return [_saved_job_response(item) for item in items], total or 0


# -------------------------------------------------------------------------- CV


def _sanitize_filename(filename: str | None) -> str:
    name = PureWindowsPath(PurePosixPath(filename or "cv.pdf").name).name
    name = re.sub(r"[\x00-\x1f\x7f\"\\;]", "", name).strip() or "cv.pdf"
    if not name.lower().endswith(".pdf"):
        name = f"{name}.pdf"
    if len(name) > 255:
        # Truncate the stem so the .pdf extension always survives.
        name = f"{name[:-4][:251]}.pdf"
    return name


# Dictionary keys / action types that make a CV unacceptable: scripts
# and embedded files have no place in a CV, and encrypted PDFs cannot
# be inspected (or reliably read by the company).
_FORBIDDEN_PDF_KEYS = frozenset(
    {
        "/JavaScript",
        "/JS",
        "/EmbeddedFile",
        "/EmbeddedFiles",
        "/Encrypt",
        "/Launch",
        "/SubmitForm",
        "/XFA",
        "/RichMedia",
        "/AA",
    }
)


def _pdf_contains_forbidden(obj, seen: set[int], depth: int = 0) -> bool:
    if depth > 30 or id(obj) in seen:
        return False
    seen.add(id(obj))
    try:
        resolved = obj.get_object() if hasattr(obj, "get_object") else obj
    except Exception:
        return False
    if isinstance(resolved, dict):
        for key, value in resolved.items():
            if str(key) in _FORBIDDEN_PDF_KEYS:
                return True
            if str(key) == "/S" and str(value) == "/JavaScript":
                return True
            if _pdf_contains_forbidden(value, seen, depth + 1):
                return True
    elif isinstance(resolved, (list, tuple)):
        return any(
            _pdf_contains_forbidden(item, seen, depth + 1)
            for item in resolved
        )
    return False


def _validate_pdf_structure(data: bytes) -> None:
    """Parse the PDF with pypdf instead of trusting the magic bytes.

    A file that merely starts with ``%PDF-`` (or is truncated/corrupt)
    is rejected, as are encrypted PDFs, PDFs without pages, and PDFs
    carrying JavaScript or embedded files.
    """
    if b"%%EOF" not in data[-2048:]:
        raise CvValidationError("CV must be a valid PDF file")
    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        if reader.is_encrypted:
            raise CvValidationError(
                "Encrypted PDF files are not accepted as CV"
            )
        if len(reader.pages) < 1:
            raise CvValidationError("CV PDF must contain at least one page")
        # Touch the first page so a broken page tree fails here too.
        _ = reader.pages[0].mediabox
        if _pdf_contains_forbidden(reader.trailer, set()):
            raise CvValidationError(
                "CV PDF must not contain JavaScript or embedded files"
            )
    except CvValidationError:
        raise
    except (PdfReadError, ValueError, KeyError, IndexError, OSError) as exc:
        raise CvValidationError("CV must be a valid PDF file") from exc
    except Exception as exc:  # pypdf raises assorted types on garbage
        raise CvValidationError("CV must be a valid PDF file") from exc


def validate_cv(filename: str | None, content_type: str | None, data: bytes) -> str:
    """Return the sanitized filename or raise a validation error.

    The declared content type, the PDF magic bytes and the actual PDF
    structure (parsed with pypdf) are all checked: renaming a text
    file to .pdf, spoofing the header, or truncating a real PDF is
    not enough.
    """
    if len(data) > MAX_CV_SIZE_BYTES:
        raise CvTooLargeError(
            f"CV must be at most {MAX_CV_SIZE_BYTES // (1024 * 1024)} MB"
        )
    if not data:
        raise CvValidationError("CV file is empty")
    if (content_type or "").split(";")[0].strip().lower() != "application/pdf":
        raise CvValidationError("CV must be a PDF file")
    if not data.startswith(PDF_MAGIC):
        raise CvValidationError("CV must be a PDF file")
    _validate_pdf_structure(data)
    return _sanitize_filename(filename)


def upload_cv(
    db: Session,
    user: User,
    *,
    filename: str | None,
    content_type: str | None,
    data: bytes,
) -> tuple[CvMetadataResponse, bool]:
    """Store (or replace) the candidate's CV bytes in PostgreSQL.

    See CandidateCv: Render's free disk is ephemeral, so the database
    is the durable store for this demo; production should use object
    storage (S3/Cloudinary) instead.
    """
    safe_name = validate_cv(filename, content_type, data)
    cv = db.scalar(
        select(CandidateCv)
        .options(defer(CandidateCv.data))
        .where(CandidateCv.candidate_id == user.id)
    )
    created = cv is None
    if created:
        cv = CandidateCv(candidate_id=user.id)
        db.add(cv)
    cv.filename = safe_name
    cv.content_type = "application/pdf"
    cv.size_bytes = len(data)
    cv.data = data
    cv.uploaded_at = utcnow()
    try:
        db.commit()
    except IntegrityError:
        # Two concurrent first uploads: unique candidate_id let one
        # insert win. Replace that row with this upload instead of 500.
        db.rollback()
        cv = db.scalar(
            select(CandidateCv).where(CandidateCv.candidate_id == user.id)
        )
        if cv is None:  # pragma: no cover - winner must exist
            raise
        created = False
        cv.filename = safe_name
        cv.content_type = "application/pdf"
        cv.size_bytes = len(data)
        cv.data = data
        cv.uploaded_at = utcnow()
        db.commit()
    db.refresh(cv, attribute_names=["filename", "content_type", "size_bytes", "uploaded_at"])
    return CvMetadataResponse.model_validate(cv), created


def get_cv_metadata(db: Session, user: User) -> CvMetadataResponse:
    cv = db.scalar(
        select(CandidateCv)
        .options(defer(CandidateCv.data))
        .where(CandidateCv.candidate_id == user.id)
    )
    if cv is None:
        raise CvNotFoundError(user.id)
    return CvMetadataResponse.model_validate(cv)


def delete_cv(db: Session, user: User) -> None:
    cv = db.scalar(
        select(CandidateCv.id).where(CandidateCv.candidate_id == user.id)
    )
    if cv is None:
        raise CvNotFoundError(user.id)
    db.execute(delete(CandidateCv).where(CandidateCv.id == cv))
    db.commit()


@dataclass(frozen=True)
class CvDownload:
    filename: str
    content_type: str
    size_bytes: int
    data: bytes


def download_own_cv(db: Session, user: User) -> CvDownload:
    """The candidate's *current* CV (not any application snapshot)."""
    cv = db.scalar(
        select(CandidateCv).where(CandidateCv.candidate_id == user.id)
    )
    if cv is None:
        raise CvNotFoundError(user.id)
    return CvDownload(
        filename=cv.filename,
        content_type=cv.content_type,
        size_bytes=cv.size_bytes,
        data=bytes(cv.data),
    )


def download_applicant_cv(
    db: Session, user: User, application_id: int
) -> CvDownload:
    """Only the company that owns the job may fetch the CV snapshot
    attached to this application at apply time. The candidate's
    current CV is never consulted here."""
    application = _get_company_application(db, user, application_id)
    if application.cv_data is None or application.cv_filename is None:
        raise CvNotFoundError(application_id)
    return CvDownload(
        filename=application.cv_filename,
        content_type=application.cv_content_type or "application/pdf",
        size_bytes=application.cv_size_bytes or len(application.cv_data),
        data=bytes(application.cv_data),
    )


# ------------------------------------------------------------------ dashboards


def _counts_by_status(db: Session, query, enum_cls) -> dict[str, int]:
    counts = {member.value: 0 for member in enum_cls}
    for status, count in db.execute(query):
        counts[status.value] = count
    return counts


def company_dashboard(db: Session, user: User) -> CompanyDashboardResponse:
    # Read path: no profile yet means an all-zero dashboard, not a
    # surprise INSERT from a GET request.
    company = get_company(db, user)
    if company is None:
        return CompanyDashboardResponse(
            total_jobs=0,
            jobs_by_status={member.value: 0 for member in JobStatus},
            total_applications=0,
            applications_by_status={
                member.value: 0 for member in ApplicationStatus
            },
            recent_applications=[],
        )
    jobs_by_status = _counts_by_status(
        db,
        select(Job.status, func.count(Job.id))
        .where(Job.company_id == company.id)
        .group_by(Job.status),
        JobStatus,
    )
    applications_by_status = _counts_by_status(
        db,
        select(Application.status, func.count(Application.id))
        .join(Application.job)
        .where(Job.company_id == company.id)
        .group_by(Application.status),
        ApplicationStatus,
    )
    recent = list(
        db.scalars(
            _application_query()
            .join(Application.job)
            .where(Job.company_id == company.id)
            .order_by(Application.created_at.desc(), Application.id.desc())
            .limit(5)
        ).unique()
    )
    return CompanyDashboardResponse(
        total_jobs=sum(jobs_by_status.values()),
        jobs_by_status=jobs_by_status,
        total_applications=sum(applications_by_status.values()),
        applications_by_status=applications_by_status,
        recent_applications=_responses(db, recent),
    )


def candidate_dashboard(db: Session, user: User) -> CandidateDashboardResponse:
    applications_by_status = _counts_by_status(
        db,
        select(Application.status, func.count(Application.id))
        .where(Application.candidate_id == user.id)
        .group_by(Application.status),
        ApplicationStatus,
    )
    saved_jobs = db.scalar(
        select(func.count(SavedJob.job_id)).where(
            SavedJob.candidate_id == user.id
        )
    )
    recent = list(
        db.scalars(
            _application_query()
            .where(Application.candidate_id == user.id)
            .order_by(Application.created_at.desc(), Application.id.desc())
            .limit(5)
        ).unique()
    )
    return CandidateDashboardResponse(
        total_applications=sum(applications_by_status.values()),
        applications_by_status=applications_by_status,
        saved_jobs=saved_jobs or 0,
        has_cv=user.id in _has_cv_ids(db, {user.id}),
        recent_applications=_responses(db, recent),
    )
