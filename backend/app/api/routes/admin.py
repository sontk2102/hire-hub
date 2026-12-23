"""Admin-only moderation API. Every route requires role=admin:
guests get 401, candidate/company get 403."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.db.session import get_db
from app.models.application import ApplicationStatus
from app.models.job import JobStatus
from app.models.user import User, UserRole
from app.schemas.admin import (
    AdminApplicationListResponse,
    AdminAuditLogListResponse,
    AdminConversationListResponse,
    AdminConversationMessagesResponse,
    AdminConversationViewRequest,
    AdminDashboardResponse,
    AdminJobListResponse,
    AdminJobResponse,
    AdminJobStatusUpdate,
    AdminUserListResponse,
    AdminUserResponse,
    AdminUserStatusUpdate,
)
from app.services import admin_service, notification_service
from app.services.chat_realtime import chat_manager
from app.services.notification_realtime import notification_manager
from app.services.admin_service import AdminNotFoundError, AdminStateError

router = APIRouter(prefix="/admin", tags=["admin"])

admin_only = require_role(UserRole.ADMIN)


def _raise_for_error(exc: Exception) -> None:
    if isinstance(exc, AdminNotFoundError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Not found"
        ) from exc
    if isinstance(exc, AdminStateError):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    raise exc


@router.get("/dashboard", response_model=AdminDashboardResponse)
def dashboard(
    _admin: User = Depends(admin_only),
    db: Session = Depends(get_db),
):
    return admin_service.dashboard(db)


@router.get("/users", response_model=AdminUserListResponse)
def list_users(
    search: str | None = Query(default=None, max_length=200),
    role: UserRole | None = None,
    is_active: bool | None = None,
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=20, ge=1, le=100),
    _admin: User = Depends(admin_only),
    db: Session = Depends(get_db),
):
    items, total = admin_service.list_users(
        db,
        search=search,
        role=role,
        is_active=is_active,
        page=page,
        page_size=page_size,
    )
    return AdminUserListResponse(
        items=items, total=total, page=page, page_size=page_size
    )


@router.get("/users/{user_id}", response_model=AdminUserResponse)
def read_user(
    user_id: int,
    _admin: User = Depends(admin_only),
    db: Session = Depends(get_db),
):
    try:
        return admin_service.get_user(db, user_id)
    except AdminNotFoundError as exc:
        _raise_for_error(exc)


@router.patch("/users/{user_id}/status", response_model=AdminUserResponse)
async def update_user_status(
    user_id: int,
    data: AdminUserStatusUpdate,
    admin: User = Depends(admin_only),
    db: Session = Depends(get_db),
):
    try:
        result, events = await run_in_threadpool(
            admin_service.set_user_active,
            db,
            admin,
            user_id,
            data.is_active,
            data.reason,
        )
    except (AdminNotFoundError, AdminStateError) as exc:
        _raise_for_error(exc)
    # Committed already. For a lock, the per-event active check
    # refuses delivery to the locked user's sockets (the row is
    # stored and seen after unlock); for an unlock it pushes live.
    await notification_service.publish_events(events)
    if not data.is_active:
        # Cut live chat + notification sockets immediately; a
        # locked account must stop receiving realtime events, not
        # just fail REST calls.
        await chat_manager.disconnect_user(user_id)
        await notification_manager.disconnect_user(user_id)
    return result


@router.get("/jobs", response_model=AdminJobListResponse)
def list_jobs(
    search: str | None = Query(default=None, max_length=200),
    status_filter: JobStatus | None = Query(default=None, alias="status"),
    company_id: int | None = Query(default=None, ge=1),
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=20, ge=1, le=100),
    _admin: User = Depends(admin_only),
    db: Session = Depends(get_db),
):
    items, total = admin_service.list_jobs(
        db,
        search=search,
        status=status_filter,
        company_id=company_id,
        page=page,
        page_size=page_size,
    )
    return AdminJobListResponse(
        items=items, total=total, page=page, page_size=page_size
    )


@router.get("/jobs/{job_id}", response_model=AdminJobResponse)
def read_job(
    job_id: int,
    _admin: User = Depends(admin_only),
    db: Session = Depends(get_db),
):
    try:
        return admin_service.get_job(db, job_id)
    except AdminNotFoundError as exc:
        _raise_for_error(exc)


@router.patch("/jobs/{job_id}/status", response_model=AdminJobResponse)
async def update_job_status(
    job_id: int,
    data: AdminJobStatusUpdate,
    admin: User = Depends(admin_only),
    db: Session = Depends(get_db),
):
    try:
        result, events = await run_in_threadpool(
            admin_service.set_job_status,
            db,
            admin,
            job_id,
            data.status,
            data.reason,
        )
    except (AdminNotFoundError, AdminStateError) as exc:
        _raise_for_error(exc)
    await notification_service.publish_events(events)
    return result


@router.get("/applications", response_model=AdminApplicationListResponse)
def list_applications(
    search: str | None = Query(default=None, max_length=200),
    status_filter: ApplicationStatus | None = Query(
        default=None, alias="status"
    ),
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=20, ge=1, le=100),
    _admin: User = Depends(admin_only),
    db: Session = Depends(get_db),
):
    items, total = admin_service.list_applications(
        db,
        search=search,
        status=status_filter,
        page=page,
        page_size=page_size,
    )
    return AdminApplicationListResponse(
        items=items, total=total, page=page, page_size=page_size
    )


@router.get(
    "/conversations", response_model=AdminConversationListResponse
)
def list_conversations(
    search: str | None = Query(default=None, max_length=200),
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=20, ge=1, le=100),
    _admin: User = Depends(admin_only),
    db: Session = Depends(get_db),
):
    """Metadata only — no message bodies or previews here."""
    items, total = admin_service.list_conversations(
        db, search=search, page=page, page_size=page_size
    )
    return AdminConversationListResponse(
        items=items, total=total, page=page, page_size=page_size
    )


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=AdminConversationMessagesResponse,
)
def view_conversation_messages(
    conversation_id: int,
    payload: AdminConversationViewRequest,
    admin: User = Depends(admin_only),
    db: Session = Depends(get_db),
):
    """Explicit moderation access. The reason travels in the POST
    body (never the URL/logs), is mandatory, and every call writes
    an audit log row."""
    try:
        conversation, items, has_more, next_before_id = (
            admin_service.view_conversation_messages(
                db,
                admin,
                conversation_id,
                reason=payload.reason,
                before_id=payload.before_id,
                limit=payload.limit,
            )
        )
    except (AdminNotFoundError, AdminStateError) as exc:
        _raise_for_error(exc)
    return AdminConversationMessagesResponse(
        conversation=conversation,
        items=items,
        has_more=has_more,
        next_before_id=next_before_id,
    )


@router.get("/audit-logs", response_model=AdminAuditLogListResponse)
def list_audit_logs(
    action: str | None = Query(default=None, max_length=100),
    target_type: str | None = Query(default=None, max_length=50),
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=20, ge=1, le=100),
    _admin: User = Depends(admin_only),
    db: Session = Depends(get_db),
):
    items, total = admin_service.list_audit_logs(
        db,
        action=action,
        target_type=target_type,
        page=page,
        page_size=page_size,
    )
    return AdminAuditLogListResponse(
        items=items, total=total, page=page, page_size=page_size
    )
