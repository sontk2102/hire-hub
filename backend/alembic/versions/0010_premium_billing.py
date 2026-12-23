"""Premium: wallets, mock payment orders, plans, subscriptions,
saved searches, job boosts, candidate skills, billing permissions

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-23

Money is integer VND. The built-in payment provider is ``mock``
(demo checkout only — no real money, no card data). Plans are
seeded here and by ensure_plans() at startup (idempotent).
Downgrade drops all billing tables and candidate skills; wallet
balances, subscriptions and saved searches are lost. The
``saved_search_job_match`` notification enum value is left in
place on PostgreSQL (enum values cannot be removed safely).
"""

from datetime import datetime, timezone
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0010"
down_revision: Union[str, None] = "0009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PLANS = [
    ("candidate-premium", "Candidate Premium", "candidate", 99000, None, 0, 1, 1,
     '["Tìm kiếm nâng cao: khoảng lương, ngày đăng, công ty, nhiều kỹ năng", "Điểm phù hợp (match score) theo kỹ năng hồ sơ", "Lưu bộ lọc tìm kiếm và nhận thông báo job mới khớp", "Gợi ý job phù hợp với hồ sơ", "Huy hiệu Premium trên hồ sơ ứng tuyển"]'),
    ("company-growth", "Company Growth", "company", 299000, 20, 3, 1, 1,
     '["Đăng tối đa 20 tin đang hiển thị cùng lúc (Free: 5)", "3 lượt ghim tin Nổi bật trong 7 ngày", "Huy hiệu Premium cho công ty"]'),
    ("company-pro", "Company Pro", "company", 799000, 50, 15, 2, 2,
     '["Đăng tối đa 50 tin đang hiển thị cùng lúc", "15 lượt ghim tin Nổi bật trong 7 ngày", "Ưu tiên hiển thị tin Nổi bật đầu danh sách"]'),
]

PERMISSIONS = [
    ("billing.view", "Xem thanh toán", "billing", "Xem ví, đơn nạp, subscription và doanh thu"),
    ("billing.manage", "Quản lý thanh toán", "billing", "Điều chỉnh ví, hủy/hoàn tiền subscription"),
    ("plans.manage", "Quản lý gói Premium", "billing", "Sửa giá/quota/trạng thái gói Premium"),
]


