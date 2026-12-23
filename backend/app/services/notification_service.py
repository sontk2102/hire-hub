"""Notification inbox + event creation for HireHub.

Transaction contract (the important part):

- ``create_notification`` / ``upsert_chat_notification`` only add
  or update rows inside the caller's transaction. They never
  commit and never publish. The originating action (apply, status
  change, chat send, withdraw, admin action) therefore commits
  its own row and the notification atomically: a rollback leaves
  no notification behind.
- After that commit, the caller materialises publish events with
  ``materialize_events`` (fresh unread count + serialised row)
  and the route awaits ``publish_events``. Publishing can never
  happen for a rolled-back action, and a publish failure never
  fails an already-committed request — the inbox row is durable
  and the client refetches over REST on reconnect.

Ownership: every inbox operation is scoped to the recipient.
Another user — including an admin using the normal API — gets the
same "not found" as a missing id, so notification ids cannot be
enumerated. Guests are rejected earlier by the auth dependency.
"""

import logging
import re
from dataclasses import dataclass
from typing import Any

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session

from app.models.notification import Notification, NotificationType
from app.models.user import User, utcnow
from app.schemas.notification import NotificationResponse
from app.services.notification_realtime import notification_manager

logger = logging.getLogger(__name__)

MAX_TITLE_LENGTH = 255
MAX_BODY_LENGTH = 2000
MAX_LINK_LENGTH = 500
MAX_METADATA_KEYS = 20
MAX_METADATA_STRING = 500
CHAT_PREVIEW_LENGTH = 240

# Metadata keys that must never be stored, even if a future caller
# passes them by mistake. Admin moderation reasons in particular
# stay in the audit log only.
_FORBIDDEN_METADATA_KEYS = frozenset(
    {
        "reason",
        "admin_reason",
        "email",
        "password",
        "password_hash",
        "token",
        "access_token",
        "secret",
    }
)
_METADATA_KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")


class NotificationNotFoundError(Exception):
    pass


@dataclass(frozen=True)
class PendingNotificationEvent:
    """A notification change waiting for its transaction to commit."""

    recipient_id: int
    kind: str  # notification_created | notification_updated | unread_count
    notification_id: int | None = None


@dataclass(frozen=True)
class NotificationPublishEvent:
    recipient_id: int
    payload: dict


def _sanitize_metadata(metadata: dict | None) -> dict[str, Any]:
    """Keep only small, flat, JSON-safe values.

    Callers pass known snapshot fields (job title, names, status,
    counts); this is defence in depth so a stray email/reason or a
    huge/nested value can never land in the inbox payload.
    """
    if not metadata:
        return {}
    cleaned: dict[str, Any] = {}
    for key, value in list(metadata.items())[:MAX_METADATA_KEYS]:
        if not isinstance(key, str) or not _METADATA_KEY_RE.match(key):
            continue
        if key in _FORBIDDEN_METADATA_KEYS:
            continue
        if value is None or isinstance(value, bool):
            cleaned[key] = value
        elif isinstance(value, int):
            cleaned[key] = value
        elif isinstance(value, float):
            cleaned[key] = value
        elif isinstance(value, str):
            cleaned[key] = value[:MAX_METADATA_STRING]
        # Nested dicts/lists/objects are dropped, not serialised.
    return cleaned


def _validate_link(link: str | None) -> str | None:
    if link is None:
        return None
    if (
        len(link) > MAX_LINK_LENGTH
        or not link.startswith("/")
        or link.startswith("//")
        or "\\" in link
        or any(ord(char) < 0x20 or ord(char) == 0x7F for char in link)
        or "://" in link
    ):
        raise ValueError(f"Notification link must be internal: {link!r}")
    return link


def _validate_text(value: str, *, field: str, max_length: int) -> str:
    value = (value or "").strip()
    if not value:
        raise ValueError(f"Notification {field} must not be empty")
    return value[:max_length]


def to_response(notification: Notification) -> NotificationResponse:
    return NotificationResponse(
        id=notification.id,
        type=notification.type.value,
        title=notification.title,
        body=notification.body,
        link=notification.link,
        actor_id=notification.actor_id,
        application_id=notification.application_id,
        job_id=notification.job_id,
        conversation_id=notification.conversation_id,
        metadata=dict(notification.metadata_json or {}),
        read_at=notification.read_at,
        created_at=notification.created_at,
        updated_at=notification.updated_at,
    )


def unread_count(db: Session, user_id: int) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(
                Notification.recipient_id == user_id,
                Notification.read_at.is_(None),
                Notification.deleted_at.is_(None),
            )
        )
        or 0
    )


