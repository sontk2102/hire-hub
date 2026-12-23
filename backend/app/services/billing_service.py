"""Wallet + Premium entitlements.

Payment provider contract: creating an order only records intent.
Money moves exactly once when the order transitions pending -> paid
(mock checkout confirm, or a signed provider webhook). The wallet
credit and its ledger row share an idempotency key derived from the
order id, and the order transition itself is a conditional UPDATE,
so duplicate callbacks/confirms cannot double-credit.

Purchases debit the wallet with a conditional UPDATE
(balance >= amount) so concurrent purchases cannot double-spend.
"""

import json
import math
import secrets
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.models.audit import AdminAuditLog
from app.models.billing import (
    JobBoost,
    PaymentOrder,
    PremiumPlan,
    SavedSearch,
    Subscription,
    Wallet,
    WalletTransaction,
)
from app.models.job import Job, JobStatus
from app.models.profile import Company
from app.models.user import User, UserRole, utcnow
from app.schemas.billing import (
    AdminBillingSummary,
    PremiumMeResponse,
    PremiumPlanResponse,
    SavedSearchResponse,
    SubscriptionResponse,
)

FREE_COMPANY_JOB_QUOTA = 5
BOOST_DAYS = 7

PLAN_CATALOG = [
    {
        "slug": "candidate-premium",
        "name": "Candidate Premium",
        "audience": "candidate",
        "price_vnd": 99_000,
        "duration_days": 30,
        "job_quota": None,
        "featured_credits": 0,
        "tier": 1,
        "sort_order": 1,
        "features": [
            "Tìm kiếm nâng cao: khoảng lương, ngày đăng, công ty, nhiều kỹ năng",
            "Điểm phù hợp (match score) theo kỹ năng hồ sơ",
            "Lưu bộ lọc tìm kiếm và nhận thông báo job mới khớp",
            "Gợi ý job phù hợp với hồ sơ",
            "Huy hiệu Premium trên hồ sơ ứng tuyển",
        ],
    },
    {
        "slug": "company-growth",
        "name": "Company Growth",
        "audience": "company",
        "price_vnd": 299_000,
        "duration_days": 30,
        "job_quota": 20,
        "featured_credits": 3,
        "tier": 1,
        "sort_order": 1,
        "features": [
            "Đăng tối đa 20 tin đang hiển thị cùng lúc (Free: 5)",
            "3 lượt ghim tin Nổi bật trong 7 ngày",
            "Huy hiệu Premium cho công ty",
        ],
    },
    {
        "slug": "company-pro",
        "name": "Company Pro",
        "audience": "company",
        "price_vnd": 799_000,
        "duration_days": 30,
        "job_quota": 50,
        "featured_credits": 15,
        "tier": 2,
        "sort_order": 2,
        "features": [
            "Đăng tối đa 50 tin đang hiển thị cùng lúc",
            "15 lượt ghim tin Nổi bật trong 7 ngày",
            "Ưu tiên hiển thị tin Nổi bật đầu danh sách",
        ],
    },
]


class BillingError(Exception):
    status_code = 400
    code = "billing_error"

    def __init__(self, message: str, **extra):
        super().__init__(message)
        self.extra = extra


class NotFoundError(BillingError):
    status_code = 404
    code = "not_found"


class InsufficientBalanceError(BillingError):
    status_code = 402
    code = "insufficient_balance"


class PremiumRequiredError(BillingError):
    status_code = 402
    code = "premium_required"


class QuotaExceededError(BillingError):
    status_code = 402
    code = "quota_exceeded"


class BillingStateError(BillingError):
    status_code = 409
    code = "billing_state_conflict"


