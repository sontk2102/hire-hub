"""Wallet / Premium API. Checkout is a mock provider: no real
money moves and no card data is ever accepted or stored."""

import hashlib
import hmac
import json

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_role
from app.core.config import settings
from app.db.session import get_db
from app.models.billing import PaymentOrder, SavedSearch
from app.models.user import User, UserRole
from app.schemas.billing import (
    MockConfirmRequest,
    OrderListResponse,
    PaymentOrderResponse,
    PremiumMeResponse,
    PremiumPlanResponse,
    PurchaseRequest,
    SavedSearchCreate,
    SavedSearchResponse,
    SavedSearchUpdate,
    SubscriptionListResponse,
    SubscriptionResponse,
    TopupCreate,
    TransactionListResponse,
    WalletResponse,
)
from app.services import billing_service
from app.services.billing_service import BillingError

router = APIRouter(tags=["billing"])
candidate_only = require_role(UserRole.CANDIDATE)


def raise_billing(exc: BillingError):
    detail = {"code": exc.code, "message": str(exc), **exc.extra}
    raise HTTPException(status_code=exc.status_code, detail=detail) from exc


@router.get("/premium/plans", response_model=list[PremiumPlanResponse])
def list_plans(
    audience: str | None = Query(default=None, pattern="^(candidate|company)$"),
    db: Session = Depends(get_db),
):
    return [billing_service.plan_response(p) for p in billing_service.list_plans(db, audience)]


