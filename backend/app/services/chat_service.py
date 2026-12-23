"""Application-bound chat: conversations, messages, unread state.

Rules enforced here (not in routes):
- A conversation belongs to exactly one application and its two
  participants: the candidate who applied and the company owner.
  Anyone else gets the same "not found" as a missing id, so
  conversation/application ids cannot be enumerated.
- Sending is open while the application is pending/reviewing/
  interview. Once it reaches a terminal status (offer/rejected)
  the conversation becomes read-only history (409 on send).
  Withdrawing deletes the application and cascades to the chat.
- Message bodies are plain text, trimmed, 1..2000 chars. The
  frontend renders them as text nodes, never raw HTML.
"""

from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, defer, joinedload

from app.core.rate_limit import check_message_rate_limit
from app.models.application import Application, ApplicationStatus
from app.models.chat import MAX_MESSAGE_LENGTH, Conversation, Message
from app.models.job import Job
from app.models.profile import Company
from app.models.user import User, UserRole, utcnow
from app.schemas.chat import (
    ConversationResponse,
    MessageResponse,
    ParticipantSummary,
)
from app.models.notification import Notification
from app.services import notification_service
from app.services.chat_realtime import chat_manager
from app.services.notification_service import (
    NotificationPublishEvent,
    PendingNotificationEvent,
)
from app.services.profile_service import get_company

SENDABLE_STATUSES = frozenset(
    {
        ApplicationStatus.PENDING,
        ApplicationStatus.REVIEWING,
        ApplicationStatus.INTERVIEW,
    }
)


class ChatNotFoundError(Exception):
    pass


class ChatOwnershipError(Exception):
    """Exists, but the caller is not a participant (mapped to 404)."""


class ChatStateError(Exception):
    """Terminal application status: history is read-only."""


class ChatValidationError(Exception):
    pass


class ChatRateLimitError(Exception):
    def __init__(self, retry_after: int):
        super().__init__("Too many messages. Please slow down.")
        self.retry_after = retry_after


def _conversation_query():
    return select(Conversation).options(
        joinedload(Conversation.application)
        .options(defer(Application.cv_data))
        .joinedload(Application.job)
        .joinedload(Job.company),
        joinedload(Conversation.candidate),
        joinedload(Conversation.company_user).joinedload(User.company),
    )


def _participant(user: User) -> ParticipantSummary:
    return ParticipantSummary(
        id=user.id,
        full_name=user.full_name,
        role=user.role.value,
        company_name=user.company.name if user.company else None,
    )


def _message_response(message: Message) -> MessageResponse:
    return MessageResponse(
        id=message.id,
        conversation_id=message.conversation_id,
        sender_id=message.sender_id,
        body=message.body,
        client_message_id=message.client_message_id,
        read_at=message.read_at,
        created_at=message.created_at,
    )


def _unread_counts(
    db: Session, conversation_ids: list[int], user_id: int
) -> dict[int, int]:
    if not conversation_ids:
        return {}
    rows = db.execute(
        select(Message.conversation_id, func.count(Message.id))
        .where(
            Message.conversation_id.in_(conversation_ids),
            Message.sender_id != user_id,
            Message.read_at.is_(None),
        )
        .group_by(Message.conversation_id)
    ).all()
    return {conversation_id: count for conversation_id, count in rows}


def _last_messages(
    db: Session, conversation_ids: list[int]
) -> dict[int, Message]:
    if not conversation_ids:
        return {}
    latest_ids = (
        select(func.max(Message.id))
        .where(Message.conversation_id.in_(conversation_ids))
        .group_by(Message.conversation_id)
    )
    messages = db.scalars(
        select(Message).where(Message.id.in_(latest_ids))
    ).all()
    return {message.conversation_id: message for message in messages}


