"""Wallet, mock payments, Premium plans/subscriptions (0010).

Money is always integer VND. The wallet balance is a cached total;
``wallet_transactions`` is the immutable ledger that explains every
change. Payment orders are provider-agnostic: the built-in provider
is ``mock`` (demo checkout, no real money, no card data ever), and a
real provider (VNPay/MoMo/Stripe) can be added behind the same order
+ signed-webhook contract without changing wallet/subscription code.
"""

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.user import utcnow

if TYPE_CHECKING:
    from app.models.job import Job
    from app.models.user import User


def _json():
    return JSON().with_variant(JSONB(), "postgresql")


class Wallet(Base):
    __tablename__ = "wallets"
    __table_args__ = (
        CheckConstraint("balance_vnd >= 0", name="ck_wallets_balance_non_negative"),
        UniqueConstraint("user_id", name="uq_wallets_user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    balance_vnd: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    user: Mapped["User"] = relationship()
    transactions: Mapped[list["WalletTransaction"]] = relationship(
        back_populates="wallet", cascade="all, delete-orphan"
    )


class WalletTransaction(Base):
    """Immutable ledger row. Amount is signed; balance_after is the
    wallet total immediately after this entry. Corrections are new
    reversing entries, never edits."""

    __tablename__ = "wallet_transactions"
    __table_args__ = (
        CheckConstraint("amount_vnd <> 0", name="ck_wallet_tx_amount_non_zero"),
        CheckConstraint("balance_after >= 0", name="ck_wallet_tx_balance_non_negative"),
        CheckConstraint(
            "type IN ('topup','purchase','refund','adjustment')",
            name="ck_wallet_tx_type",
        ),
        UniqueConstraint("idempotency_key", name="uq_wallet_tx_idempotency_key"),
        Index("ix_wallet_tx_user_created", "user_id", "created_at", "id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    wallet_id: Mapped[int] = mapped_column(
        ForeignKey("wallets.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    type: Mapped[str] = mapped_column(String(32), index=True)
    amount_vnd: Mapped[int] = mapped_column(Integer)
    balance_after: Mapped[int] = mapped_column(Integer)
    reference_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reference_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    description: Mapped[str] = mapped_column(String(500), default="")
    idempotency_key: Mapped[str] = mapped_column(String(255))
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        "metadata", _json(), default=dict
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    wallet: Mapped[Wallet] = relationship(back_populates="transactions")
    user: Mapped["User"] = relationship()


class PaymentOrder(Base):
    __tablename__ = "payment_orders"
    __table_args__ = (
        CheckConstraint("amount_vnd > 0", name="ck_payment_orders_amount_positive"),
        CheckConstraint(
            "status IN ('pending','paid','failed','cancelled','expired')",
            name="ck_payment_orders_status",
        ),
        CheckConstraint("purpose IN ('topup')", name="ck_payment_orders_purpose"),
        UniqueConstraint("provider_ref", name="uq_payment_orders_provider_ref"),
        UniqueConstraint("idempotency_key", name="uq_payment_orders_idempotency_key"),
        Index("ix_payment_orders_user_created", "user_id", "created_at", "id"),
        Index("ix_payment_orders_status_expires", "status", "expires_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    purpose: Mapped[str] = mapped_column(String(32), default="topup")
    amount_vnd: Mapped[int] = mapped_column(Integer)
    provider: Mapped[str] = mapped_column(String(32), default="mock", index=True)
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    provider_ref: Mapped[str] = mapped_column(String(255))
    idempotency_key: Mapped[str] = mapped_column(String(255))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    user: Mapped["User"] = relationship()


class PremiumPlan(Base):
    __tablename__ = "premium_plans"
    __table_args__ = (
        CheckConstraint("price_vnd >= 0", name="ck_premium_plans_price"),
        CheckConstraint("duration_days > 0", name="ck_premium_plans_duration"),
        CheckConstraint(
            "audience IN ('candidate','company')", name="ck_premium_plans_audience"
        ),
        UniqueConstraint("slug", name="uq_premium_plans_slug"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    slug: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(255))
    audience: Mapped[str] = mapped_column(String(32), index=True)
    price_vnd: Mapped[int] = mapped_column(Integer)
    duration_days: Mapped[int] = mapped_column(Integer, default=30)
    job_quota: Mapped[int | None] = mapped_column(Integer, nullable=True)
    featured_credits: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    tier: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    features_json: Mapped[list[str]] = mapped_column("features", _json(), default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    subscriptions: Mapped[list["Subscription"]] = relationship(back_populates="plan")


class Subscription(Base):
    __tablename__ = "subscriptions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active','cancelled','expired')",
            name="ck_subscriptions_status",
        ),
        CheckConstraint("price_paid_vnd >= 0", name="ck_subscriptions_price"),
        CheckConstraint(
            "featured_credits_remaining >= 0", name="ck_subscriptions_credits"
        ),
        UniqueConstraint("idempotency_key", name="uq_subscriptions_idempotency_key"),
        Index("ix_subscriptions_user_ends", "user_id", "ends_at", "id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    plan_id: Mapped[int] = mapped_column(
        ForeignKey("premium_plans.id", ondelete="RESTRICT"), index=True
    )
    status: Mapped[str] = mapped_column(String(32), default="active", index=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    auto_renew: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    price_paid_vnd: Mapped[int] = mapped_column(Integer, default=0)
    featured_credits_remaining: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0"
    )
    idempotency_key: Mapped[str] = mapped_column(String(255))
    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    user: Mapped["User"] = relationship()
    plan: Mapped[PremiumPlan] = relationship(back_populates="subscriptions")


class SavedSearch(Base):
    __tablename__ = "saved_searches"
    __table_args__ = (
        Index("ix_saved_searches_user_created", "user_id", "created_at", "id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(255))
    filters_json: Mapped[dict[str, Any]] = mapped_column("filters", _json(), default=dict)
    alert_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    user: Mapped["User"] = relationship()


class JobBoost(Base):
    __tablename__ = "job_boosts"
    __table_args__ = (
        Index("ix_job_boosts_job_ends", "job_id", "ends_at"),
        Index("ix_job_boosts_user_ends", "user_id", "ends_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    job_id: Mapped[int] = mapped_column(
        ForeignKey("jobs.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    subscription_id: Mapped[int | None] = mapped_column(
        ForeignKey("subscriptions.id", ondelete="SET NULL"), nullable=True
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    job: Mapped["Job"] = relationship(back_populates="boosts")
    user: Mapped["User"] = relationship()