@router.get("/premium/me", response_model=PremiumMeResponse)
def premium_me(
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    return billing_service.premium_me(db, current_user)


@router.get("/wallet", response_model=WalletResponse)
def read_wallet(
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    return billing_service.get_or_create_wallet(db, current_user)


@router.post(
    "/wallet/topup-orders",
    response_model=PaymentOrderResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_topup(
    data: TopupCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return billing_service.create_topup_order(
            db, current_user, data.amount_vnd, data.idempotency_key
        )
    except BillingError as exc:
        raise_billing(exc)


@router.get("/wallet/topup-orders", response_model=OrderListResponse)
def list_topups(
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items, total = billing_service.list_orders(db, current_user, page, page_size)
    return OrderListResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/wallet/topup-orders/{order_id}", response_model=PaymentOrderResponse)
def read_topup(
    order_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return billing_service.get_own_order(db, current_user, order_id)
    except BillingError as exc:
        raise_billing(exc)


@router.post(
    "/wallet/topup-orders/{order_id}/mock-confirm",
    response_model=PaymentOrderResponse,
)
def mock_confirm(
    order_id: int,
    data: MockConfirmRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Demo checkout button. Only available while the configured
    provider is mock; a real provider settles via webhook instead."""
    if (settings.payment_provider or "mock") != "mock":
        raise HTTPException(status_code=404, detail="Not found")
    try:
        order = billing_service.get_own_order(db, current_user, order_id)
        return billing_service.settle_order(db, order, data.outcome)
    except BillingError as exc:
        raise_billing(exc)


@router.post("/payments/webhook")
async def payment_webhook(request: Request, db: Session = Depends(get_db)):
    """Provider callback. Requires PAYMENT_WEBHOOK_SECRET and an
    HMAC-SHA256 hex signature of the raw body in
    X-Payment-Signature. Amount/status are never trusted beyond
    identifying the stored order and its outcome."""
    secret = settings.payment_webhook_secret
    if not secret:
        raise HTTPException(status_code=404, detail="Not found")
    raw = await request.body()
    signature = request.headers.get("x-payment-signature", "")
    expected = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected):
        raise HTTPException(status_code=401, detail="Invalid signature")
    try:
        payload = json.loads(raw or b"{}")
    except json.JSONDecodeError:
        raise HTTPException(status_code=422, detail="Invalid JSON payload")
    provider_ref = str(payload.get("provider_ref") or "")
    outcome = str(payload.get("outcome") or payload.get("status") or "")
    outcome = {"paid": "success", "success": "success", "failed": "failed",
               "cancelled": "cancelled"}.get(outcome)
    if not provider_ref or outcome is None:
        raise HTTPException(status_code=422, detail="provider_ref and outcome are required")
    order = db.scalar(
        select(PaymentOrder).where(PaymentOrder.provider_ref == provider_ref)
    )
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    try:
        settled = billing_service.settle_order(db, order, outcome)
    except BillingError as exc:
        raise_billing(exc)
    return {"order_id": settled.id, "status": settled.status}


@router.get("/wallet/transactions", response_model=TransactionListResponse)
def list_transactions(
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items, total = billing_service.list_transactions(db, current_user, page, page_size)
    return TransactionListResponse(items=items, total=total, page=page, page_size=page_size)


@router.post(
    "/premium/purchase",
    response_model=SubscriptionResponse,
    status_code=status.HTTP_201_CREATED,
)
def purchase(
    data: PurchaseRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        sub = billing_service.purchase_plan(
            db, current_user, data.plan_slug, data.idempotency_key, data.auto_renew
        )
    except BillingError as exc:
        raise_billing(exc)
    return billing_service.subscription_response(sub)


@router.post("/premium/cancel-auto-renew", response_model=SubscriptionResponse)
def cancel_auto_renew(
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    try:
        sub = billing_service.cancel_auto_renew(db, current_user)
    except BillingError as exc:
        raise_billing(exc)
    return billing_service.subscription_response(sub)


@router.get("/premium/subscriptions", response_model=SubscriptionListResponse)
def list_subscriptions(
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items, total = billing_service.list_subscriptions(db, current_user, page, page_size)
    return SubscriptionListResponse(
        items=[billing_service.subscription_response(s) for s in items],
        total=total, page=page, page_size=page_size,
    )


# ------------------------------------------------------------ saved searches


def _own_saved_search(db: Session, user: User, search_id: int) -> SavedSearch:
    item = db.get(SavedSearch, search_id)
    if item is None or item.user_id != user.id:
        raise HTTPException(status_code=404, detail="Saved search not found")
    return item


@router.get("/candidate/saved-searches", response_model=list[SavedSearchResponse])
def list_saved_searches(
    current_user: User = Depends(candidate_only), db: Session = Depends(get_db)
):
    try:
        billing_service.require_candidate_premium(db, current_user)
    except BillingError as exc:
        raise_billing(exc)
    items = db.scalars(
        select(SavedSearch)
        .where(SavedSearch.user_id == current_user.id)
        .order_by(SavedSearch.created_at.desc(), SavedSearch.id.desc())
    )
    return [billing_service.saved_search_response(i) for i in items]


@router.post(
    "/candidate/saved-searches",
    response_model=SavedSearchResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_saved_search(
    data: SavedSearchCreate,
    current_user: User = Depends(candidate_only),
    db: Session = Depends(get_db),
):
    try:
        billing_service.require_candidate_premium(db, current_user)
    except BillingError as exc:
        raise_billing(exc)
    item = SavedSearch(
        user_id=current_user.id,
        name=data.name,
        filters_json=billing_service.sanitize_filters(data.filters),
        alert_enabled=data.alert_enabled,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return billing_service.saved_search_response(item)


@router.patch("/candidate/saved-searches/{search_id}", response_model=SavedSearchResponse)
def update_saved_search(
    search_id: int,
    data: SavedSearchUpdate,
    current_user: User = Depends(candidate_only),
    db: Session = Depends(get_db),
):
    try:
        billing_service.require_candidate_premium(db, current_user)
    except BillingError as exc:
        raise_billing(exc)
    item = _own_saved_search(db, current_user, search_id)
    changes = data.model_dump(exclude_unset=True)
    if "name" in changes and changes["name"]:
        item.name = changes["name"].strip()
    if "filters" in changes and changes["filters"] is not None:
        item.filters_json = billing_service.sanitize_filters(changes["filters"])
    if "alert_enabled" in changes and changes["alert_enabled"] is not None:
        item.alert_enabled = changes["alert_enabled"]
    db.commit()
    db.refresh(item)
    return billing_service.saved_search_response(item)


@router.delete("/candidate/saved-searches/{search_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_saved_search(
    search_id: int,
    current_user: User = Depends(candidate_only),
    db: Session = Depends(get_db),
):
    item = _own_saved_search(db, current_user, search_id)
    db.delete(item)
    db.commit()
    return None
