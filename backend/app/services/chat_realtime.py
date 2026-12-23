"""In-process WebSocket connection manager + one-time WS tickets.

Single-instance by design (Render free runs one instance): sockets
and tickets live in process memory and reset on restart/redeploy.
Clients recover by reconnecting with a fresh ticket and refetching
history over REST, so a restart loses no stored messages. Scaling
to multiple instances would need a shared pub/sub (e.g. Redis) for
fan-out and a shared ticket store.

Auth: browsers cannot set an Authorization header on a WebSocket,
and putting the 30-minute access token in the URL would leak it
into proxy/server logs. Instead the client first calls
``POST /api/conversations/{id}/ws-ticket`` with its normal Bearer
token, then sends the returned one-time ticket (60s TTL, bound to
one user + one conversation, stored only as a SHA-256 hash) as the
first WebSocket message. Nothing secret ever appears in a URL.
"""

import asyncio
import hashlib
import secrets
import threading
import time
from dataclasses import dataclass

TICKET_TTL_SECONDS = 60
MAX_SOCKETS_PER_USER = 10


@dataclass
class _Ticket:
    user_id: int
    conversation_id: int
    expires_at: float


class WsTicketStore:
    def __init__(self) -> None:
        self._tickets: dict[str, _Ticket] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _hash(ticket: str) -> str:
        return hashlib.sha256(ticket.encode()).hexdigest()

    def issue(self, user_id: int, conversation_id: int) -> str:
        ticket = secrets.token_urlsafe(32)
        now = time.monotonic()
        with self._lock:
            # Opportunistic cleanup of expired tickets.
            expired = [
                key
                for key, value in self._tickets.items()
                if value.expires_at <= now
            ]
            for key in expired:
                del self._tickets[key]
            self._tickets[self._hash(ticket)] = _Ticket(
                user_id=user_id,
                conversation_id=conversation_id,
                expires_at=now + TICKET_TTL_SECONDS,
            )
        return ticket

    def consume(self, ticket: str, conversation_id: int) -> int | None:
        """Return the bound user_id, or None. Tickets are one-time:
        a consumed (or expired/mismatched) ticket can never be reused.
        """
        if not ticket or len(ticket) > 200:
            return None
        with self._lock:
            record = self._tickets.pop(self._hash(ticket), None)
        if record is None:
            return None
        if record.expires_at <= time.monotonic():
            return None
        if record.conversation_id != conversation_id:
            return None
        return record.user_id

    def reset(self) -> None:
        with self._lock:
            self._tickets.clear()


ws_tickets = WsTicketStore()


class ChatConnectionManager:
    """conversation_id -> user_id -> set of sockets (multi-tab)."""

    def __init__(self) -> None:
        self._rooms: dict[int, dict[int, set]] = {}
        self._lock = asyncio.Lock()

    async def connect(self, conversation_id: int, user_id: int, websocket) -> bool:
        """Register a socket. Returns True if this user just came
        online in the room (first tab/device)."""
        async with self._lock:
            total = sum(
                len(sockets)
                for room in self._rooms.values()
                for uid, sockets in room.items()
                if uid == user_id
            )
            if total >= MAX_SOCKETS_PER_USER:
                return None
            room = self._rooms.setdefault(conversation_id, {})
            sockets = room.setdefault(user_id, set())
            came_online = not sockets
            sockets.add(websocket)
            return came_online

    async def disconnect(
        self, conversation_id: int, user_id: int, websocket
    ) -> bool:
        """Remove a socket. Returns True if the user went fully
        offline in the room (last tab/device closed)."""
        async with self._lock:
            room = self._rooms.get(conversation_id)
            if not room:
                return False
            sockets = room.get(user_id, set())
            sockets.discard(websocket)
            went_offline = not sockets
            if went_offline:
                room.pop(user_id, None)
            if not room:
                self._rooms.pop(conversation_id, None)
            return went_offline

    async def disconnect_user(self, user_id: int, code: int = 4403) -> int:
        """Force-close every socket of a user (account locked / role
        changed) so they stop receiving realtime events immediately."""
        async with self._lock:
            targets = [
                (conversation_id, socket)
                for conversation_id, room in list(self._rooms.items())
                for socket in list(room.get(user_id, set()))
            ]
            for conversation_id, _socket in targets:
                room = self._rooms.get(conversation_id, {})
                room.pop(user_id, None)
                if not room:
                    self._rooms.pop(conversation_id, None)
        for conversation_id, socket in targets:
            try:
                await socket.close(code=code)
            except Exception:
                pass
            await self.broadcast(
                conversation_id,
                {"type": "presence", "user_id": user_id, "online": False},
            )
        return len(targets)

    def is_online(self, conversation_id: int, user_id: int) -> bool:
        return bool(self._rooms.get(conversation_id, {}).get(user_id))

    async def broadcast(
        self,
        conversation_id: int,
        event: dict,
        *,
        exclude_user_id: int | None = None,
        exclude_socket=None,
    ) -> None:
        room = self._rooms.get(conversation_id, {})
        targets = [
            (user_id, socket)
            for user_id, sockets in list(room.items())
            if user_id != exclude_user_id
            for socket in list(sockets)
            if socket is not exclude_socket
        ]
        if not targets:
            return

        async def _send(user_id: int, socket) -> None:
            try:
                await socket.send_json(event)
            except Exception:
                # Dead socket: drop it so it cannot slow down or
                # break delivery to everyone else.
                await self.disconnect(conversation_id, user_id, socket)

        await asyncio.gather(
            *(_send(user_id, socket) for user_id, socket in targets)
        )


chat_manager = ChatConnectionManager()
