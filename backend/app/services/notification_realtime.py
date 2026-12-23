"""In-process notification WebSocket tickets + connection manager.

Same single-instance trade-off as chat realtime: tickets and
sockets live in process memory and reset on restart. Notifications
themselves are durable in PostgreSQL, so a reconnecting client
refetches the inbox/unread count over REST and loses nothing.

Auth mirrors chat: the client mints a one-time 60s ticket over
REST with its Bearer token and sends it as the first WebSocket
message, so no token ever appears in a URL. Only the ticket's
SHA-256 hash is stored.

Every server event re-validates the socket's user (still exists,
still active, role unchanged since auth) through a validator
closure supplied by the WebSocket route, which reads a fresh DB
session. A locked account or a role change therefore stops
delivery on the very next event instead of at some later ping.
"""

import asyncio
import hashlib
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Callable

from fastapi.concurrency import run_in_threadpool

TICKET_TTL_SECONDS = 60
MAX_SOCKETS_PER_USER = 10


@dataclass
class _Ticket:
    user_id: int
    expires_at: float


class NotificationWsTicketStore:
    def __init__(self) -> None:
        self._tickets: dict[str, _Ticket] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _hash(ticket: str) -> str:
        return hashlib.sha256(ticket.encode()).hexdigest()

    def issue(self, user_id: int) -> str:
        ticket = secrets.token_urlsafe(32)
        now = time.monotonic()
        with self._lock:
            expired = [
                key
                for key, value in self._tickets.items()
                if value.expires_at <= now
            ]
            for key in expired:
                del self._tickets[key]
            self._tickets[self._hash(ticket)] = _Ticket(
                user_id=user_id,
                expires_at=now + TICKET_TTL_SECONDS,
            )
        return ticket

    def consume(self, ticket: str) -> int | None:
        """Return the bound user_id, or None. One-time: a consumed,
        expired or unknown ticket can never be reused."""
        if not ticket or len(ticket) > 200:
            return None
        with self._lock:
            record = self._tickets.pop(self._hash(ticket), None)
        if record is None:
            return None
        if record.expires_at <= time.monotonic():
            return None
        return record.user_id

    def reset(self) -> None:
        with self._lock:
            self._tickets.clear()


notification_ws_tickets = NotificationWsTicketStore()


@dataclass(eq=False)
class _Socket:
    websocket: object
    user_id: int
    role: str
    # Fresh-DB check: user exists, is_active, role unchanged.
    validator: Callable[[], bool]


class NotificationConnectionManager:
    """user_id -> set of sockets (multi-tab/device)."""

    def __init__(self) -> None:
        self._sockets: dict[int, set[_Socket]] = {}
        self._lock = asyncio.Lock()

    async def connect(
        self,
        user_id: int,
        role: str,
        websocket,
        validator: Callable[[], bool],
    ) -> _Socket | None:
        async with self._lock:
            sockets = self._sockets.setdefault(user_id, set())
            if len(sockets) >= MAX_SOCKETS_PER_USER:
                return None
            entry = _Socket(
                websocket=websocket,
                user_id=user_id,
                role=role,
                validator=validator,
            )
            sockets.add(entry)
            return entry

    async def disconnect(self, entry: _Socket) -> None:
        async with self._lock:
            sockets = self._sockets.get(entry.user_id, set())
            sockets.discard(entry)
            if not sockets:
                self._sockets.pop(entry.user_id, None)

    async def disconnect_user(self, user_id: int, code: int = 4403) -> int:
        """Force-close every notification socket of a user (account
        locked), mirroring chat_manager.disconnect_user."""
        async with self._lock:
            targets = list(self._sockets.pop(user_id, set()))
        for entry in targets:
            try:
                await entry.websocket.close(code=code)
            except Exception:
                pass
        return len(targets)

    def is_online(self, user_id: int) -> bool:
        return bool(self._sockets.get(user_id))

    async def send_to_user(self, user_id: int, event: dict) -> int:
        """Deliver one event to every socket of the user.

        Active/role is re-checked per socket per event; a socket
        that fails validation is closed and dropped without
        receiving the event. Returns how many sockets got it.
        """
        targets = list(self._sockets.get(user_id, set()))
        if not targets:
            return 0

        async def _send(entry: _Socket) -> bool:
            try:
                still_ok = await run_in_threadpool(entry.validator)
            except Exception:
                still_ok = False
            if not still_ok:
                await self.disconnect(entry)
                try:
                    await entry.websocket.close(code=4403)
                except Exception:
                    pass
                return False
            try:
                await entry.websocket.send_json(event)
            except Exception:
                await self.disconnect(entry)
                return False
            return True

        results = await asyncio.gather(
            *(_send(entry) for entry in targets)
        )
        return sum(1 for delivered in results if delivered)

    def reset(self) -> None:
        # Test isolation only; production sockets are removed via
        # disconnect/disconnect_user.
        self._sockets.clear()


notification_manager = NotificationConnectionManager()