def _to_response(
    conversation: Conversation,
    user: User,
    *,
    unread_count: int,
    last_message: Message | None,
) -> ConversationResponse:
    application = conversation.application
    job = application.job
    other = (
        conversation.company_user
        if user.id == conversation.candidate_id
        else conversation.candidate
    )
    return ConversationResponse(
        id=conversation.id,
        application_id=conversation.application_id,
        job_id=job.id,
        job_title=job.title,
        company_name=job.company.name,
        application_status=application.status,
        can_send=application.status in SENDABLE_STATUSES,
        candidate=_participant(conversation.candidate),
        company_user=_participant(conversation.company_user),
        other_participant=_participant(other),
        unread_count=unread_count,
        last_message=(
            _message_response(last_message) if last_message else None
        ),
        last_message_at=conversation.last_message_at,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
    )


def conversation_response(
    db: Session, conversation: Conversation, user: User
) -> ConversationResponse:
    unread = _unread_counts(db, [conversation.id], user.id)
    last = _last_messages(db, [conversation.id])
    return _to_response(
        conversation,
        user,
        unread_count=unread.get(conversation.id, 0),
        last_message=last.get(conversation.id),
    )


def _assert_application_participant(
    db: Session, user: User, application: Application
) -> None:
    if user.role == UserRole.CANDIDATE:
        if application.candidate_id != user.id:
            raise ChatOwnershipError(application.id)
        return
    if user.role == UserRole.COMPANY:
        company = get_company(db, user)
        if company is None or application.job.company_id != company.id:
            raise ChatOwnershipError(application.id)
        return
    # Admins use the separate audited moderation endpoints, never
    # the participant chat API.
    raise ChatOwnershipError(application.id)


def get_or_create_conversation(
    db: Session, user: User, application_id: int
) -> ConversationResponse:
    """Idempotent: opening chat for an application always returns
    the same single conversation."""
    application = db.scalar(
        select(Application)
        .options(
            defer(Application.cv_data),
            joinedload(Application.job).joinedload(Job.company),
        )
        .where(Application.id == application_id)
    )
    if application is None:
        raise ChatNotFoundError(application_id)
    _assert_application_participant(db, user, application)

    conversation = db.scalar(
        _conversation_query().where(
            Conversation.application_id == application_id
        )
    )
    if conversation is None:
        conversation = Conversation(
            application_id=application.id,
            candidate_id=application.candidate_id,
            company_user_id=application.job.company.owner_id,
        )
        db.add(conversation)
        try:
            db.commit()
        except IntegrityError:
            # Concurrent first-open from the other participant.
            db.rollback()
        conversation = db.scalar(
            _conversation_query().where(
                Conversation.application_id == application_id
            )
        )
        if conversation is None:  # application withdrawn mid-flight
            raise ChatNotFoundError(application_id)
    return conversation_response(db, conversation, user)


def get_conversation_for_user(
    db: Session, user: User, conversation_id: int
) -> Conversation:
    conversation = db.scalar(
        _conversation_query().where(Conversation.id == conversation_id)
    )
    if conversation is None:
        raise ChatNotFoundError(conversation_id)
    if not conversation.is_participant(user.id):
        raise ChatOwnershipError(conversation_id)
    return conversation


