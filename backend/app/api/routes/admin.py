"""Admin moderation + RBAC API.

Every route requires role=admin (guests 401, candidate/company
403) AND the matching RBAC permission. The single super admin
bypasses permission checks; regular admins need the permission
through an assigned role, checked from the DB on every request."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.api.deps import (
    ensure_permission,
    require_any_permission,
    require_permission,
    require_role,
)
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
    AdminAccountCreate,
    AdminAccountResponse,
    AdminMePermissionsResponse,
    AdminRoleCreate,
    AdminRoleResponse,
    AdminRolesUpdate,
    AdminRoleUpdate,
    AdminUserListResponse,
    AdminUserResponse,
    AdminUserStatusUpdate,
    PermissionResponse,
)
from app.services import admin_service, notification_service, rbac_service
from app.services.chat_realtime import chat_manager
from app.services.notification_realtime import notification_manager
from app.services.admin_service import AdminNotFoundError, AdminStateError

router = APIRouter(prefix="/admin", tags=["admin"])

admin_only = require_role(UserRole.ADMIN)


def _raise_for_error(exc: Exception) -> None:
    if isinstance(exc, rbac_service.RbacPermissionError):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    if isinstance(exc, rbac_service.RbacValidationError):
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc
    if isinstance(
        exc, (AdminNotFoundError, rbac_service.RbacNotFoundError)
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Not found"
        ) from exc
    if isinstance(
        exc, (AdminStateError, rbac_service.RbacStateError)
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    raise exc


@router.get("/dashboard", response_model=AdminDashboardResponse)
def dashboard(
    admin: User = Depends(require_permission("dashboard.view")),
    db: Session = Depends(get_db),
):
    return admin_service.dashboard(db, admin)


@router.get("/users", response_model=AdminUserListResponse)
def list_users(
    search: str | None = Query(default=None, max_length=200),
    role: UserRole | None = None,
    is_active: bool | None = None,
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=20, ge=1, le=100),
    _admin: User = Depends(require_permission("users.view")),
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
    _admin: User = Depends(require_permission("users.view")),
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
    ensure_permission(
        db, admin, "users.unlock" if data.is_active else "users.lock"
    )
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
    _admin: User = Depends(require_permission("jobs.view")),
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
    _admin: User = Depends(require_permission("jobs.view")),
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
    ensure_permission(
        db,
        admin,
        "jobs.reopen"
        if data.status == JobStatus.PUBLISHED
        else "jobs.close",
    )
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
    _admin: User = Depends(require_permission("moderation.view")),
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
    _admin: User = Depends(require_permission("moderation.view")),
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
    admin: User = Depends(require_permission("moderation.view_chat")),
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
    _admin: User = Depends(require_permission("audit.view")),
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


# --------------------------------------------------------------------- RBAC

# Listing roles/permissions is also needed while assigning roles or
# creating admins, so any of these permissions suffices to read.
_roles_read = require_any_permission(
    "roles.view",
    "roles.assign",
    "admins.view",
    "admins.create",
    "admins.update_roles",
)


@router.get("/me/permissions", response_model=AdminMePermissionsResponse)
def my_permissions(
    admin: User = Depends(admin_only),
    db: Session = Depends(get_db),
):
    """Own roles/permissions. Any admin may read this, including
    one with no roles yet (the UI shows a no-permission notice)."""
    return rbac_service.me_permissions(db, admin)


@router.get("/permissions", response_model=list[PermissionResponse])
def list_permissions(
    _admin: User = Depends(_roles_read),
    db: Session = Depends(get_db),
):
    return rbac_service.list_permissions(db)


@router.get("/roles", response_model=list[AdminRoleResponse])
def list_roles(
    _admin: User = Depends(_roles_read),
    db: Session = Depends(get_db),
):
    return rbac_service.list_roles(db)


@router.post(
    "/roles",
    response_model=AdminRoleResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_role(
    data: AdminRoleCreate,
    admin: User = Depends(require_permission("roles.create")),
    db: Session = Depends(get_db),
):
    try:
        return rbac_service.create_role(
            db,
            admin,
            slug=data.slug,
            name=data.name,
            description=data.description,
            permission_codes=data.permission_codes,
        )
    except Exception as exc:
        _raise_for_error(exc)


@router.get("/roles/{role_id}", response_model=AdminRoleResponse)
def read_role(
    role_id: int,
    _admin: User = Depends(_roles_read),
    db: Session = Depends(get_db),
):
    try:
        return rbac_service.get_role(db, role_id)
    except Exception as exc:
        _raise_for_error(exc)


@router.patch("/roles/{role_id}", response_model=AdminRoleResponse)
def update_role(
    role_id: int,
    data: AdminRoleUpdate,
    admin: User = Depends(require_permission("roles.update")),
    db: Session = Depends(get_db),
):
    try:
        return rbac_service.update_role(
            db,
            admin,
            role_id,
            name=data.name,
            slug=data.slug,
            description=data.description,
            permission_codes=data.permission_codes,
        )
    except Exception as exc:
        _raise_for_error(exc)


@router.delete(
    "/roles/{role_id}", status_code=status.HTTP_204_NO_CONTENT
)
def delete_role(
    role_id: int,
    admin: User = Depends(require_permission("roles.delete")),
    db: Session = Depends(get_db),
):
    try:
        rbac_service.delete_role(db, admin, role_id)
    except Exception as exc:
        _raise_for_error(exc)


@router.get("/admins", response_model=list[AdminAccountResponse])
def list_admins(
    _admin: User = Depends(require_permission("admins.view")),
    db: Session = Depends(get_db),
):
    return rbac_service.list_admins(db)


@router.post(
    "/admins",
    response_model=AdminAccountResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_admin(
    data: AdminAccountCreate,
    admin: User = Depends(require_permission("admins.create")),
    db: Session = Depends(get_db),
):
    if data.role_ids and not admin.is_super_admin:
        # Assigning initial roles additionally needs assign rights.
        effective = rbac_service.effective_permissions(db, admin)
        if not ({"roles.assign", "admins.update_roles"} & effective):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "Missing required permission: roles.assign "
                    "or admins.update_roles"
                ),
            )
    try:
        return rbac_service.create_admin(
            db,
            admin,
            email=data.email,
            full_name=data.full_name,
            password=data.password,
            role_ids=data.role_ids,
        )
    except Exception as exc:
        _raise_for_error(exc)


@router.put(
    "/admins/{user_id}/roles", response_model=AdminAccountResponse
)
def set_admin_roles(
    user_id: int,
    data: AdminRolesUpdate,
    admin: User = Depends(
        require_any_permission("admins.update_roles", "roles.assign")
    ),
    db: Session = Depends(get_db),
):
    try:
        return rbac_service.set_admin_roles(
            db, admin, user_id, data.role_ids
        )
    except Exception as exc:
        _raise_for_error(exc)


@router.post(
    "/admins/{user_id}/transfer-super-admin",
    response_model=AdminAccountResponse,
)
def transfer_super_admin(
    user_id: int,
    admin: User = Depends(admin_only),
    db: Session = Depends(get_db),
):
    """Only the current super admin may hand over the bypass flag;
    the service enforces it and keeps exactly one super admin."""
    try:
        return rbac_service.transfer_super_admin(db, admin, user_id)
    except Exception as exc:
        _raise_for_error(exc)


# ------------------------------------------------------------------ billing
# Mock-provider billing oversight. billing.view reads, billing.manage
# adjusts/refunds, plans.manage edits plan pricing/quota. The super
# admin bypasses all three. Every mutation writes an audit row and
# wallet corrections are new ledger entries, never edits.

from sqlalchemy import func as _func, or_ as _or, select as _select

from app.models.billing import (
    PaymentOrder as _PaymentOrder,
    PremiumPlan as _PremiumPlan,
    Subscription as _Subscription,
    Wallet as _Wallet,
    WalletTransaction as _WalletTransaction,
)
from app.schemas.billing import (
    AdminBillingSummary,
    AdminOrderListResponse,
    AdminOrderResponse,
    AdminPlanUpdate,
    AdminSubscriptionListResponse,
    AdminSubscriptionResponse,
    AdminTransactionListResponse,
    AdminTransactionResponse,
    AdminWalletAdjustRequest,
    AdminWalletListResponse,
    AdminWalletResponse,
    PremiumPlanResponse,
    WalletTransactionResponse,
)
from app.services import billing_service


def _raise_billing(exc: Exception):
    if isinstance(exc, billing_service.BillingError):
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": str(exc), **exc.extra},
        ) from exc
    raise exc


def _admin_order(order, email):
    data = AdminOrderResponse.model_validate(order)
    data.user_email = email or ""
    return data


def _admin_subscription(sub, email):
    base = billing_service.subscription_response(sub)
    return AdminSubscriptionResponse(**base.model_dump(), user_email=email or "")


@router.get("/billing/summary", response_model=AdminBillingSummary)
def billing_summary(
    _admin: User = Depends(require_permission("billing.view")),
    db: Session = Depends(get_db),
):
    return billing_service.admin_summary(db)


@router.get("/billing/orders", response_model=AdminOrderListResponse)
def billing_orders(
    search: str | None = Query(default=None, max_length=200),
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=20, ge=1, le=100),
    _admin: User = Depends(require_permission("billing.view")),
    db: Session = Depends(get_db),
):
    query = _select(_PaymentOrder, User.email).join(
        User, User.id == _PaymentOrder.user_id
    )
    if status_filter:
        query = query.where(_PaymentOrder.status == status_filter)
    if search:
        pattern = f"%{search.strip()}%"
        query = query.where(
            _or(User.email.ilike(pattern), _PaymentOrder.provider_ref.ilike(pattern))
        )
    total = db.scalar(_select(_func.count()).select_from(query.subquery())) or 0
    rows = db.execute(
        query.order_by(_PaymentOrder.created_at.desc(), _PaymentOrder.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return AdminOrderListResponse(
        items=[_admin_order(order, email) for order, email in rows],
        total=total, page=page, page_size=page_size,
    )


@router.get("/billing/subscriptions", response_model=AdminSubscriptionListResponse)
def billing_subscriptions(
    search: str | None = Query(default=None, max_length=200),
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=20, ge=1, le=100),
    _admin: User = Depends(require_permission("billing.view")),
    db: Session = Depends(get_db),
):
    from sqlalchemy.orm import joinedload

    query = (
        _select(_Subscription, User.email)
        .join(User, User.id == _Subscription.user_id)
        .options(joinedload(_Subscription.plan))
    )
    if status_filter:
        query = query.where(_Subscription.status == status_filter)
    if search:
        query = query.where(User.email.ilike(f"%{search.strip()}%"))
    total = db.scalar(_select(_func.count()).select_from(query.subquery())) or 0
    rows = db.execute(
        query.order_by(_Subscription.created_at.desc(), _Subscription.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).unique().all()
    return AdminSubscriptionListResponse(
        items=[_admin_subscription(sub, email) for sub, email in rows],
        total=total, page=page, page_size=page_size,
    )


@router.get("/billing/wallets", response_model=AdminWalletListResponse)
def billing_wallets(
    search: str | None = Query(default=None, max_length=200),
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=20, ge=1, le=100),
    _admin: User = Depends(require_permission("billing.view")),
    db: Session = Depends(get_db),
):
    query = _select(_Wallet, User.email, User.role).join(
        User, User.id == _Wallet.user_id
    )
    if search:
        query = query.where(User.email.ilike(f"%{search.strip()}%"))
    total = db.scalar(_select(_func.count()).select_from(query.subquery())) or 0
    rows = db.execute(
        query.order_by(_Wallet.balance_vnd.desc(), _Wallet.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items = []
    for wallet, email, role in rows:
        data = AdminWalletResponse.model_validate(wallet)
        data.user_email = email or ""
        data.user_role = role.value if role else ""
        items.append(data)
    return AdminWalletListResponse(
        items=items, total=total, page=page, page_size=page_size
    )


@router.get("/billing/transactions", response_model=AdminTransactionListResponse)
def billing_transactions(
    search: str | None = Query(default=None, max_length=200),
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=20, ge=1, le=100),
    _admin: User = Depends(require_permission("billing.view")),
    db: Session = Depends(get_db),
):
    query = _select(_WalletTransaction, User.email).join(
        User, User.id == _WalletTransaction.user_id
    )
    if search:
        query = query.where(User.email.ilike(f"%{search.strip()}%"))
    total = db.scalar(_select(_func.count()).select_from(query.subquery())) or 0
    rows = db.execute(
        query.order_by(_WalletTransaction.created_at.desc(), _WalletTransaction.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items = []
    for tx, email in rows:
        data = AdminTransactionResponse.model_validate(tx)
        data.user_email = email or ""
        items.append(data)
    return AdminTransactionListResponse(
        items=items, total=total, page=page, page_size=page_size
    )


@router.post("/billing/wallets/adjust", response_model=WalletTransactionResponse)
def billing_adjust_wallet(
    data: AdminWalletAdjustRequest,
    admin: User = Depends(require_permission("billing.manage")),
    db: Session = Depends(get_db),
):
    try:
        return billing_service.admin_adjust_wallet(
            db, admin, data.user_id, data.amount_vnd, data.reason
        )
    except Exception as exc:
        _raise_billing(exc)


@router.post(
    "/billing/subscriptions/{subscription_id}/cancel",
    response_model=AdminSubscriptionResponse,
)
def billing_cancel_subscription(
    subscription_id: int,
    refund: bool = Query(default=False),
    admin: User = Depends(require_permission("billing.manage")),
    db: Session = Depends(get_db),
):
    try:
        sub = billing_service.admin_cancel_subscription(
            db, admin, subscription_id, refund
        )
    except Exception as exc:
        _raise_billing(exc)
    owner = db.get(User, sub.user_id)
    return _admin_subscription(sub, owner.email if owner else "")


@router.get("/billing/plans", response_model=list[PremiumPlanResponse])
def billing_plans(
    _admin: User = Depends(require_permission("billing.view")),
    db: Session = Depends(get_db),
):
    billing_service.ensure_plans(db)
    plans = db.scalars(
        _select(_PremiumPlan).order_by(_PremiumPlan.audience, _PremiumPlan.sort_order)
    )
    return [billing_service.plan_response(p) for p in plans]


@router.patch("/billing/plans/{plan_id}", response_model=PremiumPlanResponse)
def billing_update_plan(
    plan_id: int,
    data: AdminPlanUpdate,
    admin: User = Depends(require_permission("plans.manage")),
    db: Session = Depends(get_db),
):
    try:
        plan = billing_service.admin_update_plan(
            db, admin, plan_id, data.model_dump(exclude_unset=True)
        )
    except Exception as exc:
        _raise_billing(exc)
    return billing_service.plan_response(plan)
