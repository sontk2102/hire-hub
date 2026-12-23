import hashlib
import hmac
import json
from datetime import timedelta

from sqlalchemy import select, update

from app.core.config import settings
from app.models.billing import PaymentOrder, Subscription, Wallet
from app.models.user import User, utcnow
from tests.conftest import TestingSessionLocal
from tests.test_admin import make_admin
from tests.test_jobs import create_job, job_payload, register_and_login
from tests.test_rbac import create_sub_admin


def topup(client, headers, amount=500_000, outcome="success"):
    order = client.post(
        "/api/wallet/topup-orders", headers=headers, json={"amount_vnd": amount}
    )
    assert order.status_code == 201, order.text
    order = order.json()
    confirm = client.post(
        f"/api/wallet/topup-orders/{order['id']}/mock-confirm",
        headers=headers,
        json={"outcome": outcome},
    )
    assert confirm.status_code == 200, confirm.text
    return order, confirm.json()


def purchase(client, headers, slug, key=None):
    payload = {"plan_slug": slug}
    if key:
        payload["idempotency_key"] = key
    return client.post("/api/premium/purchase", headers=headers, json=payload)


def balance(client, headers):
    return client.get("/api/wallet", headers=headers).json()["balance_vnd"]


def test_mock_topup_success_failure_cancel_and_idempotent_confirm(client):
    candidate = register_and_login(client, "cand@example.com", "candidate")
    order, confirmed = topup(client, candidate, 200_000)
    assert confirmed["status"] == "paid"
    assert balance(client, candidate) == 200_000

    # Duplicate confirm cannot double-credit.
    again = client.post(
        f"/api/wallet/topup-orders/{order['id']}/mock-confirm",
        headers=candidate,
        json={"outcome": "success"},
    )
    assert again.status_code == 200
    assert balance(client, candidate) == 200_000

    _order, failed = topup(client, candidate, 100_000, outcome="failed")
    assert failed["status"] == "failed"
    _order, cancelled = topup(client, candidate, 100_000, outcome="cancelled")
    assert cancelled["status"] == "cancelled"
    assert balance(client, candidate) == 200_000

    txs = client.get("/api/wallet/transactions", headers=candidate).json()
    assert txs["total"] == 1
    assert txs["items"][0]["type"] == "topup"
    assert txs["items"][0]["balance_after"] == 200_000

    # Another user cannot see or confirm the order.
    other = register_and_login(client, "other@example.com", "candidate")
    assert (
        client.get(f"/api/wallet/topup-orders/{order['id']}", headers=other).status_code
        == 404
    )


def test_topup_order_expires_and_webhook_is_signed_and_idempotent(client, monkeypatch):
    candidate = register_and_login(client, "cand@example.com", "candidate")
    order = client.post(
        "/api/wallet/topup-orders", headers=candidate, json={"amount_vnd": 50_000}
    ).json()
    with TestingSessionLocal() as db:
        db.execute(
            update(PaymentOrder)
            .where(PaymentOrder.id == order["id"])
            .values(expires_at=utcnow() - timedelta(minutes=1))
        )
        db.commit()
    confirm = client.post(
        f"/api/wallet/topup-orders/{order['id']}/mock-confirm",
        headers=candidate,
        json={"outcome": "success"},
    )
    assert confirm.status_code == 409
    assert balance(client, candidate) == 0
    assert (
        client.get(f"/api/wallet/topup-orders/{order['id']}", headers=candidate).json()["status"]
        == "expired"
    )

    # Signed webhook settles a fresh order exactly once.
    monkeypatch.setattr(settings, "payment_webhook_secret", "test-webhook-secret")
    order2 = client.post(
        "/api/wallet/topup-orders", headers=candidate, json={"amount_vnd": 100_000}
    ).json()
    body = json.dumps(
        {"provider_ref": order2["provider_ref"], "outcome": "paid", "amount_vnd": 1}
    ).encode()
    signature = hmac.new(b"test-webhook-secret", body, hashlib.sha256).hexdigest()
    bad = client.post(
        "/api/payments/webhook",
        content=body,
        headers={"x-payment-signature": "0" * 64, "content-type": "application/json"},
    )
    assert bad.status_code == 401
    for _ in range(2):
        ok = client.post(
            "/api/payments/webhook",
            content=body,
            headers={
                "x-payment-signature": signature,
                "content-type": "application/json",
            },
        )
        assert ok.status_code == 200, ok.text
        assert ok.json()["status"] == "paid"
    # Amount came from the stored order, not the callback payload.
    assert balance(client, candidate) == 100_000


