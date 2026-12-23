"""Simple in-memory rate limiting for auth and candidate write endpoints.

Sliding-window counters keyed by (endpoint, client IP). No extra
dependency and no external store, which is enough for the single-instance
demo deployment. Trade-offs to know before scaling out:

- Counters live in process memory: they reset on restart/redeploy and are
  NOT shared between instances. With more than one instance, move this to
  a shared store (e.g. Redis) or enforce limits at the reverse proxy.
- The client IP is ``request.client.host`` only. ``X-Forwarded-For`` is
  deliberately not read here: any client can forge that header, so
  trusting it blindly would let an attacker rotate fake IPs and bypass
  the limit. Behind a trusted proxy, configure the ASGI server's
  forwarded-header handling (uvicorn ``--forwarded-allow-ips``) so
  ``request.client`` reflects the real client; until then, users sharing
  one proxy/NAT IP also share one bucket, which is why the default
  thresholds are generous.
"""

import math
import threading
import time
from collections import deque

from fastapi import HTTPException, Request, status

from app.core.config import settings


class SlidingWindowRateLimiter:
    """Allow at most ``limit`` hits per key inside a rolling window."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(
        self, key: str, limit: int, window_seconds: float, now: float | None = None
    ) -> int | None:
        """Record a hit for ``key``.

        Returns ``None`` when the hit is allowed, or the number of seconds
        the caller should wait (Retry-After) when the limit is exceeded.
        Blocked hits are not recorded, so the window can drain while a
        client is being throttled.
        """
        if limit <= 0 or window_seconds <= 0:
            return None
        current = time.monotonic() if now is None else now
        cutoff = current - window_seconds
        with self._lock:
            # Opportunistic eviction so the key dict cannot grow
            # forever with one entry per IP/user ever seen.
            if len(self._hits) > 10000:
                stale = [
                    k
                    for k, v in self._hits.items()
                    if not v or v[-1] <= cutoff
                ]
                for k in stale:
                    del self._hits[k]
            hits = self._hits.setdefault(key, deque())
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if len(hits) >= limit:
                retry_after = hits[0] + window_seconds - current
                return max(1, math.ceil(retry_after))
            hits.append(current)
            return None

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


auth_rate_limiter = SlidingWindowRateLimiter()


def reset_auth_rate_limiter() -> None:
    """Clear all counters (used by tests to isolate cases)."""
    auth_rate_limiter.reset()


def _client_ip(request: Request) -> str:
    # See module docstring: never trust X-Forwarded-For here.
    return request.client.host if request.client else "unknown"


def _enforce(request: Request, endpoint: str, limit: int, window_seconds: int) -> None:
    retry_after = auth_rate_limiter.check(
        f"{endpoint}:{_client_ip(request)}", limit, window_seconds
    )
    if retry_after is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many attempts. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )


def login_rate_limit(request: Request) -> None:
    """FastAPI dependency: throttle POST /api/auth/login per client IP."""
    _enforce(
        request,
        "login",
        settings.login_rate_limit_attempts,
        settings.login_rate_limit_window_seconds,
    )


def register_rate_limit(request: Request) -> None:
    """FastAPI dependency: throttle POST /api/auth/register per client IP."""
    _enforce(
        request,
        "register",
        settings.register_rate_limit_attempts,
        settings.register_rate_limit_window_seconds,
    )


def _enforce_user(endpoint: str, user_id: int, limit: int, window_seconds: int) -> None:
    """Per-account bucket: fairer than IP for authenticated endpoints,
    where many real users can share one NAT/proxy address."""
    retry_after = auth_rate_limiter.check(
        f"{endpoint}:user:{user_id}", limit, window_seconds
    )
    if retry_after is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many attempts. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )


def apply_rate_limit(user_id: int) -> None:
    _enforce_user(
        "apply",
        user_id,
        settings.apply_rate_limit_attempts,
        settings.apply_rate_limit_window_seconds,
    )


def cv_upload_rate_limit(user_id: int) -> None:
    _enforce_user(
        "cv-upload",
        user_id,
        settings.cv_upload_rate_limit_attempts,
        settings.cv_upload_rate_limit_window_seconds,
    )


def check_message_rate_limit(user_id: int) -> int | None:
    """Chat send bucket shared by REST and WebSocket.

    Returns ``None`` when allowed, else Retry-After seconds. The
    WebSocket path cannot raise HTTPException, so callers decide how
    to surface the limit (REST: 429, WS: error event).
    """
    return auth_rate_limiter.check(
        f"chat-message:user:{user_id}",
        settings.chat_rate_limit_attempts,
        settings.chat_rate_limit_window_seconds,
    )


def ws_ticket_rate_limit(user_id: int) -> None:
    """Bound ticket minting (each ticket is stored until used)."""
    _enforce_user("ws-ticket", user_id, 60, 60)


def message_rate_limit(user_id: int) -> None:
    retry_after = check_message_rate_limit(user_id)
    if retry_after is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many messages. Please slow down.",
            headers={"Retry-After": str(retry_after)},
        )


def notification_ws_ticket_rate_limit(user_id: int) -> None:
    """Separate bucket from chat tickets so reconnecting both
    sockets at once cannot throttle either one."""
    _enforce_user("notification-ws-ticket", user_id, 60, 60)