class BillingValidationError(BillingError):
    status_code = 422
    code = "billing_validation"


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def ensure_plans(db: Session, *, commit: bool = True) -> None:
    """Idempotent plan catalog. Existing plans keep operator edits
    (price/quota); only missing plans are created."""
    try:
        for spec in PLAN_CATALOG:
            plan = db.scalar(
                select(PremiumPlan).where(PremiumPlan.slug == spec["slug"])
            )
            if plan is None:
                db.add(
                    PremiumPlan(
                        slug=spec["slug"],
                        name=spec["name"],
                        audience=spec["audience"],
                        price_vnd=spec["price_vnd"],
                        duration_days=spec["duration_days"],
                        job_quota=spec["job_quota"],
                        featured_credits=spec["featured_credits"],
                        tier=spec["tier"],
                        features_json=list(spec["features"]),
                        sort_order=spec["sort_order"],
                        is_active=True,
                    )
                )
        db.flush()
        if commit:
            db.commit()
    except IntegrityError:
        db.rollback()


def plan_response(plan: PremiumPlan) -> PremiumPlanResponse:
    return PremiumPlanResponse(
        id=plan.id,
        slug=plan.slug,
        name=plan.name,
        audience=plan.audience,
        price_vnd=plan.price_vnd,
        duration_days=plan.duration_days,
        job_quota=plan.job_quota,
        featured_credits=plan.featured_credits,
        tier=plan.tier,
        features=list(plan.features_json or []),
        is_active=plan.is_active,
    )


def list_plans(db: Session, audience: str | None = None) -> list[PremiumPlan]:
    ensure_plans(db)
    query = select(PremiumPlan).where(PremiumPlan.is_active.is_(True))
    if audience:
        query = query.where(PremiumPlan.audience == audience)
    return list(db.scalars(query.order_by(PremiumPlan.audience, PremiumPlan.sort_order)))


def get_or_create_wallet(db: Session, user: User, *, commit: bool = True) -> Wallet:
    wallet = db.scalar(select(Wallet).where(Wallet.user_id == user.id))
    if wallet is not None:
        return wallet
    wallet = Wallet(user_id=user.id, balance_vnd=0)
    db.add(wallet)
    try:
        if commit:
            db.commit()
            db.refresh(wallet)
        else:
            db.flush()
    except IntegrityError:
        db.rollback()
        wallet = db.scalar(select(Wallet).where(Wallet.user_id == user.id))
        if wallet is None:  # pragma: no cover
            raise
    return wallet


def _apply_wallet_change(
    db: Session,
    user: User,
    *,
    amount_vnd: int,
    type: str,
    description: str,
    idempotency_key: str,
    reference_type: str | None = None,
    reference_id: int | None = None,
    metadata: dict | None = None,
) -> WalletTransaction:
    """Conditional balance update + ledger row in the caller's
    transaction. Raises InsufficientBalanceError without writing."""
    existing = db.scalar(
        select(WalletTransaction).where(
            WalletTransaction.idempotency_key == idempotency_key
        )
    )
    if existing is not None:
        return existing
    wallet = get_or_create_wallet(db, user, commit=False)
    result = db.execute(
        update(Wallet)
        .where(
            Wallet.id == wallet.id,
            Wallet.balance_vnd + amount_vnd >= 0,
        )
        .values(
            balance_vnd=Wallet.balance_vnd + amount_vnd,
            updated_at=utcnow(),
        )
        .returning(Wallet.balance_vnd),
        execution_options={"synchronize_session": False},
    )
    new_balance = result.scalar_one_or_none()
    if new_balance is None:
        db.rollback()
        raise InsufficientBalanceError(
            "Số dư ví không đủ, vui lòng nạp thêm tiền",
            balance_vnd=wallet.balance_vnd,
            required_vnd=abs(amount_vnd),
        )
    tx = WalletTransaction(
        wallet_id=wallet.id,
        user_id=user.id,
        type=type,
        amount_vnd=amount_vnd,
        balance_after=new_balance,
        reference_type=reference_type,
        reference_id=reference_id,
        description=description,
        idempotency_key=idempotency_key,
        metadata_json=metadata or {},
    )
    db.add(tx)
    db.flush()
    return tx


# ------------------------------------------------------------------ topup