def create_notification(
    db: Session,
    *,
    recipient_id: int,
    actor_id: int | None,
    type: NotificationType,
    title: str,
    body: str,
    link: str | None = None,
    application_id: int | None = None,
    job_id: int | None = None,
    conversation_id: int | None = None,
    metadata: dict | None = None,
    dedupe_key: str | None = None,
    aggregation_key: str | None = None,
) -> tuple[Notification | None, bool]:
    """Insert one notification in the caller's transaction.

    Returns ``(notification, created)``. ``(None, False)`` means
    "do not notify" (self-notification). An existing ``dedupe_key``
    returns the stored row with ``created=False`` — including when
    the recipient already read/deleted it, so retries never
    resurrect dismissed notifications. Does not commit.
    """
    if actor_id is not None and actor_id == recipient_id:
        return None, False
    if dedupe_key:
        existing = db.scalar(
            select(Notification).where(
                Notification.dedupe_key == dedupe_key
            )
        )
        if existing is not None:
            return existing, False
    now = utcnow()
    notification = Notification(
        recipient_id=recipient_id,
        actor_id=actor_id,
        type=type,
        title=_validate_text(
            title, field="title", max_length=MAX_TITLE_LENGTH
        ),
        body=_validate_text(body, field="body", max_length=MAX_BODY_LENGTH),
        link=_validate_link(link),
        application_id=application_id,
        job_id=job_id,
        conversation_id=conversation_id,
        metadata_json=_sanitize_metadata(metadata),
        dedupe_key=dedupe_key,
        aggregation_key=aggregation_key,
        activity_at=now,
        created_at=now,
        updated_at=now,
    )
    db.add(notification)
    # Flush (not commit) so the caller can reference the id and so
    # a unique-key race surfaces inside the originating transaction,
    # which then rolls back as a whole.
    db.flush()
    return notification, True


def chat_aggregation_key(conversation_id: int, recipient_id: int) -> str:
    return f"chat:{conversation_id}:recipient:{recipient_id}"


def upsert_chat_notification(
    db: Session,
    *,
    recipient_id: int,
    actor_id: int,
    actor_name: str,
    preview: str,
    conversation_id: int,
    application_id: int | None,
    job_id: int | None,
    job_title: str | None,
    latest_message_id: int,
) -> tuple[Notification | None, bool]:
    """One unread chat notification per (conversation, recipient).

    While it stays unread, further messages update its preview,
    ``message_count`` metadata and ``updated_at`` in place instead
    of stacking rows. Reading/deleting it (or marking the chat
    read) clears the aggregation key, so the next message creates
    a fresh row. Returns ``(notification, created)``; does not
    commit. Callers must not call this for a ``client_message_id``
    retry or while the recipient is present in the chat room.
    """
    if actor_id == recipient_id:
        return None, False
    aggregation_key = chat_aggregation_key(conversation_id, recipient_id)
    preview = " ".join((preview or "").split())[:CHAT_PREVIEW_LENGTH]
    existing = db.scalar(
        select(Notification).where(
            Notification.aggregation_key == aggregation_key,
            Notification.recipient_id == recipient_id,
            Notification.read_at.is_(None),
            Notification.deleted_at.is_(None),
        )
    )
    now = utcnow()
    if existing is not None:
        metadata = dict(existing.metadata_json or {})
        count = int(metadata.get("message_count") or 1) + 1
        metadata.update(
            {
                "message_count": count,
                "preview": preview,
                "latest_message_id": latest_message_id,
                "sender_name": actor_name,
                "job_title": job_title,
            }
        )
        existing.actor_id = actor_id
        existing.title = (
            f"{count} tin nhắn mới từ {actor_name}"
            if count > 1
            else f"Tin nhắn mới từ {actor_name}"
        )[:MAX_TITLE_LENGTH]
        existing.body = preview or "Bạn có tin nhắn mới."
        existing.link = f"/messages/{conversation_id}"
        existing.application_id = application_id
        existing.job_id = job_id
        existing.conversation_id = conversation_id
        existing.metadata_json = _sanitize_metadata(metadata)
        existing.activity_at = now
        existing.updated_at = now
        db.flush()
        return existing, False
    return create_notification(
        db,
        recipient_id=recipient_id,
        actor_id=actor_id,
        type=NotificationType.CHAT_MESSAGE,
        title=f"Tin nhắn mới từ {actor_name}",
        body=preview or "Bạn có tin nhắn mới.",
        link=f"/messages/{conversation_id}",
        application_id=application_id,
        job_id=job_id,
        conversation_id=conversation_id,
        metadata={
            "message_count": 1,
            "preview": preview,
            "latest_message_id": latest_message_id,
            "sender_name": actor_name,
            "job_title": job_title,
        },
        aggregation_key=aggregation_key,
    )


def pending_event(
    notification: Notification | None, *, created: bool
) -> PendingNotificationEvent | None:
    if notification is None:
        return None
    return PendingNotificationEvent(
        recipient_id=notification.recipient_id,
        kind=(
            "notification_created" if created else "notification_updated"
        ),
        notification_id=notification.id,
    )


