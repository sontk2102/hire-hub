"""Admin moderation: dashboard, users, jobs, applications, chat
metadata, audited message viewing, and the audit log itself.

Safety rules:
- RBAC: exactly one super admin bypasses permission checks; every
  other admin needs permissions from assigned roles (enforced in
  the routes via require_permission, backed by rbac_service).
- Admins cannot lock themselves, and admin accounts cannot be
  locked through the UI at all (prevents accidental lockout of the
  last admin; remove admin access via env/DB instead).
- No password hashes, tokens or CV bytes ever leave this layer.
- Chat content is metadata-only by default. Reading message bodies
  requires the explicit moderation call with a reason, and every
  such access writes an audit row. Message content is never edited.
- Lock/unlock user and close/reopen job always write audit rows.
"""

import json
import logging

from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, defer, joinedload

from app.core.config import settings
from app.core.security import hash_password
from app.models.application import Application, ApplicationStatus
from app.models.audit import AdminAuditLog
from app.models.chat import Conversation, Message
from app.models.job import Job, JobStatus
from app.models.profile import Company
from app.models.user import User, UserRole, utcnow
from app.schemas.admin import (
    AdminApplicationResponse,
    AdminAuditLogResponse,
    AdminConversationResponse,
    AdminDashboardResponse,
    AdminJobResponse,
    AdminUserResponse,
)
from app.models.notification import NotificationType
from app.schemas.chat import MessageResponse
from app.services import notification_service
from app.services.notification_service import (
    NotificationPublishEvent,
    PendingNotificationEvent,
)


logger = logging.getLogger(__name__)


class AdminNotFoundError(Exception):
    pass


class AdminStateError(Exception):
    """Action not allowed for this target/state (409)."""


def ensure_admin_from_env(db: Session) -> User | None:
    """Bootstrap the env-configured admin on startup.

    Creates the account only if the email is unused. An existing
    candidate/company with that email is never silently promoted,
    and an existing admin's password is never reset from env.

    RBAC: the env admin becomes the super admin only when no super
    admin exists yet; it never creates a second super admin.
    """
    if not settings.admin_email or not settings.admin_password:
        return None
    email = settings.admin_email.strip().lower()
    existing = db.scalar(select(User).where(User.email == email))
    if existing is not None:
        if existing.role != UserRole.ADMIN:
            logger.warning(
                "ADMIN_EMAIL %s already belongs to a %s account; "
                "not promoting it automatically",
                email,
                existing.role.value,
            )
            return None
        if not existing.is_active:
            logger.warning(
                "Env admin %s exists but is locked; not unlocking "
                "or resetting its password from env",
                email,
            )
            return existing
        if not existing.is_super_admin:
            from app.services import rbac_service

            # Promotes the oldest active admin (usually this one)
            # only when no super admin exists yet.
            rbac_service.ensure_super_admin(db)
            db.commit()
            db.refresh(existing)
        return existing
    super_exists = db.scalar(
        select(User.id).where(User.is_super_admin.is_(True))
    )
    admin = User(
        email=email,
        password_hash=hash_password(settings.admin_password),
        full_name=settings.admin_full_name.strip() or "HireHub Admin",
        role=UserRole.ADMIN,
        is_active=True,
        is_super_admin=super_exists is None,
    )
    db.add(admin)
    db.flush()
    _audit(
        db,
        admin,
        "admin.bootstrap_env",
        "user",
        admin.id,
        reason="Created from ADMIN_EMAIL/ADMIN_PASSWORD on startup",
        details={"email": email, "is_super_admin": admin.is_super_admin},
    )
    try:
        db.commit()
    except IntegrityError:
        # Another instance bootstrapped first.
        db.rollback()
        return db.scalar(select(User).where(User.email == email))
    db.refresh(admin)
    return admin


def _audit(
    db: Session,
    admin: User,
    action: str,
    target_type: str,
    target_id: int,
    *,
    reason: str | None = None,
    details: dict | None = None,
) -> AdminAuditLog:
    log = AdminAuditLog(
        admin_id=admin.id,
        admin_email=admin.email,
        action=action,
        target_type=target_type,
        target_id=target_id,
        reason=reason,
        details=json.dumps(details) if details else None,
    )
    db.add(log)
    return log