def create_topup_order(
    db: Session, user: User, amount_vnd: int, idempotency_key: str | None
) -> PaymentOrder:
    if user.role == UserRole.ADMIN:
        raise BillingValidationError("Tài khoản admin không nạp ví Premium")
    key = (idempotency_key or "").strip() or f"topup:{user.id}:{secrets.token_hex(16)}"
    existing = db.scalar(
        select(PaymentOrder).where(PaymentOrder.idempotency_key == key)
    )
    if existing is not None:
        if existing.user_id != user.id or existing.amount_vnd != amount_vnd:
            raise BillingStateError("Idempotency key đã dùng cho đơn khác")
        return existing
    order = PaymentOrder(
        user_id=user.id,
        purpose="topup",
        amount_vnd=amount_vnd,
        provider=settings.payment_provider or "mock",
        status="pending",
        provider_ref=f"{settings.payment_provider or 'mock'}_{secrets.token_hex(16)}",
        idempotency_key=key,
        expires_at=utcnow() + timedelta(minutes=settings.payment_order_ttl_minutes),
    )
    db.add(order)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(PaymentOrder).where(PaymentOrder.idempotency_key == key)
        )
        if existing is None:
            raise
        return existing
    db.refresh(order)
    return order


def _expire_if_needed(db: Session, order: PaymentOrder) -> PaymentOrder:
    if order.status == "pending" and _aware(order.expires_at) <= utcnow():
        db.execute(
            update(PaymentOrder)
            .where(PaymentOrder.id == order.id, PaymentOrder.status == "pending")
            .values(status="expired", updated_at=utcnow()),
            execution_options={"synchronize_session": False},
        )
        db.commit()
        db.refresh(order)
    return order


def get_own_order(db: Session, user: User, order_id: int) -> PaymentOrder:
    order = db.get(PaymentOrder, order_id)
    if order is None or order.user_id != user.id:
        raise NotFoundError("Không tìm thấy đơn nạp tiền")
    return _expire_if_needed(db, order)


def settle_order(db: Session, order: PaymentOrder, outcome: str) -> PaymentOrder:
    """pending -> paid/failed/cancelled exactly once. Amount always
    comes from the stored order, never from the client/callback."""
    order = _expire_if_needed(db, order)
    if order.status == "paid":
        return order  # duplicate callback/confirm: already credited
    if order.status != "pending":
        raise BillingStateError(f"Đơn nạp tiền đang ở trạng thái {order.status}")
    target = {"success": "paid", "failed": "failed", "cancelled": "cancelled"}[outcome]
    values = {"status": target, "updated_at": utcnow()}
    if target == "paid":
        values["paid_at"] = utcnow()
    result = db.execute(
        update(PaymentOrder)
        .where(PaymentOrder.id == order.id, PaymentOrder.status == "pending")
        .values(**values),
        execution_options={"synchronize_session": False},
    )
    if result.rowcount != 1:
        db.rollback()
        db.refresh(order)
        if order.status == "paid":
            return order
        raise BillingStateError(f"Đơn nạp tiền đang ở trạng thái {order.status}")
    if target == "paid":
        owner = db.get(User, order.user_id)
        _apply_wallet_change(
            db,
            owner,
            amount_vnd=order.amount_vnd,
            type="topup",
            description=f"Nạp tiền qua {order.provider} (đơn #{order.id})",
            idempotency_key=f"payment_order:{order.id}:credit",
            reference_type="payment_order",
            reference_id=order.id,
            metadata={"provider": order.provider, "mock": order.provider == "mock"},
        )
    db.commit()
    db.refresh(order)
    return order


