from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.models.application import ApplicationStatus
from app.models.job import JobStatus
from app.models.user import UserRole
from app.schemas.chat import MessageResponse


def _strip_reason(value: str | None) -> str | None:
    if value is None:
        return None
    return value.strip() or None


class AdminConversationViewRequest(BaseModel):
    """Reason travels in the POST body, never the URL/logs."""

    reason: str = Field(min_length=3, max_length=1000)
    before_id: int | None = Field(default=None, ge=1)
    limit: int = Field(default=50, ge=1, le=100)

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 3:
            raise ValueError("reason must be at least 3 characters")
        return value


class AdminDashboardResponse(BaseModel):
    total_users: int
    users_by_role: dict[str, int]
    locked_users: int
    total_companies: int
    total_jobs: int
    jobs_by_status: dict[str, int]
    total_applications: int
    applications_by_status: dict[str, int]
    total_conversations: int
    total_messages: int
    unread_messages: int
    recent_users: list["AdminUserResponse"]
    recent_jobs: list["AdminJobResponse"]
    recent_applications: list["AdminApplicationResponse"]
    recent_audit_logs: list["AdminAuditLogResponse"]


class AdminUserResponse(BaseModel):
    id: int
    email: str
    full_name: str
    role: UserRole
    is_active: bool
    company_name: str | None = None
    headline: str | None = None
    applications_count: int = 0
    jobs_count: int = 0
    messages_count: int = 0
    created_at: datetime
    updated_at: datetime


class AdminUserListResponse(BaseModel):
    items: list[AdminUserResponse]
    total: int
    page: int
    page_size: int


class AdminUserStatusUpdate(BaseModel):
    is_active: bool
    reason: str | None = Field(default=None, max_length=1000)

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, value: str | None) -> str | None:
        return _strip_reason(value)


class AdminJobResponse(BaseModel):
    id: int
    title: str
    location: str
    status: JobStatus
    company_id: int
    company_name: str
    owner_email: str
    applications_count: int = 0
    created_at: datetime
    updated_at: datetime


class AdminJobListResponse(BaseModel):
    items: list[AdminJobResponse]
    total: int
    page: int
    page_size: int


class AdminJobStatusUpdate(BaseModel):
    # Admins may close a job or reopen a closed one; they cannot move
    # a job back to draft (that stays the company's own workflow).
    status: JobStatus
    reason: str | None = Field(default=None, max_length=1000)

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, value: str | None) -> str | None:
        return _strip_reason(value)


class AdminApplicationResponse(BaseModel):
    id: int
    job_id: int
    job_title: str
    company_name: str
    candidate_id: int
    candidate_name: str
    candidate_email: str
    status: ApplicationStatus
    has_cv: bool
    conversation_id: int | None = None
    messages_count: int = 0
    created_at: datetime
    updated_at: datetime


class AdminApplicationListResponse(BaseModel):
    items: list[AdminApplicationResponse]
    total: int
    page: int
    page_size: int


class AdminConversationResponse(BaseModel):
    """Moderation metadata only — never message bodies or previews.

    Reading actual content goes through the separate, audited
    moderation endpoint with a mandatory reason.
    """

    id: int
    application_id: int
    job_id: int
    job_title: str
    company_name: str
    candidate_id: int
    candidate_name: str
    candidate_email: str
    company_user_id: int
    company_user_email: str
    application_status: ApplicationStatus
    messages_count: int
    unread_count: int
    last_message_at: datetime | None = None
    created_at: datetime


class AdminConversationListResponse(BaseModel):
    items: list[AdminConversationResponse]
    total: int
    page: int
    page_size: int


class AdminConversationMessagesResponse(BaseModel):
    conversation: AdminConversationResponse
    items: list[MessageResponse]
    has_more: bool
    next_before_id: int | None = None


class AdminAuditLogResponse(BaseModel):
    id: int
    admin_id: int | None
    admin_email: str
    action: str
    target_type: str
    target_id: int
    reason: str | None = None
    details: dict | None = None
    created_at: datetime


class AdminAuditLogListResponse(BaseModel):
    items: list[AdminAuditLogResponse]
    total: int
    page: int
    page_size: int