def _counts_by(db: Session, column, enum_cls) -> dict[str, int]:
    rows = db.execute(
        select(column, func.count()).group_by(column)
    ).all()
    counts = {member.value: 0 for member in enum_cls}
    for value, count in rows:
        key = value.value if hasattr(value, "value") else str(value)
        counts[key] = count
    return counts


def _user_response(
    user: User,
    *,
    applications_count: int = 0,
    jobs_count: int = 0,
    messages_count: int = 0,
) -> AdminUserResponse:
    return AdminUserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        is_active=user.is_active,
        is_super_admin=user.is_super_admin,
        company_name=user.company.name if user.company else None,
        headline=(
            user.candidate_profile.headline
            if user.candidate_profile
            else None
        ),
        applications_count=applications_count,
        jobs_count=jobs_count,
        messages_count=messages_count,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


def _user_counts(db: Session, user_ids: list[int]):
    if not user_ids:
        return {}, {}, {}
    applications = dict(
        db.execute(
            select(Application.candidate_id, func.count(Application.id))
            .where(Application.candidate_id.in_(user_ids))
            .group_by(Application.candidate_id)
        ).all()
    )
    jobs = dict(
        db.execute(
            select(Company.owner_id, func.count(Job.id))
            .join(Job, Job.company_id == Company.id)
            .where(Company.owner_id.in_(user_ids))
            .group_by(Company.owner_id)
        ).all()
    )
    messages = dict(
        db.execute(
            select(Message.sender_id, func.count(Message.id))
            .where(Message.sender_id.in_(user_ids))
            .group_by(Message.sender_id)
        ).all()
    )
    return applications, jobs, messages


def _users_with_counts(db: Session, users: list[User]):
    applications, jobs, messages = _user_counts(
        db, [user.id for user in users]
    )
    return [
        _user_response(
            user,
            applications_count=applications.get(user.id, 0),
            jobs_count=jobs.get(user.id, 0),
            messages_count=messages.get(user.id, 0),
        )
        for user in users
    ]


