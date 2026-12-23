from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class NotificationResponse(BaseModel):
    id: int
    type: str
    title: str
    body: str
    link: str | None = None
    actor_id: int | None = None
    application_id: int | None = None
    job_id: int | None = None
    conversation_id: int | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    read_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class NotificationListResponse(BaseModel):
    items: list[NotificationResponse]
    next_before_id: int | None = None
    unread_count: int


class NotificationUnreadCountResponse(BaseModel):
    unread_count: int


class NotificationReadAllResponse(BaseModel):
    updated: int
    unread_count: int = 0


class NotificationWsTicketResponse(BaseModel):
    ticket: str
    # Contract name is expires_in (seconds), unlike the older chat
    # ticket endpoint which uses expires_in_seconds.
    expires_in: int