def test_candidate_purchase_renewal_expiry_and_wrong_audience(client):
    candidate = register_and_login(client, "cand@example.com", "candidate")
    company = register_and_login(client, "comp@example.com", "company")

    # Insufficient balance and wrong-audience plans are rejected.
    response = purchase(client, candidate, "candidate-premium")
    assert response.status_code == 402
    assert response.json()["detail"]["code"] == "insufficient_balance"
    topup(client, candidate, 500_000)
    assert purchase(client, candidate, "company-growth").status_code == 422
    topup(client, company, 500_000)
    assert purchase(client, company, "candidate-premium").status_code == 422

    first = purchase(client, candidate, "candidate-premium", key="buy-1")
    assert first.status_code == 201, first.text
    assert balance(client, candidate) == 401_000
    # Idempotent retry: same subscription, no second debit.
    retry = purchase(client, candidate, "candidate-premium", key="buy-1")
    assert retry.status_code == 201
    assert retry.json()["id"] == first.json()["id"]
    assert balance(client, candidate) == 401_000

    me = client.get("/api/premium/me", headers=candidate).json()
    assert me["is_premium"] is True
    assert me["plan_slug"] == "candidate-premium"

    renewed = purchase(client, candidate, "candidate-premium", key="buy-2")
    assert renewed.status_code == 201
    assert renewed.json()["ends_at"] > first.json()["ends_at"]
    assert balance(client, candidate) == 302_000

    # Expiry is time-based: moving ends_at into the past drops premium.
    with TestingSessionLocal() as db:
        db.execute(
            update(Subscription)
            .where(Subscription.status == "active")
            .values(ends_at=utcnow() - timedelta(days=1))
        )
        db.commit()
    me = client.get("/api/premium/me", headers=candidate).json()
    assert me["is_premium"] is False


def test_company_upgrade_proration_and_downgrade_blocked(client):
    company = register_and_login(client, "comp@example.com", "company")
    topup(client, company, 2_000_000)
    growth = purchase(client, company, "company-growth", key="g1")
    assert growth.status_code == 201, growth.text
    assert growth.json()["featured_credits_remaining"] == 3
    assert balance(client, company) == 1_701_000

    pro = purchase(client, company, "company-pro", key="p1")
    assert pro.status_code == 201, pro.text
    # Prorated difference for ~30 remaining days, expiry not lost.
    assert 490_000 <= pro.json()["price_paid_vnd"] <= 500_000
    assert pro.json()["ends_at"] == growth.json()["ends_at"]
    assert pro.json()["featured_credits_remaining"] == 15
    me = client.get("/api/premium/me", headers=company).json()
    assert me["job_quota_limit"] == 50

    downgrade = purchase(client, company, "company-growth", key="g2")
    assert downgrade.status_code == 409