def _job_response(job: Job, applications_count: int = 0) -> AdminJobResponse:
    return AdminJobResponse(
        id=job.id,
        title=job.title,
        location=job.location,
        status=job.status,
        company_id=job.company_id,
        company_name=job.company.name,
        owner_email=job.company.owner.email,
        applications_count=applications_count,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


def _application_response(
    application: Application,
    *,
    conversation_id: int | None = None,
    messages_count: int = 0,
) -> AdminApplicationResponse:
    return AdminApplicationResponse(
        id=application.id,
        job_id=application.job_id,
        job_title=application.job.title,
        company_name=application.job.company.name,
        candidate_id=application.candidate_id,
        candidate_name=application.candidate.full_name,
        candidate_email=application.candidate.email,
        status=application.status,
        has_cv=application.cv_size_bytes is not None,
        conversation_id=conversation_id,
        messages_count=messages_count,
        created_at=application.created_at,
        updated_at=application.updated_at,
    )


def _conversation_response(
    conversation: Conversation,
    *,
    messages_count: int = 0,
    unread_count: int = 0,
) -> AdminConversationResponse:
    application = conversation.application
    return AdminConversationResponse(
        id=conversation.id,
        application_id=conversation.application_id,
        job_id=application.job_id,
        job_title=application.job.title,
        company_name=application.job.company.name,
        candidate_id=conversation.candidate_id,
        candidate_name=conversation.candidate.full_name,
        candidate_email=conversation.candidate.email,
        company_user_id=conversation.company_user_id,
        company_user_email=conversation.company_user.email,
        application_status=application.status,
        messages_count=messages_count,
        unread_count=unread_count,
        last_message_at=conversation.last_message_at,
        created_at=conversation.created_at,
    )


def _audit_response(log: AdminAuditLog) -> AdminAuditLogResponse:
    details = None
    if log.details:
        try:
            details = json.loads(log.details)
        except (TypeError, ValueError):
            details = None
    return AdminAuditLogResponse(
        id=log.id,
        admin_id=log.admin_id,
        admin_email=log.admin_email,
        action=log.action,
        target_type=log.target_type,
        target_id=log.target_id,
        reason=log.reason,
        details=details,
        created_at=log.created_at,
    )


def _paginate(db: Session, query, id_column, page: int, page_size: int):
    total = db.scalar(
        select(func.count()).select_from(
            query.with_only_columns(id_column).subquery()
        )
    )
    items = list(
        db.scalars(
            query.offset((page - 1) * page_size).limit(page_size)
        ).unique()
    )
    return items, total or 0


# ------------------------------------------------------------------ dashboard


def dashboard(
    db: Session, admin: User | None = None
) -> AdminDashboardResponse:
    # Aggregate counts need dashboard.view (route dependency).
    # Recent-item lists additionally need their own view
    # permission so the dashboard cannot bypass users/jobs/
    # moderation/audit restrictions. Super admin sees everything.
    if admin is None:
        allowed = {
            "users.view",
            "jobs.view",
            "moderation.view",
            "audit.view",
        }
    else:
        from app.services import rbac_service

        allowed = rbac_service.effective_permissions(db, admin)
    recent_users = list(
        db.scalars(
            select(User)
            .options(
                joinedload(User.company),
                joinedload(User.candidate_profile),
            )
            .order_by(User.created_at.desc(), User.id.desc())
            .limit(5)
        ).unique()
    )
    recent_jobs = list(
        db.scalars(
            select(Job)
            .options(joinedload(Job.company).joinedload(Company.owner))
            .order_by(Job.created_at.desc(), Job.id.desc())
            .limit(5)
        ).unique()
    )
    job_application_counts = dict(
        db.execute(
            select(Application.job_id, func.count(Application.id))
            .where(Application.job_id.in_([job.id for job in recent_jobs]))
            .group_by(Application.job_id)
        ).all()
    ) if recent_jobs else {}
    recent_applications = list(
        db.scalars(
            select(Application)
            .options(
                defer(Application.cv_data),
                joinedload(Application.job).joinedload(Job.company),
                joinedload(Application.candidate),
            )
            .order_by(Application.created_at.desc(), Application.id.desc())
            .limit(5)
        ).unique()
    )
    recent_audit = list(
        db.scalars(
            select(AdminAuditLog)
            .order_by(AdminAuditLog.created_at.desc(), AdminAuditLog.id.desc())
            .limit(5)
        )
    )
    return AdminDashboardResponse(
        total_users=db.scalar(select(func.count()).select_from(User)) or 0,
        users_by_role=_counts_by(db, User.role, UserRole),
        locked_users=db.scalar(
            select(func.count())
            .select_from(User)
            .where(User.is_active.is_(False))
        )
        or 0,
        total_companies=db.scalar(
            select(func.count()).select_from(Company)
        )
        or 0,
        total_jobs=db.scalar(select(func.count()).select_from(Job)) or 0,
        jobs_by_status=_counts_by(db, Job.status, JobStatus),
        total_applications=db.scalar(
            select(func.count()).select_from(Application)
        )
        or 0,
        applications_by_status=_counts_by(
            db, Application.status, ApplicationStatus
        ),
        total_conversations=db.scalar(
            select(func.count()).select_from(Conversation)
        )
        or 0,
        total_messages=db.scalar(
            select(func.count()).select_from(Message)
        )
        or 0,
        unread_messages=db.scalar(
            select(func.count())
            .select_from(Message)
            .where(Message.read_at.is_(None))
        )
        or 0,
        recent_users=(
            _users_with_counts(db, recent_users)
            if "users.view" in allowed
            else []
        ),
        recent_jobs=(
            [
                _job_response(job, job_application_counts.get(job.id, 0))
                for job in recent_jobs
            ]
            if "jobs.view" in allowed
            else []
        ),
        recent_applications=(
            [
                _application_response(application)
                for application in recent_applications
            ]
            if "moderation.view" in allowed
            else []
        ),
        recent_audit_logs=(
            [_audit_response(log) for log in recent_audit]
            if "audit.view" in allowed
            else []
        ),
    )


# ---------------------------------------------------------------------- users


def list_users(
    db: Session,
    *,
    search: str | None = None,
    role: UserRole | None = None,
    is_active: bool | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[AdminUserResponse], int]:
    query = (
        select(User)
        .options(
            joinedload(User.company), joinedload(User.candidate_profile)
        )
        .order_by(User.created_at.desc(), User.id.desc())
    )
    if search:
        pattern = f"%{search.strip()}%"
        query = query.where(
            or_(
                User.email.ilike(pattern),
                User.full_name.ilike(pattern),
            )
        )
    if role is not None:
        query = query.where(User.role == role)
    if is_active is not None:
        query = query.where(User.is_active.is_(is_active))
    users, total = _paginate(db, query, User.id, page, page_size)
    return _users_with_counts(db, users), total


def get_user(db: Session, user_id: int) -> AdminUserResponse:
    user = db.scalar(
        select(User)
        .options(
            joinedload(User.company), joinedload(User.candidate_profile)
        )
        .where(User.id == user_id)
    )
    if user is None:
        raise AdminNotFoundError(user_id)
    return _users_with_counts(db, [user])[0]


def set_user_active(
    db: Session,
    admin: User,
    user_id: int,
    is_active: bool,
    reason: str | None = None,
) -> tuple[AdminUserResponse, list[NotificationPublishEvent]]:
    user = db.get(User, user_id)
    if user is None:
        raise AdminNotFoundError(user_id)
    if user.id == admin.id:
        raise AdminStateError("You cannot lock your own account")
    if user.is_super_admin and not is_active:
        raise AdminStateError(
            "The super admin account cannot be locked"
        )
    if user.role == UserRole.ADMIN and not is_active:
        raise AdminStateError(
            "Admin accounts cannot be locked from the admin area"
        )
    pending: list[PendingNotificationEvent] = []
    if user.is_active != is_active:
        previous_active = user.is_active
        # Conditional update: only the request that actually flips
        # the flag writes audit + notification. A concurrent or
        # repeated no-op creates neither.
        result = db.execute(
            update(User)
            .where(User.id == user_id, User.is_active == previous_active)
            .values(is_active=is_active, updated_at=utcnow())
        )
        if result.rowcount == 0:
            db.rollback()
            current = db.get(User, user_id)
            if current is None:
                raise AdminNotFoundError(user_id)
            if current.is_active != is_active:
                raise AdminStateError(
                    "User status changed concurrently; "
                    "reload and try again"
                )
        else:
            log = _audit(
                db,
                admin,
                "user.unlock" if is_active else "user.lock",
                "user",
                user.id,
                reason=reason,
                details={"email": user.email, "role": user.role.value},
            )
            db.flush()  # audit id keys this occurrence's dedupe
            # The notification is stored even when locking: the
            # user cannot log in while locked, but sees it after
            # being unlocked. The admin's reason stays in the
            # audit log and is never copied into the notification.
            notification, created = (
                notification_service.create_notification(
                    db,
                    recipient_id=user.id,
                    actor_id=admin.id,
                    type=(
                        NotificationType.ADMIN_USER_UNLOCKED
                        if is_active
                        else NotificationType.ADMIN_USER_LOCKED
                    ),
                    title=(
                        "Tài khoản đã được mở khóa"
                        if is_active
                        else "Tài khoản đã bị khóa"
                    ),
                    body=(
                        "Tài khoản của bạn đã được mở khóa. "
                        "Bạn có thể đăng nhập lại bình thường."
                        if is_active
                        else "Tài khoản của bạn đã bị khóa bởi quản "
                        "trị viên. Vui lòng liên hệ bộ phận hỗ trợ "
                        "nếu bạn cần thêm thông tin."
                    ),
                    link=(
                        "/admin"
                        if user.role == UserRole.ADMIN
                        else "/profile"
                    ),
                    metadata={
                        "previous_is_active": previous_active,
                        "is_active": is_active,
                        "role": user.role.value,
                    },
                    dedupe_key=(
                        f"admin_user_status:{log.id}"
                        f":recipient:{user.id}"
                    ),
                )
            )
            event = notification_service.pending_event(
                notification, created=created
            )
            if event is not None:
                pending.append(event)
            db.commit()
    events = notification_service.materialize_events(db, pending)
    return get_user(db, user_id), events


# ----------------------------------------------------------------------- jobs


def list_jobs(
    db: Session,
    *,
    search: str | None = None,
    status: JobStatus | None = None,
    company_id: int | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[AdminJobResponse], int]:
    query = (
        select(Job)
        .options(joinedload(Job.company).joinedload(Company.owner))
        .order_by(Job.created_at.desc(), Job.id.desc())
    )
    if search:
        pattern = f"%{search.strip()}%"
        query = query.join(Company, Job.company_id == Company.id).where(
            or_(
                Job.title.ilike(pattern),
                Job.location.ilike(pattern),
                Company.name.ilike(pattern),
            )
        )
    if status is not None:
        query = query.where(Job.status == status)
    if company_id is not None:
        query = query.where(Job.company_id == company_id)
    jobs, total = _paginate(db, query, Job.id, page, page_size)
    counts = (
        dict(
            db.execute(
                select(Application.job_id, func.count(Application.id))
                .where(Application.job_id.in_([job.id for job in jobs]))
                .group_by(Application.job_id)
            ).all()
        )
        if jobs
        else {}
    )
    return (
        [_job_response(job, counts.get(job.id, 0)) for job in jobs],
        total,
    )


def get_job(db: Session, job_id: int) -> AdminJobResponse:
    job = db.scalar(
        select(Job)
        .options(joinedload(Job.company).joinedload(Company.owner))
        .where(Job.id == job_id)
    )
    if job is None:
        raise AdminNotFoundError(job_id)
    count = db.scalar(
        select(func.count())
        .select_from(Application)
        .where(Application.job_id == job_id)
    )
    return _job_response(job, count or 0)


def set_job_status(
    db: Session,
    admin: User,
    job_id: int,
    status: JobStatus,
    reason: str | None = None,
) -> tuple[AdminJobResponse, list[NotificationPublishEvent]]:
    if status == JobStatus.DRAFT:
        raise AdminStateError(
            "Admins can close or reopen a job, not move it to draft"
        )
    job = db.scalar(
        select(Job)
        .options(joinedload(Job.company).joinedload(Company.owner))
        .where(Job.id == job_id)
    )
    if job is None:
        raise AdminNotFoundError(job_id)
    allowed = {
        (JobStatus.PUBLISHED, JobStatus.CLOSED),
        (JobStatus.DRAFT, JobStatus.CLOSED),
        (JobStatus.CLOSED, JobStatus.PUBLISHED),
    }
    if job.status != status and (job.status, status) not in allowed:
        raise AdminStateError(
            "Admins can only close a draft/published job or reopen "
            "a closed one; publishing a draft is the company's call"
        )
    if (
        job.status == JobStatus.CLOSED
        and status == JobStatus.PUBLISHED
        and job.application_deadline is not None
        and job.application_deadline < utcnow().date()
    ):
        raise AdminStateError(
            "This job's application deadline has passed; extend it "
            "before reopening"
        )
    if job.status == JobStatus.CLOSED and status == JobStatus.PUBLISHED:
        # Admin reopen still respects the company's plan quota.
        from app.services import billing_service

        try:
            billing_service.ensure_company_can_publish(db, job.company.owner)
        except billing_service.QuotaExceededError as exc:
            raise AdminStateError(
                "Công ty đã đạt giới hạn số tin đang đăng của gói "
                f"hiện tại ({exc.extra.get('used')}/{exc.extra.get('limit')}); "
                "không thể mở lại tin cho đến khi nâng cấp hoặc đóng tin khác"
            ) from exc
    pending: list[PendingNotificationEvent] = []
    if job.status != status:
        previous = job.status
        # Conditional update, as in set_user_active: a no-op or a
        # concurrent duplicate writes no audit row and no
        # notification; each real close/reopen cycle notifies
        # again (dedupe is keyed by the audit row, not the status).
        result = db.execute(
            update(Job)
            .where(Job.id == job_id, Job.status == previous)
            .values(status=status, updated_at=utcnow())
        )
        if result.rowcount == 0:
            db.rollback()
            current = db.get(Job, job_id)
            if current is None:
                raise AdminNotFoundError(job_id)
            if current.status != status:
                raise AdminStateError(
                    "Job status changed concurrently; "
                    "reload and try again"
                )
        else:
            log = _audit(
                db,
                admin,
                "job.reopen"
                if status == JobStatus.PUBLISHED
                else "job.close",
                "job",
                job.id,
                reason=reason,
                details={
                    "title": job.title,
                    "from": previous.value,
                    "to": status.value,
                },
            )
            db.flush()
            owner_id = job.company.owner_id
            reopened = status == JobStatus.PUBLISHED
            notification, created = (
                notification_service.create_notification(
                    db,
                    recipient_id=owner_id,
                    actor_id=admin.id,
                    type=(
                        NotificationType.ADMIN_JOB_REOPENED
                        if reopened
                        else NotificationType.ADMIN_JOB_CLOSED
                    ),
                    title=(
                        "Tin tuyển dụng đã được mở lại"
                        if reopened
                        else "Tin tuyển dụng đã bị đóng"
                    ),
                    body=(
                        f"Tin “{job.title}” đã được quản trị viên "
                        + (
                            "mở lại và hiển thị công khai."
                            if reopened
                            else "đóng và không còn hiển thị công khai."
                        )
                    ),
                    link=f"/company/jobs/{job.id}/edit",
                    job_id=job.id,
                    metadata={
                        "job_title": job.title,
                        "company_name": job.company.name,
                        "previous_status": previous.value,
                        "status": status.value,
                    },
                    dedupe_key=(
                        f"admin_job_status:{log.id}"
                        f":recipient:{owner_id}"
                    ),
                )
            )
            event = notification_service.pending_event(
                notification, created=created
            )
            if event is not None:
                pending.append(event)
            if reopened:
                from app.services import job_service

                db.refresh(job)
                pending.extend(
                    job_service.notify_saved_search_matches(db, job, admin)
                )
            db.commit()
    events = notification_service.materialize_events(db, pending)
    return get_job(db, job_id), events


# --------------------------------------------------------------- applications


def list_applications(
    db: Session,
    *,
    search: str | None = None,
    status: ApplicationStatus | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[AdminApplicationResponse], int]:
    query = (
        select(Application)
        .options(
            defer(Application.cv_data),
            joinedload(Application.job).joinedload(Job.company),
            joinedload(Application.candidate),
        )
        .order_by(Application.created_at.desc(), Application.id.desc())
    )
    if search:
        pattern = f"%{search.strip()}%"
        query = (
            query.join(Job, Application.job_id == Job.id)
            .join(User, Application.candidate_id == User.id)
            .where(
                or_(
                    Job.title.ilike(pattern),
                    User.full_name.ilike(pattern),
                    User.email.ilike(pattern),
                )
            )
        )
    if status is not None:
        query = query.where(Application.status == status)
    applications, total = _paginate(
        db, query, Application.id, page, page_size
    )
    application_ids = [application.id for application in applications]
    conversations = (
        dict(
            db.execute(
                select(Conversation.application_id, Conversation.id).where(
                    Conversation.application_id.in_(application_ids)
                )
            ).all()
        )
        if application_ids
        else {}
    )
    message_counts = (
        dict(
            db.execute(
                select(
                    Conversation.application_id, func.count(Message.id)
                )
                .join(
                    Message,
                    Message.conversation_id == Conversation.id,
                )
                .where(
                    Conversation.application_id.in_(application_ids)
                )
                .group_by(Conversation.application_id)
            ).all()
        )
        if application_ids
        else {}
    )
    return (
        [
            _application_response(
                application,
                conversation_id=conversations.get(application.id),
                messages_count=message_counts.get(application.id, 0),
            )
            for application in applications
        ],
        total,
    )


# --------------------------------------------------------------- conversations


def _conversation_query():
    return select(Conversation).options(
        joinedload(Conversation.application)
        .options(defer(Application.cv_data))
        .joinedload(Application.job)
        .joinedload(Job.company),
        joinedload(Conversation.candidate),
        joinedload(Conversation.company_user),
    )


def _conversation_counts(db: Session, conversation_ids: list[int]):
    if not conversation_ids:
        return {}, {}
    totals = dict(
        db.execute(
            select(Message.conversation_id, func.count(Message.id))
            .where(Message.conversation_id.in_(conversation_ids))
            .group_by(Message.conversation_id)
        ).all()
    )
    unread = dict(
        db.execute(
            select(Message.conversation_id, func.count(Message.id))
            .where(
                Message.conversation_id.in_(conversation_ids),
                Message.read_at.is_(None),
            )
            .group_by(Message.conversation_id)
        ).all()
    )
    return totals, unread


def list_conversations(
    db: Session,
    *,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[AdminConversationResponse], int]:
    activity = func.coalesce(
        Conversation.last_message_at, Conversation.created_at
    )
    query = _conversation_query().order_by(
        activity.desc(), Conversation.id.desc()
    )
    if search:
        pattern = f"%{search.strip()}%"
        query = (
            query.join(
                Application,
                Conversation.application_id == Application.id,
            )
            .join(Job, Application.job_id == Job.id)
            .where(
                or_(
                    Job.title.ilike(pattern),
                    Conversation.candidate.has(
                        User.email.ilike(pattern)
                    ),
                    Conversation.candidate.has(
                        User.full_name.ilike(pattern)
                    ),
                    Conversation.company_user.has(
                        User.email.ilike(pattern)
                    ),
                )
            )
        )
    conversations, total = _paginate(
        db, query, Conversation.id, page, page_size
    )
    totals, unread = _conversation_counts(
        db, [conversation.id for conversation in conversations]
    )
    return (
        [
            _conversation_response(
                conversation,
                messages_count=totals.get(conversation.id, 0),
                unread_count=unread.get(conversation.id, 0),
            )
            for conversation in conversations
        ],
        total,
    )


def view_conversation_messages(
    db: Session,
    admin: User,
    conversation_id: int,
    *,
    reason: str,
    before_id: int | None = None,
    limit: int = 50,
) -> tuple[AdminConversationResponse, list[MessageResponse], bool, int | None]:
    """Explicit moderation access to message bodies. The reason is
    mandatory and every call is audit-logged before returning data."""
    reason = (reason or "").strip()
    if len(reason) < 3:
        raise AdminStateError(
            "A moderation reason is required to view message content"
        )
    conversation = db.scalar(
        _conversation_query().where(Conversation.id == conversation_id)
    )
    if conversation is None:
        raise AdminNotFoundError(conversation_id)
    _audit(
        db,
        admin,
        "conversation.view_messages",
        "conversation",
        conversation.id,
        reason=reason,
        details={
            "application_id": conversation.application_id,
            "before_id": before_id,
            "limit": limit,
        },
    )
    db.commit()

    query = select(Message).where(
        Message.conversation_id == conversation_id
    )
    if before_id is not None:
        query = query.where(Message.id < before_id)
    messages = list(
        db.scalars(query.order_by(Message.id.desc()).limit(limit + 1))
    )
    has_more = len(messages) > limit
    messages = list(reversed(messages[:limit]))
    totals, unread = _conversation_counts(db, [conversation_id])
    return (
        _conversation_response(
            conversation,
            messages_count=totals.get(conversation_id, 0),
            unread_count=unread.get(conversation_id, 0),
        ),
        [
            MessageResponse(
                id=message.id,
                conversation_id=message.conversation_id,
                sender_id=message.sender_id,
                body=message.body,
                client_message_id=message.client_message_id,
                read_at=message.read_at,
                created_at=message.created_at,
            )
            for message in messages
        ],
        has_more,
        messages[0].id if has_more and messages else None,
    )


# ------------------------------------------------------------------ audit log


def list_audit_logs(
    db: Session,
    *,
    action: str | None = None,
    target_type: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[AdminAuditLogResponse], int]:
    query = select(AdminAuditLog).order_by(
        AdminAuditLog.created_at.desc(), AdminAuditLog.id.desc()
    )
    if action:
        query = query.where(AdminAuditLog.action == action)
    if target_type:
        query = query.where(AdminAuditLog.target_type == target_type)
    logs, total = _paginate(db, query, AdminAuditLog.id, page, page_size)
    return [_audit_response(log) for log in logs], total
