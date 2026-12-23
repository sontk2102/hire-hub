from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.rate_limit import login_rate_limit, register_rate_limit
from app.core.security import create_access_token
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserResponse
from app.services.auth_service import (
    EmailAlreadyRegisteredError,
    authenticate_user,
    register_user,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(register_rate_limit)],
)
def register(data: RegisterRequest, db: Session = Depends(get_db)) -> User:
    try:
        return register_user(db, data)
    except EmailAlreadyRegisteredError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered",
        )


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(login_rate_limit)],
)
def login(data: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    user = authenticate_user(db, data.email, data.password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        )
    token = create_access_token(subject=str(user.id), role=user.role.value)
    return TokenResponse(access_token=token)


@router.get("/me", response_model=UserResponse)
def read_current_user(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserResponse:
    # Include the RBAC summary so the frontend can render admin
    # menus/buttons. Authorization itself is re-checked from the
    # DB on every admin request, never trusted from this payload.
    from app.models.user import UserRole
    from app.services import rbac_service

    admin_roles: list[str] = []
    permissions: list[str] = []
    if current_user.role == UserRole.ADMIN:
        admin_roles = [
            role.slug
            for role in rbac_service.get_user_admin_roles(db, current_user)
        ]
        permissions = sorted(
            rbac_service.effective_permissions(db, current_user)
        )
    from app.services import billing_service

    premium = billing_service.premium_me(db, current_user)
    return UserResponse(
        id=current_user.id,
        email=current_user.email,
        full_name=current_user.full_name,
        role=current_user.role,
        is_active=current_user.is_active,
        is_super_admin=current_user.is_super_admin,
        admin_roles=admin_roles,
        permissions=permissions,
        is_premium=premium.is_premium,
        premium_plan_slug=premium.plan_slug,
        premium_expires_at=premium.expires_at,
        wallet_balance_vnd=premium.wallet_balance_vnd,
    )
