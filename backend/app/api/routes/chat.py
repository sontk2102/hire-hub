"""Chat REST + WebSocket routes.

REST is the source of truth for history/unread; the WebSocket only
pushes events for rows already committed to the database. Sending
works over both transports through the same service function, so
validation, rate limiting and idempotency cannot diverge.
"""

import asyncio
import json
import time
from contextlib import contextmanager

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.rate_limit import ws_ticket_rate_limit
from app.db.session import get_db
from app.models.user import User, UserRole
from app.schemas.chat import (
    ConversationListResponse,
    ConversationResponse,
    MarkReadRequest,
    MessageCreate,
    MessageListResponse,
    MessageResponse,
    UnreadCountResponse,
    WsTicketResponse,
)
from app.services import chat_service, notification_service
from app.services.chat_realtime import (
    TICKET_TTL_SECONDS,
    chat_manager,
    ws_tickets,
)
from app.services.chat_service import (
    ChatNotFoundError,
    ChatOwnershipError,
    ChatRateLimitError,
    ChatStateError,
    ChatValidationError,
)

router = APIRouter(tags=["chat"])

# Participants only. Admins use /api/admin/* moderation endpoints.
participant_only = require_roles(UserRole.CANDIDATE, UserRole.COMPANY)

AUTH_TIMEOUT_SECONDS = 5
IDLE_TIMEOUT_SECONDS = 75
MAX_WS_FRAME_CHARS = 16384


def _raise_for_error(exc: Exception) -> None:
    if isinstance(exc, (ChatNotFoundError, ChatOwnershipError)):
        # Non-participants see exactly what a missing id looks like.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Not found"
        ) from exc
    if isinstance(exc, ChatStateError):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    if isinstance(exc, ChatValidationError):
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if isinstance(exc, ChatRateLimitError):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
            headers={"Retry-After": str(exc.retry_after)},
        ) from exc
    raise exc


def _message_event(message: MessageResponse) -> dict:
    return {
        "type": "message_created",
        "message": message.model_dump(mode="json"),
    }


# ---------------------------------------------------------------------- REST


@router.post(
    "/applications/{application_id}/conversation",
    response_model=ConversationResponse,
)
def open_conversation(
    application_id: int,
    current_user: User = Depends(participant_only),
    db: Session = Depends(get_db),
):
    """Idempotently get/create the conversation for an application."""
    try:
        return chat_service.get_or_create_conversation(
            db, current_user, application_id
        )
    except (ChatNotFoundError, ChatOwnershipError) as exc:
        _raise_for_error(exc)


@router.get("/conversations", response_model=ConversationListResponse)
def list_conversations(
    search: str | None = Query(default=None, max_length=200),
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(participant_only),
    db: Session = Depends(get_db),
):
    items, total = chat_service.list_conversations(
        db, current_user, search=search, page=page, page_size=page_size
    )
    return ConversationListResponse(
        items=items, total=total, page=page, page_size=page_size
    )


@router.get(
    "/conversations/unread-count", response_model=UnreadCountResponse
)
def unread_count(
    current_user: User = Depends(participant_only),
    db: Session = Depends(get_db),
):
    unread, conversations = chat_service.unread_count(db, current_user)
    return UnreadCountResponse(
        unread_count=unread, conversations_with_unread=conversations
    )


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationResponse,
)
def read_conversation(
    conversation_id: int,
    current_user: User = Depends(participant_only),
    db: Session = Depends(get_db),
):
    try:
        conversation = chat_service.get_conversation_for_user(
            db, current_user, conversation_id
        )
    except (ChatNotFoundError, ChatOwnershipError) as exc:
        _raise_for_error(exc)
    return chat_service.conversation_response(db, conversation, current_user)


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=MessageListResponse,
)
def list_messages(
    conversation_id: int,
    before_id: int | None = Query(default=None, ge=1),
    after_id: int | None = Query(default=None, ge=1),
    limit: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(participant_only),
    db: Session = Depends(get_db),
):
    if before_id is not None and after_id is not None:
        raise HTTPException(
            status_code=422,
            detail="Use either before_id or after_id, not both",
        )
    try:
        items, has_more, next_before_id = chat_service.list_messages(
            db,
            current_user,
            conversation_id,
            before_id=before_id,
            after_id=after_id,
            limit=limit,
        )
    except (ChatNotFoundError, ChatOwnershipError) as exc:
        _raise_for_error(exc)
    return MessageListResponse(
        items=items, has_more=has_more, next_before_id=next_before_id
    )


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
)
async def send_message(
    conversation_id: int,
    data: MessageCreate,
    current_user: User = Depends(participant_only),
    db: Session = Depends(get_db),
):
    try:
        message, created, events = await run_in_threadpool(
            chat_service.send_message,
            db,
            current_user,
            conversation_id,
            data.body,
            data.client_message_id,
        )
    except (
        ChatNotFoundError,
        ChatOwnershipError,
        ChatStateError,
        ChatValidationError,
        ChatRateLimitError,
    ) as exc:
        _raise_for_error(exc)
    if created:
        await chat_manager.broadcast(
            conversation_id, _message_event(message)
        )
        await notification_service.publish_events(events)
    return message