def test_candidate_premium_advanced_search_match_and_saved_search_alert(client):
    company = register_and_login(client, "comp@example.com", "company", "Acme")
    create_job(
        client, company, title="React FastAPI Dev", skills=["React", "FastAPI", "Docker"]
    )
    create_job(
        client,
        company,
        title="Java Dev",
        skills=["Java", "Spring Boot"],
        salary_min=10_000_000,
        salary_max=15_000_000,
    )
    candidate = register_and_login(client, "cand@example.com", "candidate")

    # Free candidate and guests are blocked from advanced search.
    for headers in (candidate, {}):
        blocked = client.get(
            "/api/jobs", headers=headers, params={"salary_max": 20_000_000}
        )
        assert blocked.status_code == 402
        assert blocked.json()["detail"]["code"] == "premium_required"
    assert (
        client.get("/api/candidate/recommended-jobs", headers=candidate).status_code
        == 402
    )
    assert (
        client.post(
            "/api/candidate/saved-searches",
            headers=candidate,
            json={"name": "x", "filters": {}},
        ).status_code
        == 402
    )
    # Basic search still works for free users.
    assert client.get("/api/jobs", headers=candidate).json()["total"] == 2

    # Profile skills drive the match score.
    profile = client.patch(
        "/api/candidate/profile",
        headers=candidate,
        json={"skills": ["React", "FastAPI"]},
    )
    assert profile.status_code == 200, profile.text
    assert profile.json()["skills"] == ["FastAPI", "React"]

    topup(client, candidate, 200_000)
    assert purchase(client, candidate, "candidate-premium").status_code == 201

    advanced = client.get(
        "/api/jobs",
        headers=candidate,
        params={"skills": "React,FastAPI", "skill_match": "all", "sort": "match"},
    )
    assert advanced.status_code == 200, advanced.text
    items = advanced.json()["items"]
    assert [item["title"] for item in items] == ["React FastAPI Dev"]
    assert items[0]["match_score"] == 67
    assert set(items[0]["matched_skills"]) == {"React", "FastAPI"}
    assert items[0]["missing_skills"] == ["Docker"]

    recommended = client.get("/api/candidate/recommended-jobs", headers=candidate)
    assert recommended.status_code == 200
    assert recommended.json()["items"][0]["title"] == "React FastAPI Dev"

    saved = client.post(
        "/api/candidate/saved-searches",
        headers=candidate,
        json={
            "name": "React remote",
            "filters": {"skills": ["React"], "skill_match": "any"},
            "alert_enabled": True,
        },
    )
    assert saved.status_code == 201, saved.text

    # A newly published matching job creates one realtime-ready
    # notification; a non-matching job does not.
    create_job(client, company, title="React Native Dev", skills=["React"])
    create_job(client, company, title="Go Dev", skills=["Go"])
    notifications = client.get("/api/notifications", headers=candidate).json()
    matches = [
        item
        for item in notifications["items"]
        if item["type"] == "saved_search_job_match"
    ]
    assert len(matches) == 1
    assert "React Native Dev" in matches[0]["body"]


def test_company_quota_create_publish_reopen_and_boost(client):
    company = register_and_login(client, "comp@example.com", "company")
    jobs = [create_job(client, company, title=f"Job {i}") for i in range(5)]

    # Sixth published job exceeds the free quota of 5.
    blocked = client.post("/api/jobs", headers=company, json=job_payload(title="Job 6"))
    assert blocked.status_code == 402
    detail = blocked.json()["detail"]
    assert detail["code"] == "quota_exceeded"
    assert detail["used"] == 5 and detail["limit"] == 5

    # Drafts are still allowed, publishing them is not.
    draft = create_job(client, company, title="Draft Job", status="draft")
    publish = client.patch(
        f"/api/jobs/{draft['id']}", headers=company, json={"status": "published"}
    )
    assert publish.status_code == 402

    # Free companies cannot boost.
    boost = client.post(f"/api/company/jobs/{jobs[0]['id']}/boost", headers=company)
    assert boost.status_code == 402
    assert boost.json()["detail"]["code"] == "premium_required"

    topup(client, company, 500_000)
    assert purchase(client, company, "company-growth").status_code == 201
    me = client.get("/api/premium/me", headers=company).json()
    assert me["job_quota_used"] == 5 and me["job_quota_limit"] == 20

    published = client.patch(
        f"/api/jobs/{draft['id']}", headers=company, json={"status": "published"}
    )
    assert published.status_code == 200, published.text

    boosted = client.post(f"/api/company/jobs/{jobs[0]['id']}/boost", headers=company)
    assert boosted.status_code == 200, boosted.text
    assert boosted.json()["is_featured"] is True
    # Second boost of the same job and credit accounting.
    assert (
        client.post(f"/api/company/jobs/{jobs[0]['id']}/boost", headers=company).status_code
        == 409
    )
    me = client.get("/api/premium/me", headers=company).json()
    assert me["featured_credits_remaining"] == 2

    # Featured job ranks first in the public list.
    public = client.get("/api/jobs", params={"page_size": 10}).json()
    assert public["items"][0]["id"] == jobs[0]["id"]
    assert public["items"][0]["is_featured"] is True

    # Expired boost loses priority.
    from app.models.billing import JobBoost

    with TestingSessionLocal() as db:
        db.execute(
            update(JobBoost).values(ends_at=utcnow() - timedelta(days=1))
        )
        db.commit()
    public = client.get("/api/jobs", params={"page_size": 10}).json()
    assert all(not item["is_featured"] for item in public["items"])