def list_orders(db: Session, user: User, page: int, page_size: int):
    base = select(PaymentOrder).where(PaymentOrder.user_id == user.id)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    items = list(
        db.scalars(
            base.order_by(PaymentOrder.created_at.desc(), PaymentOrder.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    for order in items:
        _expire_if_needed(db, order)
    return items, total


def list_transactions(db: Session, user: User, page: int, page_size: int):
    base = select(WalletTransaction).where(WalletTransaction.user_id == user.id)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    items = list(
        db.scalars(
            base.order_by(
                WalletTransaction.created_at.desc(), WalletTransaction.id.desc()
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return items, total


# ------------------------------------------------------------- subscription


def current_subscription(db: Session, user_id: int) -> Subscription | None:
    now = utcnow()
    sub = db.scalar(
        select(Subscription)
        .options(joinedload(Subscription.plan))
        .where(
            Subscription.user_id == user_id,
            Subscription.status == "active",
            Subscription.ends_at > now,
        )
        .order_by(Subscription.ends_at.desc(), Subscription.id.desc())
        .limit(1)
    )
    return sub


def is_premium(db: Session, user: User | None) -> bool:
    if user is None or user.role == UserRole.ADMIN:
        return False
    return current_subscription(db, user.id) is not None


def company_quota(db: Session, user: User) -> tuple[int, int, Subscription | None]:
    """(used, limit, subscription). Used = published jobs whose
    deadline has not passed; drafts/closed/expired do not count."""
    company = db.scalar(select(Company).where(Company.owner_id == user.id))
    used = 0
    if company is not None:
        used = (
            db.scalar(
                select(func.count(Job.id)).where(
                    Job.company_id == company.id,
                    Job.status == JobStatus.PUBLISHED,
                    (Job.application_deadline.is_(None))
                    | (Job.application_deadline >= date.today()),
                )
            )
            or 0
        )
    sub = current_subscription(db, user.id)
    limit = FREE_COMPANY_JOB_QUOTA
    if sub is not None and sub.plan.job_quota:
        limit = sub.plan.job_quota
    return used, limit, sub


def ensure_company_can_publish(db: Session, user: User, *, excluding_job_id: int | None = None) -> None:
    used, limit, sub = company_quota(db, user)
    if excluding_job_id is not None:
        job = db.get(Job, excluding_job_id)
        if (
            job is not None
            and job.status == JobStatus.PUBLISHED
            and (job.application_deadline is None or job.application_deadline >= date.today())
        ):
            used = max(0, used - 1)
    if used >= limit:
        raise QuotaExceededError(
            "Đã đạt giới hạn số tin đang đăng của gói hiện tại. "
            "Nâng cấp Premium để đăng thêm tin.",
            used=used,
            limit=limit,
            plan_slug=sub.plan.slug if sub else "free",
            upgrade_url="/premium",
        )


def subscription_response(sub: Subscription) -> SubscriptionResponse:
    return SubscriptionResponse(
        id=sub.id,
        user_id=sub.user_id,
        plan=plan_response(sub.plan),
        status=sub.status,
        starts_at=sub.starts_at,
        ends_at=sub.ends_at,
        auto_renew=sub.auto_renew,
        price_paid_vnd=sub.price_paid_vnd,
        featured_credits_remaining=sub.featured_credits_remaining,
        cancelled_at=sub.cancelled_at,
        created_at=sub.created_at,
    )


def premium_me(db: Session, user: User) -> PremiumMeResponse:
    ensure_plans(db)
    wallet = get_or_create_wallet(db, user)
    sub = current_subscription(db, user.id) if user.role != UserRole.ADMIN else None
    used = limit = None
    if user.role == UserRole.COMPANY:
        used, limit, sub = company_quota(db, user)
    return PremiumMeResponse(
        role=user.role.value,
        is_premium=sub is not None,
        plan_slug=sub.plan.slug if sub else None,
        plan_name=sub.plan.name if sub else None,
        expires_at=sub.ends_at if sub else None,
        auto_renew=sub.auto_renew if sub else False,
        wallet_balance_vnd=wallet.balance_vnd,
        job_quota_used=used,
        job_quota_limit=limit,
        featured_credits_remaining=sub.featured_credits_remaining if sub else 0,
        subscription=subscription_response(sub) if sub else None,
    )


def purchase_plan(
    db: Session,
    user: User,
    plan_slug: str,
    idempotency_key: str | None,
    auto_renew: bool = False,
) -> Subscription:
    ensure_plans(db)
    if user.role == UserRole.ADMIN:
        raise BillingValidationError("Tài khoản admin không mua gói Premium")
    key = (idempotency_key or "").strip() or f"purchase:{user.id}:{secrets.token_hex(16)}"
    existing = db.scalar(
        select(Subscription)
        .options(joinedload(Subscription.plan))
        .where(Subscription.idempotency_key == key)
    )
    if existing is not None:
        if existing.user_id != user.id:
            raise BillingStateError("Idempotency key đã dùng cho giao dịch khác")
        return existing
    plan = db.scalar(
        select(PremiumPlan).where(
            PremiumPlan.slug == plan_slug, PremiumPlan.is_active.is_(True)
        )
    )
    if plan is None:
        raise NotFoundError("Không tìm thấy gói Premium")
    if plan.audience != user.role.value:
        raise BillingValidationError(
            "Gói này không dành cho loại tài khoản của bạn"
        )

    now = utcnow()
    current = current_subscription(db, user.id)
    charge = plan.price_vnd
    description = f"Mua gói {plan.name} ({plan.duration_days} ngày)"

    if current is not None and current.plan_id == plan.id:
        # Renewal stacks on the remaining time; a fresh history row
        # records the purchase and carries the extended expiry.
        starts_at = now
        ends_at = _aware(current.ends_at) + timedelta(days=plan.duration_days)
        credits = current.featured_credits_remaining + plan.featured_credits
        description = f"Gia hạn gói {plan.name} ({plan.duration_days} ngày)"
    elif current is not None and plan.tier > current.plan.tier:
        # Upgrade: prorated difference for the remaining period,
        # expiry unchanged so no paid days are lost.
        remaining = max(0.0, (_aware(current.ends_at) - now).total_seconds())
        ratio = remaining / (plan.duration_days * 86400)
        charge = int(math.ceil((plan.price_vnd - current.plan.price_vnd) * ratio / 1000) * 1000)
        charge = max(0, min(charge, plan.price_vnd - current.plan.price_vnd))
        starts_at = now
        ends_at = _aware(current.ends_at)
        credits = current.featured_credits_remaining + max(
            0, plan.featured_credits - current.plan.featured_credits
        )
        description = f"Nâng cấp lên gói {plan.name} (tính chênh lệch theo thời gian còn lại)"
    elif current is not None:
        raise BillingStateError(
            "Bạn đang có gói cao hơn còn hiệu lực; hãy chờ gói hết hạn "
            "trước khi mua gói thấp hơn"
        )
    else:
        starts_at = now
        ends_at = now + timedelta(days=plan.duration_days)
        credits = plan.featured_credits

    if charge > 0:
        _apply_wallet_change(
            db,
            user,
            amount_vnd=-charge,
            type="purchase",
            description=description,
            idempotency_key=f"subscription_purchase:{key}",
            reference_type="premium_plan",
            reference_id=plan.id,
            metadata={"plan_slug": plan.slug},
        )
    if current is not None:
        # Supersede the previous row so only the newest subscription
        # carries entitlement/credits.
        current.status = "cancelled"
        current.cancelled_at = now
        current.auto_renew = False
    sub = Subscription(
        user_id=user.id,
        plan_id=plan.id,
        status="active",
        starts_at=starts_at,
        ends_at=ends_at,
        auto_renew=auto_renew,
        price_paid_vnd=charge,
        featured_credits_remaining=credits,
        idempotency_key=key,
    )
    db.add(sub)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(Subscription)
            .options(joinedload(Subscription.plan))
            .where(Subscription.idempotency_key == key)
        )
        if existing is not None and existing.user_id == user.id:
            return existing
        raise
    db.refresh(sub)
    return db.scalar(
        select(Subscription)
        .options(joinedload(Subscription.plan))
        .where(Subscription.id == sub.id)
    )


def cancel_auto_renew(db: Session, user: User) -> Subscription:
    sub = current_subscription(db, user.id)
    if sub is None:
        raise NotFoundError("Bạn chưa có gói Premium đang hiệu lực")
    sub.auto_renew = False
    db.commit()
    db.refresh(sub)
    return sub


def list_subscriptions(db: Session, user: User, page: int, page_size: int):
    base = (
        select(Subscription)
        .options(joinedload(Subscription.plan))
        .where(Subscription.user_id == user.id)
    )
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    items = list(
        db.scalars(
            base.order_by(Subscription.created_at.desc(), Subscription.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).unique()
    )
    return items, total


# ------------------------------------------------------------------- boost


def active_boost(db: Session, job_id: int) -> JobBoost | None:
    return db.scalar(
        select(JobBoost)
        .where(JobBoost.job_id == job_id, JobBoost.ends_at > utcnow())
        .order_by(JobBoost.ends_at.desc())
        .limit(1)
    )


def boost_job(db: Session, user: User, job: Job) -> JobBoost:
    sub = current_subscription(db, user.id)
    if sub is None:
        raise PremiumRequiredError(
            "Tính năng ghim tin Nổi bật dành cho Company Premium",
            upgrade_url="/premium",
        )
    if job.status != JobStatus.PUBLISHED:
        raise BillingStateError("Chỉ ghim được tin đang đăng (published)")
    if active_boost(db, job.id) is not None:
        raise BillingStateError("Tin này đang được ghim Nổi bật rồi")
    result = db.execute(
        update(Subscription)
        .where(
            Subscription.id == sub.id,
            Subscription.status == "active",
            Subscription.ends_at > utcnow(),
            Subscription.featured_credits_remaining > 0,
        )
        .values(
            featured_credits_remaining=Subscription.featured_credits_remaining - 1,
            updated_at=utcnow(),
        ),
        execution_options={"synchronize_session": False},
    )
    if result.rowcount != 1:
        db.rollback()
        raise BillingStateError(
            "Bạn đã hết lượt ghim tin của gói hiện tại",
            featured_credits_remaining=0,
            upgrade_url="/premium",
        )
    boost = JobBoost(
        job_id=job.id,
        user_id=user.id,
        subscription_id=sub.id,
        starts_at=utcnow(),
        ends_at=utcnow() + timedelta(days=BOOST_DAYS),
    )
    db.add(boost)
    db.commit()
    db.refresh(boost)
    return boost


# ------------------------------------------------------------ saved search

_ALLOWED_FILTER_KEYS = {
    "search", "location", "job_type", "experience_level", "skill",
    "skills", "skill_match", "salary_min", "salary_max",
    "posted_within", "company", "company_id", "sort",
}


def sanitize_filters(filters: dict | None) -> dict:
    clean = {}
    for key, value in (filters or {}).items():
        if key not in _ALLOWED_FILTER_KEYS or value in (None, "", []):
            continue
        if key == "skills" and isinstance(value, list):
            value = [str(v)[:100] for v in value[:20] if str(v).strip()]
            if not value:
                continue
        elif isinstance(value, str):
            value = value[:255]
        elif not isinstance(value, (int, float, bool)):
            continue
        clean[key] = value
    return clean


def saved_search_response(item: SavedSearch) -> SavedSearchResponse:
    return SavedSearchResponse(
        id=item.id,
        user_id=item.user_id,
        name=item.name,
        filters=dict(item.filters_json or {}),
        alert_enabled=item.alert_enabled,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def require_candidate_premium(db: Session, user: User) -> Subscription:
    if user.role != UserRole.CANDIDATE:
        raise BillingValidationError("Tính năng này dành cho candidate")
    sub = current_subscription(db, user.id)
    if sub is None:
        raise PremiumRequiredError(
            "Tính năng này dành cho Candidate Premium",
            upgrade_url="/premium",
        )
    return sub


# ------------------------------------------------------------------- admin


def _audit(db, actor, action, target_type, target_id, details=None):
    db.add(
        AdminAuditLog(
            admin_id=actor.id,
            admin_email=actor.email,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=json.dumps(details) if details else None,
        )
    )


def admin_summary(db: Session) -> AdminBillingSummary:
    ensure_plans(db)
    revenue = (
        db.scalar(
            select(func.coalesce(func.sum(PaymentOrder.amount_vnd), 0)).where(
                PaymentOrder.status == "paid"
            )
        )
        or 0
    )
    return AdminBillingSummary(
        mock_revenue_vnd=int(revenue),
        paid_orders=db.scalar(
            select(func.count(PaymentOrder.id)).where(PaymentOrder.status == "paid")
        ) or 0,
        pending_orders=db.scalar(
            select(func.count(PaymentOrder.id)).where(PaymentOrder.status == "pending")
        ) or 0,
        active_subscriptions=db.scalar(
            select(func.count(Subscription.id)).where(
                Subscription.status == "active", Subscription.ends_at > utcnow()
            )
        ) or 0,
        total_wallet_balance_vnd=int(
            db.scalar(select(func.coalesce(func.sum(Wallet.balance_vnd), 0))) or 0
        ),
        provider=settings.payment_provider or "mock",
        is_mock=(settings.payment_provider or "mock") == "mock",
    )


def admin_adjust_wallet(db: Session, actor: User, user_id: int, amount_vnd: int, reason: str):
    target = db.get(User, user_id)
    if target is None:
        raise NotFoundError("Không tìm thấy người dùng")
    tx = _apply_wallet_change(
        db,
        target,
        amount_vnd=amount_vnd,
        type="adjustment",
        description=f"Điều chỉnh ví bởi admin: {reason}",
        idempotency_key=f"admin_adjustment:{actor.id}:{secrets.token_hex(12)}",
        reference_type="admin_adjustment",
        metadata={"reason": reason, "actor_id": actor.id},
    )
    _audit(
        db, actor, "billing.wallet_adjust", "user", target.id,
        {"amount_vnd": amount_vnd, "reason": reason, "balance_after": tx.balance_after},
    )
    db.commit()
    db.refresh(tx)
    return tx


def admin_cancel_subscription(db: Session, actor: User, subscription_id: int, refund: bool):
    sub = db.scalar(
        select(Subscription)
        .options(joinedload(Subscription.plan))
        .where(Subscription.id == subscription_id)
    )
    if sub is None:
        raise NotFoundError("Không tìm thấy subscription")
    if sub.status != "active":
        raise BillingStateError("Subscription không còn hiệu lực")
    refunded = 0
    if refund and sub.price_paid_vnd > 0:
        owner = db.get(User, sub.user_id)
        _apply_wallet_change(
            db,
            owner,
            amount_vnd=sub.price_paid_vnd,
            type="refund",
            description=f"Hoàn tiền gói {sub.plan.name} (subscription #{sub.id})",
            idempotency_key=f"subscription_refund:{sub.id}",
            reference_type="subscription",
            reference_id=sub.id,
        )
        refunded = sub.price_paid_vnd
    sub.status = "cancelled"
    sub.cancelled_at = utcnow()
    sub.ends_at = utcnow()
    sub.auto_renew = False
    _audit(
        db, actor,
        "billing.subscription_refund" if refund else "billing.subscription_cancel",
        "subscription", sub.id,
        {"user_id": sub.user_id, "plan_slug": sub.plan.slug, "refunded_vnd": refunded},
    )
    db.commit()
    db.refresh(sub)
    return sub


def admin_update_plan(db: Session, actor: User, plan_id: int, changes: dict):
    ensure_plans(db)
    plan = db.get(PremiumPlan, plan_id)
    if plan is None:
        raise NotFoundError("Không tìm thấy gói Premium")
    applied = {}
    for field, value in changes.items():
        if value is not None:
            setattr(plan, field, value)
            applied[field] = value
    _audit(db, actor, "billing.plan_update", "premium_plan", plan.id, applied)
    db.commit()
    db.refresh(plan)
    return plan