@router.post("/conversations/{conversation_id}/read")
async def mark_read(
    conversation_id: int,
    data: MarkReadRequest,
    current_user: User = Depends(participant_only),
    db: Session = Depends(get_db),
):
    try:
        count, read_at, max_id, events = await run_in_threadpool(
            chat_service.mark_read,
            db,
            current_user,
            conversation_id,
            data.up_to_message_id,
        )
    except (ChatNotFoundError, ChatOwnershipError) as exc:
        _raise_for_error(exc)
    if count:
        await chat_manager.broadcast(
            conversation_id,
            {
                "type": "message_read",
                "conversation_id": conversation_id,
                "reader_id": current_user.id,
                "up_to_message_id": max_id,
                "read_at": read_at.isoformat() if read_at else None,
            },
            exclude_user_id=current_user.id,
        )
    await notification_service.publish_events(events)
    return {"marked_read": count}


@router.post(
    "/conversations/{conversation_id}/ws-ticket",
    response_model=WsTicketResponse,
)
def create_ws_ticket(
    conversation_id: int,
    current_user: User = Depends(participant_only),
    db: Session = Depends(get_db),
):
    """One-time, 60s ticket for the WebSocket handshake.

    The ticket is sent as the first WS message, so neither it nor
    the access token ever appears in a URL or access log.
    """
    try:
        chat_service.get_conversation_for_user(
            db, current_user, conversation_id
        )
    except (ChatNotFoundError, ChatOwnershipError) as exc:
        _raise_for_error(exc)
    ws_ticket_rate_limit(current_user.id)
    return WsTicketResponse(
        ticket=ws_tickets.issue(current_user.id, conversation_id),
        expires_in_seconds=TICKET_TTL_SECONDS,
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


def _load_ws_identity(
    websocket: WebSocket, conversation_id: int, user_id: int
) -> tuple[User, object] | None:
    with _ws_session(websocket) as db:
        user = db.get(User, user_id)
        if user is None or not user.is_active:
            return None
        if user.role not in (UserRole.CANDIDATE, UserRole.COMPANY):
            return None
        try:
            conversation = chat_service.get_conversation_for_user(
                db, user, conversation_id
            )
        except (ChatNotFoundError, ChatOwnershipError):
            return None
        # Detach the values the handler needs after the session closes.
        db.expunge(user)
        info = {
            "other_user_id": conversation.other_participant_id(user.id),
            "application_status": conversation.application.status.value,
            "can_send": conversation.application.status
            in chat_service.SENDABLE_STATUSES,
        }
        return user, info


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


@router.websocket("/ws/conversations/{conversation_id}")
async def conversation_websocket(
    websocket: WebSocket, conversation_id: int
):
    await websocket.accept()
    user: User | None = None
    registered = False
    try:
        # First message must be the one-time ticket; no token in URL.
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
        user_id = ws_tickets.consume(ticket, conversation_id)
        if user_id is None:
            await websocket.close(code=4401)
            return
        identity = await run_in_threadpool(
            _load_ws_identity, websocket, conversation_id, user_id
        )
        if identity is None:
            # Locked account / no longer a participant: same close
            # code family, no detail leaked.
            await websocket.close(code=4403)
            return
        user, info = identity

        came_online = await chat_manager.connect(
            conversation_id, user.id, websocket
        )
        if came_online is None:
            await websocket.close(code=4429)
            return
        registered = True
        await websocket.send_json(
            {
                "type": "ready",
                "conversation_id": conversation_id,
                "user_id": user.id,
                "other_user_id": info["other_user_id"],
                "other_online": chat_manager.is_online(
                    conversation_id, info["other_user_id"]
                ),
                "application_status": info["application_status"],
                "can_send": info["can_send"],
            }
        )
        if came_online:
            await chat_manager.broadcast(
                conversation_id,
                {
                    "type": "presence",
                    "user_id": user.id,
                    "online": True,
                },
                exclude_socket=websocket,
            )

        last_typing_at = 0.0
        last_mark_read_at = 0.0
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

            event_type = event.get("type")
            if event_type in ("ping", "typing"):
                # Re-check identity so a locked/promoted account
                # loses its socket promptly (frontend pings 25s).
                with _ws_session(websocket) as db:
                    fresh = db.get(User, user.id)
                    still_ok = (
                        fresh is not None
                        and fresh.is_active
                        and fresh.role
                        in (UserRole.CANDIDATE, UserRole.COMPANY)
                    )
                if not still_ok:
                    await websocket.close(code=4403)
                    return
            if event_type == "ping":
                await websocket.send_json({"type": "pong"})
            elif event_type == "typing":
                now = time.monotonic()
                if now - last_typing_at < 0.8:
                    continue
                last_typing_at = now
                await chat_manager.broadcast(
                    conversation_id,
                    {
                        "type": "typing",
                        "user_id": user.id,
                        "is_typing": bool(event.get("is_typing")),
                    },
                    exclude_socket=websocket,
                )
            elif event_type == "send_message":
                client_message_id = event.get("client_message_id")
                if not isinstance(client_message_id, (str, type(None))):
                    client_message_id = None
                try:
                    with _ws_session(websocket) as db:
                        # Re-load the user so a mid-connection lock or
                        # role change takes effect on the next send.
                        fresh_user = db.get(User, user.id)
                        if (
                            fresh_user is None
                            or not fresh_user.is_active
                            or fresh_user.role
                            not in (UserRole.CANDIDATE, UserRole.COMPANY)
                        ):
                            await websocket.close(code=4403)
                            return
                        (
                            message,
                            created,
                            events,
                        ) = await run_in_threadpool(
                            chat_service.send_message,
                            db,
                            fresh_user,
                            conversation_id,
                            event.get("body"),
                            client_message_id,
                        )
                except ChatRateLimitError as exc:
                    await websocket.send_json(
                        {
                            "type": "error",
                            "code": "rate_limited",
                            "message": str(exc),
                            "retry_after": exc.retry_after,
                            "client_message_id": client_message_id,
                        }
                    )
                except (
                    ChatNotFoundError,
                    ChatOwnershipError,
                    ChatStateError,
                    ChatValidationError,
                ) as exc:
                    await websocket.send_json(
                        {
                            "type": "error",
                            "code": (
                                "not_found"
                                if isinstance(
                                    exc,
                                    (ChatNotFoundError, ChatOwnershipError),
                                )
                                else "rejected"
                            ),
                            "message": (
                                "Not found"
                                if isinstance(
                                    exc,
                                    (ChatNotFoundError, ChatOwnershipError),
                                )
                                else str(exc)
                            ),
                            "client_message_id": client_message_id,
                        }
                    )
                else:
                    if created:
                        await chat_manager.broadcast(
                            conversation_id, _message_event(message)
                        )
                        await notification_service.publish_events(
                            events
                        )
                    else:
                        await websocket.send_json(
                            {
                                "type": "message_ack",
                                "message": message.model_dump(mode="json"),
                            }
                        )
            elif event_type == "mark_read":
                now = time.monotonic()
                if now - last_mark_read_at < 0.5:
                    continue
                last_mark_read_at = now
                up_to = event.get("up_to_message_id")
                if not isinstance(up_to, (int, type(None))):
                    up_to = None
                try:
                    with _ws_session(websocket) as db:
                        fresh_user = db.get(User, user.id)
                        if (
                            fresh_user is None
                            or not fresh_user.is_active
                            or fresh_user.role
                            not in (UserRole.CANDIDATE, UserRole.COMPANY)
                        ):
                            await websocket.close(code=4403)
                            return
                        count, read_at, max_id, events = (
                            await run_in_threadpool(
                                chat_service.mark_read,
                                db,
                                fresh_user,
                                conversation_id,
                                up_to,
                            )
                        )
                except (ChatNotFoundError, ChatOwnershipError):
                    await websocket.send_json(
                        {
                            "type": "error",
                            "code": "not_found",
                            "message": "Not found",
                        }
                    )
                else:
                    await websocket.send_json(
                        {
                            "type": "read_ack",
                            "conversation_id": conversation_id,
                            "marked_read": count,
                        }
                    )
                    if count:
                        await chat_manager.broadcast(
                            conversation_id,
                            {
                                "type": "message_read",
                                "conversation_id": conversation_id,
                                "reader_id": user.id,
                                "up_to_message_id": max_id,
                                "read_at": (
                                    read_at.isoformat() if read_at else None
                                ),
                            },
                            exclude_user_id=user.id,
                        )
                    await notification_service.publish_events(events)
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
        if registered and user is not None:
            went_offline = await chat_manager.disconnect(
                conversation_id, user.id, websocket
            )
            if went_offline:
                await chat_manager.broadcast(
                    conversation_id,
                    {
                        "type": "presence",
                        "user_id": user.id,
                        "online": False,
                    },
                )
