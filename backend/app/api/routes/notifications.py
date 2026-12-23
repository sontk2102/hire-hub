"""Notification inbox REST + WebSocket routes.

REST is the source of truth; the WebSocket only pushes events for
rows already committed (see app/services/notification_service.py).
Every authenticated role may use its own inbox — candidate,
company and admin alike — but only ever its own: another user's
notification id (admins included) is a plain 404.
"""

import asyncio
import json
from contextlib import contextmanager

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Response,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.rate_limit import notification_ws_ticket_rate_limit
from app.db.session import get_db
from app.models.user import User
from app.schemas.notification import (
    NotificationListResponse,
    NotificationReadAllResponse,
    NotificationResponse,
    NotificationUnreadCountResponse,
    NotificationWsTicketResponse,
)
from app.services import notification_service
from app.services.notification_realtime import (
    TICKET_TTL_SECONDS,
    notification_manager,
    notification_ws_tickets,
)
from app.services.notification_service import (
    NotificationNotFoundError,
)

router = APIRouter(tags=["notifications"])

AUTH_TIMEOUT_SECONDS = 5
IDLE_TIMEOUT_SECONDS = 75
MAX_WS_FRAME_CHARS = 16384


def _not_found(exc: Exception) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND, detail="Not found"
    )


# ---------------------------------------------------------------------- REST


@router.get("/notifications", response_model=NotificationListResponse)
def list_notifications(
    before_id: int | None = Query(default=None, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items, next_before_id, unread = (
        notification_service.list_notifications(
            db, current_user, before_id=before_id, limit=limit
        )
    )
    return NotificationListResponse(
        items=items,
        next_before_id=next_before_id,
        unread_count=unread,
    )


@router.get(
    "/notifications/unread-count",
    response_model=NotificationUnreadCountResponse,
)
def unread_count(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return NotificationUnreadCountResponse(
        unread_count=notification_service.unread_count(db, current_user.id)
    )


# Declared before /notifications/{id}/read so "read-all" is never
# parsed as a notification id.
@router.post(
    "/notifications/read-all",
    response_model=NotificationReadAllResponse,
)
async def read_all_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    updated, events = await run_in_threadpool(
        notification_service.mark_all_read, db, current_user
    )
    await notification_service.publish_events(events)
    return NotificationReadAllResponse(updated=updated, unread_count=0)


@router.post(
    "/notifications/{notification_id}/read",
    response_model=NotificationResponse,
)
async def read_notification(
    notification_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        result, events = await run_in_threadpool(
            notification_service.mark_read, db, current_user, notification_id
        )
    except NotificationNotFoundError as exc:
        raise _not_found(exc) from exc
    await notification_service.publish_events(events)
    return result


@router.delete(
    "/notifications/{notification_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_notification(
    notification_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        events = await run_in_threadpool(
            notification_service.delete_notification,
            db,
            current_user,
            notification_id,
        )
    except NotificationNotFoundError as exc:
        raise _not_found(exc) from exc
    await notification_service.publish_events(events)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/notifications/ws-ticket",
    response_model=NotificationWsTicketResponse,
)
def create_ws_ticket(
    current_user: User = Depends(get_current_user),
):
    """One-time, 60s ticket bound to this user, stored only as a
    hash and sent as the first WS message (never in a URL)."""
    notification_ws_ticket_rate_limit(current_user.id)
    return NotificationWsTicketResponse(
        ticket=notification_ws_tickets.issue(current_user.id),
        expires_in=TICKET_TTL_SECONDS,
    )


# ----------------------------------------------------------------- WebSocket


@contextmanager
def _ws_session(websocket: WebSocket):
    """Fresh DB session per WS operation (honours test overrides)."""
    factory = websocket.app.dependency_overrides.get(get_db, get_db)
    generator = factory()
    db = next(generator)
    try:
        yield db
    finally:
        generator.close()


def _load_identity(
    websocket: WebSocket, user_id: int
) -> tuple[int, str, int] | None:
    """(user_id, role, unread_count) or None if the account is
    gone/locked. Any role may hold a notification socket."""
    with _ws_session(websocket) as db:
        user = db.get(User, user_id)
        if user is None or not user.is_active:
            return None
        return (
            user.id,
            user.role.value,
            notification_service.unread_count(db, user.id),
        )


def _make_validator(websocket: WebSocket, user_id: int, role: str):
    """Per-event check: still exists, still active, same role."""

    def validator() -> bool:
        with _ws_session(websocket) as db:
            user = db.get(User, user_id)
            return (
                user is not None
                and user.is_active
                and user.role.value == role
            )

    return validator


async def _receive_event(websocket: WebSocket, timeout: float) -> dict:
    message = await asyncio.wait_for(websocket.receive(), timeout=timeout)
    if message["type"] == "websocket.disconnect":
        raise WebSocketDisconnect(code=message.get("code", 1000))
    text = message.get("text")
    if text is None or len(text) > MAX_WS_FRAME_CHARS:
        raise ValueError("Invalid frame")
    event = json.loads(text)
    if not isinstance(event, dict):
        raise ValueError("Invalid event")
    return event


@router.websocket("/ws/notifications")
async def notifications_websocket(websocket: WebSocket):
    await websocket.accept()
    entry = None
    try:
        try:
            auth_event = await _receive_event(
                websocket, AUTH_TIMEOUT_SECONDS
            )
        except (asyncio.TimeoutError, ValueError, json.JSONDecodeError):
            await websocket.close(code=4401)
            return
        ticket = auth_event.get("ticket")
        if auth_event.get("type") != "auth" or not isinstance(ticket, str):
            await websocket.close(code=4401)
            return
        user_id = notification_ws_tickets.consume(ticket)
        if user_id is None:
            await websocket.close(code=4401)
            return
        identity = await run_in_threadpool(
            _load_identity, websocket, user_id
        )
        if identity is None:
            await websocket.close(code=4403)
            return
        user_id, role, unread = identity
        validator = _make_validator(websocket, user_id, role)
        entry = await notification_manager.connect(
            user_id, role, websocket, validator
        )
        if entry is None:
            await websocket.close(code=4429)
            return
        await websocket.send_json(
            {"type": "ready", "unread_count": unread}
        )
        while True:
            try:
                event = await _receive_event(
                    websocket, IDLE_TIMEOUT_SECONDS
                )
            except asyncio.TimeoutError:
                await websocket.close(code=4408)
                return
            except (ValueError, json.JSONDecodeError):
                await websocket.send_json(
                    {
                        "type": "error",
                        "code": "invalid_event",
                        "message": "Invalid event",
                    }
                )
                continue
            # Re-check active/role on every client event too, so a
            # locked or re-roled account loses its socket promptly
            # (the frontend pings periodically).
            if not await run_in_threadpool(validator):
                await websocket.close(code=4403)
                return
            if event.get("type") == "ping":
                await websocket.send_json({"type": "pong"})
            else:
                await websocket.send_json(
                    {
                        "type": "error",
                        "code": "unknown_event",
                        "message": "Unknown event type",
                    }
                )
    except WebSocketDisconnect:
        pass
    finally:
        if entry is not None:
            await notification_manager.disconnect(entry)
