from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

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
    is_super_admin: bool = False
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


# --------------------------------------------------------------------- RBAC


class PermissionResponse(BaseModel):
    id: int
    code: str
    name: str
    description: str | None = None
    group: str


class AdminRoleSummary(BaseModel):
    id: int
    slug: str
    name: str
    is_system: bool


class AdminRoleResponse(BaseModel):
    id: int
    slug: str
    name: str
    description: str | None = None
    is_system: bool
    permissions: list[PermissionResponse]
    permission_codes: list[str]
    users_count: int = 0
    created_at: datetime
    updated_at: datetime


class AdminRoleCreate(BaseModel):
    slug: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    permission_codes: list[str] = Field(default_factory=list, max_length=100)

    @field_validator("name")
    @classmethod
    def name_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Name must not be empty")
        return value


class AdminRoleUpdate(BaseModel):
    slug: str | None = Field(default=None, min_length=2, max_length=64)
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    permission_codes: list[str] | None = Field(
        default=None, max_length=100
    )

    @field_validator("name")
    @classmethod
    def name_must_not_be_blank(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Name must not be empty")
        return value


class AdminAccountResponse(BaseModel):
    id: int
    email: str
    full_name: str
    is_active: bool
    is_super_admin: bool
    roles: list[AdminRoleSummary]
    permissions: list[str]
    created_at: datetime
    updated_at: datetime


class AdminAccountCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=255)
    # Temporary password set by the creating admin; hashed at rest,
    # never echoed back or audit-logged.
    password: str = Field(min_length=12, max_length=128)
    role_ids: list[int] = Field(default_factory=list, max_length=100)

    @field_validator("full_name")
    @classmethod
    def full_name_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Full name must not be empty")
        return value


class AdminRolesUpdate(BaseModel):
    role_ids: list[int] = Field(default_factory=list, max_length=100)


class AdminMePermissionsResponse(BaseModel):
    user_id: int
    email: str
    is_super_admin: bool
    roles: list[AdminRoleSummary]
    permissions: list[str]