def list_conversations(
    db: Session,
    user: User,
    *,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[ConversationResponse], int]:
    query = _conversation_query().where(
        or_(
            Conversation.candidate_id == user.id,
            Conversation.company_user_id == user.id,
        )
    )
    if search:
        pattern = f"%{search.strip()}%"
        query = query.join(
            Application, Conversation.application_id == Application.id
        ).join(Job, Application.job_id == Job.id)
        query = query.where(
            or_(
                Job.title.ilike(pattern),
                Conversation.candidate.has(User.full_name.ilike(pattern)),
                Conversation.company_user.has(
                    User.full_name.ilike(pattern)
                ),
            )
        )
    total = db.scalar(
        select(func.count()).select_from(
            query.with_only_columns(Conversation.id).subquery()
        )
    )
    activity = func.coalesce(
        Conversation.last_message_at, Conversation.created_at
    )
    conversations = list(
        db.scalars(
            query.order_by(activity.desc(), Conversation.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).unique()
    )
    ids = [conversation.id for conversation in conversations]
    unread = _unread_counts(db, ids, user.id)
    last = _last_messages(db, ids)
    return (
        [
            _to_response(
                conversation,
                user,
                unread_count=unread.get(conversation.id, 0),
                last_message=last.get(conversation.id),
            )
            for conversation in conversations
        ],
        total or 0,
    )


def list_messages(
    db: Session,
    user: User,
    conversation_id: int,
    *,
    before_id: int | None = None,
    after_id: int | None = None,
    limit: int = 50,
) -> tuple[list[MessageResponse], bool, int | None]:
    """Cursor history. Default: newest ``limit`` messages, returned
    oldest-first for display. ``before_id`` pages older history;
    ``after_id`` returns everything newer (reconnect refetch)."""
    get_conversation_for_user(db, user, conversation_id)
    query = select(Message).where(
        Message.conversation_id == conversation_id
    )
    if after_id is not None:
        messages = list(
            db.scalars(
                query.where(Message.id > after_id)
                .order_by(Message.id.asc())
                .limit(limit + 1)
            )
        )
        has_more = len(messages) > limit
        messages = messages[:limit]
        return (
            [_message_response(message) for message in messages],
            has_more,
            None,
        )
    if before_id is not None:
        query = query.where(Message.id < before_id)
    messages = list(
        db.scalars(query.order_by(Message.id.desc()).limit(limit + 1))
    )
    has_more = len(messages) > limit
    messages = list(reversed(messages[:limit]))
    next_before_id = messages[0].id if has_more and messages else None
    return (
        [_message_response(message) for message in messages],
        has_more,
        next_before_id,
    )


def send_message(
    db: Session,
    user: User,
    conversation_id: int,
    body: str,
    client_message_id: str | None = None,
) -> tuple[MessageResponse, bool, list[NotificationPublishEvent]]:
    """Store a message. Returns (message, created, notification
    events to publish after commit); a retry with the same
    client_message_id returns the stored row with created=False,
    is not broadcast again, and does not create or update a
    notification."""
    if not isinstance(body, str):
        raise ChatValidationError("Message body must be text")
    if client_message_id is not None and not isinstance(
        client_message_id, str
    ):
        raise ChatValidationError("client_message_id must be text")
    conversation = get_conversation_for_user(db, user, conversation_id)
    # Lock the application row so a concurrent status change to a
    # terminal state (or withdrawal) cannot interleave with sending.
    application = db.scalar(
        select(Application)
        .where(Application.id == conversation.application_id)
        .with_for_update()
    )
    if application is None:
        raise ChatNotFoundError(conversation_id)

    body = body.strip()
    if not body:
        raise ChatValidationError("Message must not be empty")
    if len(body) > MAX_MESSAGE_LENGTH:
        raise ChatValidationError(
            f"Message must be at most {MAX_MESSAGE_LENGTH} characters"
        )
    client_message_id = (client_message_id or "").strip() or None
    if client_message_id and len(client_message_id) > 64:
        raise ChatValidationError("client_message_id is too long")

    if client_message_id:
        existing = db.scalar(
            select(Message).where(
                Message.conversation_id == conversation_id,
                Message.sender_id == user.id,
                Message.client_message_id == client_message_id,
            )
        )
        if existing is not None:
            if existing.body != body:
                raise ChatStateError(
                    "client_message_id was already used for a "
                    "different message"
                )
            return _message_response(existing), False, []

    if application.status not in SENDABLE_STATUSES:
        raise ChatStateError(
            "This application is closed, so the conversation is "
            "read-only"
        )

    retry_after = check_message_rate_limit(user.id)
    if retry_after is not None:
        raise ChatRateLimitError(retry_after)

    now = utcnow()
    message = Message(
        conversation_id=conversation_id,
        sender_id=user.id,
        body=body,
        client_message_id=client_message_id,
        created_at=now,
    )
    db.add(message)
    conversation.last_message_at = now
    conversation.updated_at = now
    pending: list[PendingNotificationEvent] = []
    try:
        db.flush()  # assign message.id inside the transaction
        recipient_id = conversation.other_participant_id(user.id)
        # No inbox noise for someone already looking at this
        # conversation: their chat socket receives the message
        # itself. Everyone else gets one aggregated unread
        # notification per conversation (see notification_service).
        if not chat_manager.is_online(conversation_id, recipient_id):
            if user.id == conversation.company_user_id:
                actor_name = (
                    conversation.company_user.company.name
                    if conversation.company_user.company
                    else user.full_name
                )
            else:
                actor_name = user.full_name
            notification, created = (
                notification_service.upsert_chat_notification(
                    db,
                    recipient_id=recipient_id,
                    actor_id=user.id,
                    actor_name=actor_name,
                    preview=body,
                    conversation_id=conversation_id,
                    application_id=conversation.application_id,
                    job_id=conversation.application.job_id,
                    job_title=conversation.application.job.title,
                    latest_message_id=message.id,
                )
            )
            event = notification_service.pending_event(
                notification, created=created
            )
            if event is not None:
                pending.append(event)
        db.commit()
    except IntegrityError:
        # Concurrent retry with the same client_message_id won.
        # Message and notification roll back together.
        db.rollback()
        if not client_message_id:
            raise
        existing = db.scalar(
            select(Message).where(
                Message.conversation_id == conversation_id,
                Message.sender_id == user.id,
                Message.client_message_id == client_message_id,
            )
        )
        if existing is not None:
            return _message_response(existing), False, []
        raise
    db.refresh(message)
    events = notification_service.materialize_events(db, pending)
    return _message_response(message), True, events


def mark_read(
    db: Session,
    user: User,
    conversation_id: int,
    up_to_message_id: int | None = None,
) -> tuple[int, object, int | None, list[NotificationPublishEvent]]:
    """Mark the other party's messages read. Returns
    (count, read_at, max_message_id, notification events) for the
    read-receipt event. The aggregated chat notification for this
    conversation is marked read in the same transaction, so the
    notification badge cannot outlive the chat unread state."""
    get_conversation_for_user(db, user, conversation_id)
    now = utcnow()
    conditions = [
        Message.conversation_id == conversation_id,
        Message.sender_id != user.id,
        Message.read_at.is_(None),
    ]
    if up_to_message_id is not None:
        conditions.append(Message.id <= up_to_message_id)
    max_id = db.scalar(select(func.max(Message.id)).where(*conditions))
    result = db.execute(
        update(Message).where(*conditions).values(read_at=now)
    )
    pending: list[PendingNotificationEvent] = []
    # A partial mark-read (up_to an older message) must not clear
    # the notification while newer messages are still unread.
    remaining_unread = db.scalar(
        select(func.count())
        .select_from(Message)
        .where(
            Message.conversation_id == conversation_id,
            Message.sender_id != user.id,
            Message.read_at.is_(None),
        )
    )
    notification = None
    if not remaining_unread:
        notification = db.scalar(
            select(Notification).where(
                Notification.aggregation_key
                == notification_service.chat_aggregation_key(
                    conversation_id, user.id
                ),
                Notification.recipient_id == user.id,
                Notification.read_at.is_(None),
                Notification.deleted_at.is_(None),
            )
        )
    if notification is not None:
        notification.read_at = now
        notification.aggregation_key = None
        notification.updated_at = now
        pending.append(
            PendingNotificationEvent(
                recipient_id=user.id,
                kind="notification_updated",
                notification_id=notification.id,
            )
        )
    db.commit()
    events = notification_service.materialize_events(db, pending)
    return result.rowcount or 0, now, max_id, events


def unread_count(db: Session, user: User) -> tuple[int, int]:
    rows = db.execute(
        select(Message.conversation_id, func.count(Message.id))
        .join(Conversation, Message.conversation_id == Conversation.id)
        .where(
            or_(
                Conversation.candidate_id == user.id,
                Conversation.company_user_id == user.id,
            ),
            Message.sender_id != user.id,
            Message.read_at.is_(None),
        )
        .group_by(Message.conversation_id)
    ).all()
    return sum(count for _id, count in rows), len(rows)


def conversation_id_for_application(
    db: Session, application_id: int
) -> int | None:
    return db.scalar(
        select(Conversation.id).where(
            Conversation.application_id == application_id
        )
    )