def materialize_events(
    db: Session, pending: list[PendingNotificationEvent]
) -> list[NotificationPublishEvent]:
    """Build publish payloads AFTER the originating commit.

    Reads the committed row and the recipient's fresh unread
    count. If the row was deleted in the meantime, only the
    unread count is pushed.
    """
    events: list[NotificationPublishEvent] = []
    for item in pending:
        count = unread_count(db, item.recipient_id)
        if item.kind == "unread_count" or item.notification_id is None:
            events.append(
                NotificationPublishEvent(
                    recipient_id=item.recipient_id,
                    payload={
                        "type": "unread_count",
                        "unread_count": count,
                    },
                )
            )
            continue
        notification = db.scalar(
            select(Notification).where(
                Notification.id == item.notification_id,
                Notification.recipient_id == item.recipient_id,
                Notification.deleted_at.is_(None),
            )
        )
        if notification is None:
            events.append(
                NotificationPublishEvent(
                    recipient_id=item.recipient_id,
                    payload={
                        "type": "unread_count",
                        "unread_count": count,
                    },
                )
            )
            continue
        events.append(
            NotificationPublishEvent(
                recipient_id=item.recipient_id,
                payload={
                    "type": item.kind,
                    "notification": to_response(notification).model_dump(
                        mode="json"
                    ),
                    "unread_count": count,
                },
            )
        )
    return events


async def publish_events(
    events: list[NotificationPublishEvent],
) -> None:
    """Push committed events to the recipient's sockets.

    Best-effort by design: the durable inbox row already exists,
    so a socket failure must not fail the originating request.
    """
    for event in events:
        try:
            await notification_manager.send_to_user(
                event.recipient_id, event.payload
            )
        except Exception:  # pragma: no cover - defensive
            logger.exception("Failed to publish notification event")


# ---------------------------------------------------------------------- inbox


def list_notifications(
    db: Session,
    user: User,
    *,
    before_id: int | None = None,
    limit: int = 20,
) -> tuple[list[NotificationResponse], int | None, int]:
    """Newest activity first, cursor-paged by ``before_id``.

    Ordering is ``(activity_at, id)`` descending so an aggregated
    chat notification resurfaces when a new message updates it,
    while merely reading a row does not reorder the inbox.
    The cursor resolves ``before_id`` to that row's activity
    position; an id that is not the caller's own falls back to a
    plain id comparison and reveals nothing.
    """
    query = select(Notification).where(
        Notification.recipient_id == user.id,
        Notification.deleted_at.is_(None),
    )
    if before_id is not None:
        anchor = db.scalar(
            select(Notification).where(
                Notification.id == before_id,
                Notification.recipient_id == user.id,
            )
        )
        if anchor is not None:
            query = query.where(
                or_(
                    Notification.activity_at < anchor.activity_at,
                    and_(
                        Notification.activity_at == anchor.activity_at,
                        Notification.id < before_id,
                    ),
                )
            )
        else:
            query = query.where(Notification.id < before_id)
    rows = list(
        db.scalars(
            query.order_by(
                Notification.activity_at.desc(), Notification.id.desc()
            ).limit(limit + 1)
        )
    )
    has_more = len(rows) > limit
    rows = rows[:limit]
    next_before_id = rows[-1].id if has_more and rows else None
    return (
        [to_response(row) for row in rows],
        next_before_id,
        unread_count(db, user.id),
    )


def _get_own_notification(
    db: Session, user: User, notification_id: int
) -> Notification:
    notification = db.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.recipient_id == user.id,
            Notification.deleted_at.is_(None),
        )
    )
    if notification is None:
        # Other people's rows (admins included) look exactly like
        # missing ids.
        raise NotificationNotFoundError(notification_id)
    return notification


def mark_read(
    db: Session, user: User, notification_id: int
) -> tuple[NotificationResponse, list[NotificationPublishEvent]]:
    notification = _get_own_notification(db, user, notification_id)
    if notification.read_at is None:
        now = utcnow()
        notification.read_at = now
        # Free the chat aggregation slot: the next message in that
        # conversation creates a fresh notification.
        notification.aggregation_key = None
        notification.updated_at = now
        db.commit()
        db.refresh(notification)
    # Idempotent re-reads still sync the user's other tabs.
    events = materialize_events(
        db,
        [
            PendingNotificationEvent(
                recipient_id=user.id,
                kind="notification_updated",
                notification_id=notification.id,
            )
        ],
    )
    return to_response(notification), events


def mark_all_read(
    db: Session, user: User
) -> tuple[int, list[NotificationPublishEvent]]:
    now = utcnow()
    result = db.execute(
        update(Notification)
        .where(
            Notification.recipient_id == user.id,
            Notification.read_at.is_(None),
            Notification.deleted_at.is_(None),
        )
        .values(
            read_at=now, aggregation_key=None, updated_at=now
        )
    )
    db.commit()
    updated = result.rowcount or 0
    events = [
        NotificationPublishEvent(
            recipient_id=user.id,
            payload={"type": "unread_count", "unread_count": 0},
        )
    ]
    return updated, events


def delete_notification(
    db: Session, user: User, notification_id: int
) -> list[NotificationPublishEvent]:
    """Soft-delete for the recipient (see module docstring)."""
    notification = _get_own_notification(db, user, notification_id)
    now = utcnow()
    notification.deleted_at = now
    notification.aggregation_key = None
    notification.updated_at = now
    db.commit()
    return materialize_events(
        db,
        [
            PendingNotificationEvent(
                recipient_id=user.id, kind="unread_count"
            )
        ],
    )
