from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models.user import UserRole


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=255)

    @field_validator("full_name")
    @classmethod
    def full_name_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Full name must not be empty")
        return value
    role: UserRole = UserRole.CANDIDATE

    @field_validator("role")
    @classmethod
    def role_must_not_be_admin(cls, value: UserRole) -> UserRole:
        # Public registration must never mint an admin, even though
        # UserRole now contains ADMIN for the admin area.
        if value == UserRole.ADMIN:
            raise ValueError("Admin accounts cannot be self-registered")
        return value


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    full_name: str
    role: UserRole
    is_active: bool
    # RBAC summary for admins (empty/false for candidate/company).
    # The backend re-checks permissions from the DB on every
    # request; this is only for rendering the UI.
    is_super_admin: bool = False
    admin_roles: list[str] = []
    permissions: list[str] = []
    is_premium: bool = False
    premium_plan_slug: str | None = None
    premium_expires_at: datetime | None = None
    wallet_balance_vnd: int = 0