def _json():
    return sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(
            "ALTER TYPE notification_type ADD VALUE IF NOT EXISTS "
            "'saved_search_job_match'"
        )

    op.create_table(
        "candidate_skills",
        sa.Column("candidate_profile_id", sa.Integer(), nullable=False),
        sa.Column("skill_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["candidate_profile_id"], ["candidate_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["skill_id"], ["skills.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("candidate_profile_id", "skill_id"),
    )
    op.create_index("ix_candidate_skills_skill_id", "candidate_skills", ["skill_id"])

    op.create_table(
        "wallets",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("balance_vnd", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("balance_vnd >= 0", name="ck_wallets_balance_non_negative"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", name="uq_wallets_user_id"),
    )
    op.create_index("ix_wallets_id", "wallets", ["id"])
    op.create_index("ix_wallets_user_id", "wallets", ["user_id"])

    op.create_table(
        "wallet_transactions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("wallet_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("type", sa.String(32), nullable=False),
        sa.Column("amount_vnd", sa.Integer(), nullable=False),
        sa.Column("balance_after", sa.Integer(), nullable=False),
        sa.Column("reference_type", sa.String(64), nullable=True),
        sa.Column("reference_id", sa.Integer(), nullable=True),
        sa.Column("description", sa.String(500), nullable=False),
        sa.Column("idempotency_key", sa.String(255), nullable=False),
        sa.Column("metadata", _json(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount_vnd <> 0", name="ck_wallet_tx_amount_non_zero"),
        sa.CheckConstraint("balance_after >= 0", name="ck_wallet_tx_balance_non_negative"),
        sa.CheckConstraint("type IN ('topup','purchase','refund','adjustment')", name="ck_wallet_tx_type"),
        sa.ForeignKeyConstraint(["wallet_id"], ["wallets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key", name="uq_wallet_tx_idempotency_key"),
    )
    op.create_index("ix_wallet_transactions_id", "wallet_transactions", ["id"])
    op.create_index("ix_wallet_transactions_wallet_id", "wallet_transactions", ["wallet_id"])
    op.create_index("ix_wallet_transactions_user_id", "wallet_transactions", ["user_id"])
    op.create_index("ix_wallet_transactions_type", "wallet_transactions", ["type"])
    op.create_index("ix_wallet_transactions_reference_id", "wallet_transactions", ["reference_id"])
    op.create_index("ix_wallet_tx_user_created", "wallet_transactions", ["user_id", "created_at", "id"])

    op.create_table(
        "payment_orders",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("purpose", sa.String(32), nullable=False),
        sa.Column("amount_vnd", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("provider_ref", sa.String(255), nullable=False),
        sa.Column("idempotency_key", sa.String(255), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount_vnd > 0", name="ck_payment_orders_amount_positive"),
        sa.CheckConstraint("status IN ('pending','paid','failed','cancelled','expired')", name="ck_payment_orders_status"),
        sa.CheckConstraint("purpose IN ('topup')", name="ck_payment_orders_purpose"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider_ref", name="uq_payment_orders_provider_ref"),
        sa.UniqueConstraint("idempotency_key", name="uq_payment_orders_idempotency_key"),
    )
    op.create_index("ix_payment_orders_id", "payment_orders", ["id"])
    op.create_index("ix_payment_orders_user_id", "payment_orders", ["user_id"])
    op.create_index("ix_payment_orders_provider", "payment_orders", ["provider"])
    op.create_index("ix_payment_orders_status", "payment_orders", ["status"])
    op.create_index("ix_payment_orders_user_created", "payment_orders", ["user_id", "created_at", "id"])
    op.create_index("ix_payment_orders_status_expires", "payment_orders", ["status", "expires_at"])

    op.create_table(
        "premium_plans",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("slug", sa.String(64), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("audience", sa.String(32), nullable=False),
        sa.Column("price_vnd", sa.Integer(), nullable=False),
        sa.Column("duration_days", sa.Integer(), nullable=False),
        sa.Column("job_quota", sa.Integer(), nullable=True),
        sa.Column("featured_credits", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("tier", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("features", _json(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("price_vnd >= 0", name="ck_premium_plans_price"),
        sa.CheckConstraint("duration_days > 0", name="ck_premium_plans_duration"),
        sa.CheckConstraint("audience IN ('candidate','company')", name="ck_premium_plans_audience"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug", name="uq_premium_plans_slug"),
    )
    op.create_index("ix_premium_plans_id", "premium_plans", ["id"])
    op.create_index("ix_premium_plans_slug", "premium_plans", ["slug"])
    op.create_index("ix_premium_plans_audience", "premium_plans", ["audience"])

    op.create_table(
        "subscriptions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("plan_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("auto_renew", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("price_paid_vnd", sa.Integer(), nullable=False),
        sa.Column("featured_credits_remaining", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("idempotency_key", sa.String(255), nullable=False),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('active','cancelled','expired')", name="ck_subscriptions_status"),
        sa.CheckConstraint("price_paid_vnd >= 0", name="ck_subscriptions_price"),
        sa.CheckConstraint("featured_credits_remaining >= 0", name="ck_subscriptions_credits"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["plan_id"], ["premium_plans.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key", name="uq_subscriptions_idempotency_key"),
    )
    op.create_index("ix_subscriptions_id", "subscriptions", ["id"])
    op.create_index("ix_subscriptions_user_id", "subscriptions", ["user_id"])
    op.create_index("ix_subscriptions_plan_id", "subscriptions", ["plan_id"])
    op.create_index("ix_subscriptions_status", "subscriptions", ["status"])
    op.create_index("ix_subscriptions_ends_at", "subscriptions", ["ends_at"])
    op.create_index("ix_subscriptions_user_ends", "subscriptions", ["user_id", "ends_at", "id"])

    op.create_table(
        "saved_searches",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("filters", _json(), nullable=False),
        sa.Column("alert_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_saved_searches_id", "saved_searches", ["id"])
    op.create_index("ix_saved_searches_user_id", "saved_searches", ["user_id"])
    op.create_index("ix_saved_searches_user_created", "saved_searches", ["user_id", "created_at", "id"])

    op.create_table(
        "job_boosts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("subscription_id", sa.Integer(), nullable=True),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["subscription_id"], ["subscriptions.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_job_boosts_id", "job_boosts", ["id"])
    op.create_index("ix_job_boosts_job_id", "job_boosts", ["job_id"])
    op.create_index("ix_job_boosts_user_id", "job_boosts", ["user_id"])
    op.create_index("ix_job_boosts_ends_at", "job_boosts", ["ends_at"])
    op.create_index("ix_job_boosts_job_ends", "job_boosts", ["job_id", "ends_at"])
    op.create_index("ix_job_boosts_user_ends", "job_boosts", ["user_id", "ends_at"])

    now = datetime.now(timezone.utc)
    plans = sa.table(
        "premium_plans",
        sa.column("slug", sa.String), sa.column("name", sa.String),
        sa.column("audience", sa.String), sa.column("price_vnd", sa.Integer),
        sa.column("duration_days", sa.Integer), sa.column("job_quota", sa.Integer),
        sa.column("featured_credits", sa.Integer), sa.column("tier", sa.Integer),
        sa.column("features", sa.JSON), sa.column("is_active", sa.Boolean),
        sa.column("sort_order", sa.Integer),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    import json as _json_module

    for slug, name, audience, price, quota, credits, tier, sort_order, features in PLANS:
        bind.execute(
            plans.insert().values(
                slug=slug, name=name, audience=audience, price_vnd=price,
                duration_days=30, job_quota=quota, featured_credits=credits,
                tier=tier, features=_json_module.loads(features),
                is_active=True, sort_order=sort_order,
                created_at=now, updated_at=now,
            )
        )

    permissions = sa.table(
        "permissions",
        sa.column("id", sa.Integer), sa.column("code", sa.String),
        sa.column("name", sa.String), sa.column("description", sa.Text),
        sa.column("group", sa.String),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    permission_ids = {}
    for code, name, group, description in PERMISSIONS:
        existing = bind.execute(
            sa.select(permissions.c.id).where(permissions.c.code == code)
        ).scalar_one_or_none()
        if existing is None:
            existing = bind.execute(
                permissions.insert()
                .values(code=code, name=name, description=description,
                        group=group, created_at=now, updated_at=now)
                .returning(permissions.c.id)
            ).scalar_one()
        permission_ids[code] = existing

    # Auditor gains read-only billing visibility; nobody else is
    # auto-granted billing permissions.
    roles = sa.table(
        "admin_roles", sa.column("id", sa.Integer), sa.column("slug", sa.String)
    )
    auditor_id = bind.execute(
        sa.select(roles.c.id).where(roles.c.slug == "auditor")
    ).scalar_one_or_none()
    if auditor_id is not None:
        links = sa.table(
            "admin_role_permissions",
            sa.column("role_id", sa.Integer),
            sa.column("permission_id", sa.Integer),
        )
        exists = bind.execute(
            sa.select(links.c.role_id).where(
                links.c.role_id == auditor_id,
                links.c.permission_id == permission_ids["billing.view"],
            )
        ).first()
        if exists is None:
            bind.execute(
                links.insert().values(
                    role_id=auditor_id,
                    permission_id=permission_ids["billing.view"],
                )
            )


def downgrade() -> None:
    bind = op.get_bind()
    # Remove billing permissions (and their role links) first.
    permissions = sa.table(
        "permissions", sa.column("id", sa.Integer), sa.column("code", sa.String)
    )
    links = sa.table(
        "admin_role_permissions",
        sa.column("role_id", sa.Integer), sa.column("permission_id", sa.Integer),
    )
    codes = [code for code, *_ in PERMISSIONS]
    ids = [
        row[0]
        for row in bind.execute(
            sa.select(permissions.c.id).where(permissions.c.code.in_(codes))
        )
    ]
    if ids:
        bind.execute(links.delete().where(links.c.permission_id.in_(ids)))
        bind.execute(permissions.delete().where(permissions.c.id.in_(ids)))

    for table in (
        "job_boosts", "saved_searches", "subscriptions", "premium_plans",
        "payment_orders", "wallet_transactions", "wallets", "candidate_skills",
    ):
        op.drop_table(table)
