from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class WalletResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: int
    balance_vnd: int
    created_at: datetime
    updated_at: datetime


class WalletTransactionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    wallet_id: int
    user_id: int
    type: str
    amount_vnd: int
    balance_after: int
    reference_type: str | None
    reference_id: int | None
    description: str
    created_at: datetime


class TransactionListResponse(BaseModel):
    items: list[WalletTransactionResponse]
    total: int
    page: int
    page_size: int


class TopupCreate(BaseModel):
    amount_vnd: int = Field(ge=10_000, le=10_000_000)
    idempotency_key: str | None = Field(default=None, max_length=255)


class PaymentOrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: int
    purpose: str
    amount_vnd: int
    provider: str
    status: str
    provider_ref: str
    expires_at: datetime
    paid_at: datetime | None
    created_at: datetime
    updated_at: datetime


class OrderListResponse(BaseModel):
    items: list[PaymentOrderResponse]
    total: int
    page: int
    page_size: int


class MockConfirmRequest(BaseModel):
    outcome: str = Field(pattern="^(success|failed|cancelled)$")


class PremiumPlanResponse(BaseModel):
    id: int
    slug: str
    name: str
    audience: str
    price_vnd: int
    duration_days: int
    job_quota: int | None
    featured_credits: int
    tier: int
    features: list[str]
    is_active: bool


class SubscriptionResponse(BaseModel):
    id: int
    user_id: int
    plan: PremiumPlanResponse
    status: str
    starts_at: datetime
    ends_at: datetime
    auto_renew: bool
    price_paid_vnd: int
    featured_credits_remaining: int
    cancelled_at: datetime | None
    created_at: datetime


class SubscriptionListResponse(BaseModel):
    items: list[SubscriptionResponse]
    total: int
    page: int
    page_size: int


class PurchaseRequest(BaseModel):
    plan_slug: str = Field(min_length=1, max_length=64)
    idempotency_key: str | None = Field(default=None, max_length=255)
    auto_renew: bool = False


class PremiumMeResponse(BaseModel):
    role: str
    is_premium: bool
    plan_slug: str | None
    plan_name: str | None
    expires_at: datetime | None
    auto_renew: bool
    wallet_balance_vnd: int
    job_quota_used: int | None
    job_quota_limit: int | None
    featured_credits_remaining: int
    subscription: SubscriptionResponse | None


class SavedSearchCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    filters: dict[str, Any] = Field(default_factory=dict)
    alert_enabled: bool = True

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Name must not be empty")
        return value


class SavedSearchUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    filters: dict[str, Any] | None = None
    alert_enabled: bool | None = None


class SavedSearchResponse(BaseModel):
    id: int
    user_id: int
    name: str
    filters: dict[str, Any]
    alert_enabled: bool
    created_at: datetime
    updated_at: datetime


class AdminBillingSummary(BaseModel):
    mock_revenue_vnd: int
    paid_orders: int
    pending_orders: int
    active_subscriptions: int
    total_wallet_balance_vnd: int
    provider: str
    is_mock: bool


class AdminWalletAdjustRequest(BaseModel):
    user_id: int
    amount_vnd: int
    reason: str = Field(min_length=3, max_length=500)

    @field_validator("amount_vnd")
    @classmethod
    def non_zero(cls, value: int) -> int:
        if value == 0 or abs(value) > 100_000_000:
            raise ValueError("amount_vnd must be non-zero and within limits")
        return value


class AdminPlanUpdate(BaseModel):
    price_vnd: int | None = Field(default=None, ge=0, le=100_000_000)
    job_quota: int | None = Field(default=None, ge=0, le=10000)
    featured_credits: int | None = Field(default=None, ge=0, le=10000)
    is_active: bool | None = None


class AdminOrderResponse(PaymentOrderResponse):
    user_email: str = ""


class AdminOrderListResponse(BaseModel):
    items: list[AdminOrderResponse]
    total: int
    page: int
    page_size: int


class AdminSubscriptionResponse(SubscriptionResponse):
    user_email: str = ""


class AdminSubscriptionListResponse(BaseModel):
    items: list[AdminSubscriptionResponse]
    total: int
    page: int
    page_size: int


class AdminWalletResponse(WalletResponse):
    user_email: str = ""
    user_role: str = ""


class AdminWalletListResponse(BaseModel):
    items: list[AdminWalletResponse]
    total: int
    page: int
    page_size: int


class AdminTransactionResponse(WalletTransactionResponse):
    user_email: str = ""


class AdminTransactionListResponse(BaseModel):
    items: list[AdminTransactionResponse]
    total: int
    page: int
    page_size: int
