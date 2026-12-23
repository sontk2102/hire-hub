"""Rate limiting for POST /api/auth/login and /api/auth/register.

Thresholds are lowered via monkeypatch so the tests stay fast; the
production defaults live in app/core/config.py.
"""

import pytest

from app.core.config import settings
from app.core.rate_limit import SlidingWindowRateLimiter


@pytest.fixture()
def small_limits(monkeypatch):
    monkeypatch.setattr(settings, "login_rate_limit_attempts", 3)
    monkeypatch.setattr(settings, "login_rate_limit_window_seconds", 300)
    monkeypatch.setattr(settings, "register_rate_limit_attempts", 3)
    monkeypatch.setattr(settings, "register_rate_limit_window_seconds", 3600)


def _register(client, email):
    return client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "password123",
            "full_name": "Rate Limit User",
            "role": "candidate",
        },
    )


def _login(client, email="candidate@example.com", password="wrong-password", **kwargs):
    return client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        **kwargs,
    )


def test_login_blocked_after_threshold(client, small_limits):
    assert _register(client, "candidate@example.com").status_code == 201

    for _ in range(3):
        assert _login(client).status_code == 401

    blocked = _login(client)
    assert blocked.status_code == 429
    assert blocked.json() == {
        "detail": "Too many attempts. Please try again later."
    }
    assert int(blocked.headers["Retry-After"]) >= 1

    # Even the correct password is throttled until the window drains.
    assert _login(client, password="password123").status_code == 429


def test_register_blocked_after_threshold(client, small_limits):
    for index in range(3):
        assert _register(client, f"user{index}@example.com").status_code == 201

    blocked = _register(client, "user3@example.com")
    assert blocked.status_code == 429
    assert blocked.json()["detail"] == "Too many attempts. Please try again later."
    assert int(blocked.headers["Retry-After"]) >= 1


def test_normal_register_and_login_flow_unaffected(client, small_limits):
    assert _register(client, "candidate@example.com").status_code == 201

    login = _login(client, password="password123")
    assert login.status_code == 200
    token = login.json()["access_token"]

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200


def test_login_and_register_have_separate_buckets(client, small_limits):
    for _ in range(3):
        assert _login(client, email="nobody@example.com").status_code == 401
    assert _login(client, email="nobody@example.com").status_code == 429

    # Exhausting the login bucket must not block registration.
    assert _register(client, "fresh@example.com").status_code == 201


def test_forged_forwarded_for_header_does_not_bypass_limit(client, small_limits):
    for index in range(3):
        response = _login(
            client,
            email="nobody@example.com",
            headers={"X-Forwarded-For": f"203.0.113.{index}"},
        )
        assert response.status_code == 401

    blocked = _login(
        client,
        email="nobody@example.com",
        headers={"X-Forwarded-For": "203.0.113.99"},
    )
    assert blocked.status_code == 429


def test_sliding_window_allows_again_after_window_passes():
    limiter = SlidingWindowRateLimiter()
    assert limiter.check("login:1.2.3.4", limit=2, window_seconds=60, now=100.0) is None
    assert limiter.check("login:1.2.3.4", limit=2, window_seconds=60, now=110.0) is None

    retry_after = limiter.check("login:1.2.3.4", limit=2, window_seconds=60, now=120.0)
    assert retry_after == 40

    # A different key has its own bucket.
    assert limiter.check("login:5.6.7.8", limit=2, window_seconds=60, now=120.0) is None

    # Once the oldest hit leaves the window, requests are allowed again.
    assert limiter.check("login:1.2.3.4", limit=2, window_seconds=60, now=161.0) is None
