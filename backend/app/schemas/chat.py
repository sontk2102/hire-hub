from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.models.application import ApplicationStatus
from app.models.chat import MAX_MESSAGE_LENGTH


class MessageCreate(BaseModel):
    body: str = Field(min_length=1, max_length=MAX_MESSAGE_LENGTH)
    # Client-generated idempotency key (UUID from the frontend) so a
    # retry after a dropped connection does not duplicate the message.
    client_message_id: str | None = Field(default=None, max_length=64)

    @field_validator("body")
    @classmethod
    def strip_body(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Message must not be empty")
        return value

    @field_validator("client_message_id")
    @classmethod
    def strip_client_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None


class MarkReadRequest(BaseModel):
    up_to_message_id: int | None = Field(default=None, ge=1)


class ParticipantSummary(BaseModel):
    id: int
    full_name: str
    role: str
    # Company display name when the participant is the company side.
    company_name: str | None = None


class MessageResponse(BaseModel):
    id: int
    conversation_id: int
    sender_id: int
    body: str
    client_message_id: str | None = None
    read_at: datetime | None = None
    created_at: datetime


class ConversationResponse(BaseModel):
    id: int
    application_id: int
    job_id: int
    job_title: str
    company_name: str
    application_status: ApplicationStatus
    # False once the application reaches a terminal status
    # (offer/rejected): history stays readable, sending is closed.
    can_send: bool
    candidate: ParticipantSummary
    company_user: ParticipantSummary
    other_participant: ParticipantSummary
    unread_count: int
    last_message: MessageResponse | None = None
    last_message_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ConversationListResponse(BaseModel):
    items: list[ConversationResponse]
    total: int
    page: int
    page_size: int


class MessageListResponse(BaseModel):
    items: list[MessageResponse]
    has_more: bool
    # Pass as ``before_id`` to load the next older page.
    next_before_id: int | None = None


class UnreadCountResponse(BaseModel):
    unread_count: int
    conversations_with_unread: int


class WsTicketResponse(BaseModel):
    ticket: str
    expires_in_seconds: int