def test_admin_billing_rbac_adjustment_refund_and_audit(client):
    super_admin = make_admin(client)
    candidate = register_and_login(client, "cand@example.com", "candidate")
    candidate_id = client.get("/api/auth/me", headers=candidate).json()["id"]
    topup(client, candidate, 200_000)
    sub = purchase(client, candidate, "candidate-premium").json()

    # Auditor can view billing but cannot manage it.
    _account, auditor = create_sub_admin(
        client, super_admin, "auditor@example.com", ["auditor"]
    )
    assert client.get("/api/admin/billing/summary", headers=auditor).status_code == 200
    assert client.get("/api/admin/billing/orders", headers=auditor).status_code == 200
    assert (
        client.post(
            "/api/admin/billing/wallets/adjust",
            headers=auditor,
            json={"user_id": candidate_id, "amount_vnd": 1000, "reason": "test"},
        ).status_code
        == 403
    )
    # Moderator has no billing access at all.
    _account, moderator = create_sub_admin(
        client, super_admin, "mod@example.com", ["moderator"]
    )
    assert client.get("/api/admin/billing/summary", headers=moderator).status_code == 403

    summary = client.get("/api/admin/billing/summary", headers=super_admin).json()
    assert summary["is_mock"] is True
    assert summary["mock_revenue_vnd"] == 200_000
    assert summary["active_subscriptions"] == 1

    adjusted = client.post(
        "/api/admin/billing/wallets/adjust",
        headers=super_admin,
        json={"user_id": candidate_id, "amount_vnd": 50_000, "reason": "Khuyến mãi demo"},
    )
    assert adjusted.status_code == 200, adjusted.text
    assert balance(client, candidate) == 151_000

    refunded = client.post(
        f"/api/admin/billing/subscriptions/{sub['id']}/cancel",
        headers=super_admin,
        params={"refund": True},
    )
    assert refunded.status_code == 200, refunded.text
    assert refunded.json()["status"] == "cancelled"
    # Refund is a reversing ledger entry; premium is gone.
    assert balance(client, candidate) == 250_000
    assert client.get("/api/premium/me", headers=candidate).json()["is_premium"] is False
    tx_types = [
        tx["type"]
        for tx in client.get("/api/wallet/transactions", headers=candidate).json()["items"]
    ]
    assert "refund" in tx_types and "adjustment" in tx_types

    audit = client.get("/api/admin/audit-logs", headers=super_admin).json()
    actions = {item["action"] for item in audit["items"]}
    assert "billing.wallet_adjust" in actions
    assert "billing.subscription_refund" in actions


def test_double_spend_is_prevented_by_conditional_debit(client):
    candidate = register_and_login(client, "cand@example.com", "candidate")
    topup(client, candidate, 100_000)
    assert purchase(client, candidate, "candidate-premium", key="a").status_code == 201
    # Only 1.000đ remains: a second purchase cannot go negative.
    second = purchase(client, candidate, "candidate-premium", key="b")
    assert second.status_code == 402
    assert balance(client, candidate) == 1_000
    with TestingSessionLocal() as db:
        wallet = db.scalar(select(Wallet))
        assert wallet.balance_vnd == 1_000
