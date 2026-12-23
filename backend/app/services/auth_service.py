from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.models.profile import CandidateProfile, Company
from app.models.user import User, UserRole
from app.schemas.auth import RegisterRequest


class EmailAlreadyRegisteredError(Exception):
    pass


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email.lower()))


def register_user(db: Session, data: RegisterRequest) -> User:
    if get_user_by_email(db, data.email):
        raise EmailAlreadyRegisteredError(data.email)

    user = User(
        email=data.email.lower(),
        password_hash=hash_password(data.password),
        full_name=data.full_name.strip(),
        role=data.role,
    )
    db.add(user)
    try:
        db.flush()  # assign user.id before creating the profile row
        if user.role == UserRole.COMPANY:
            db.add(Company(owner_id=user.id, name=user.full_name))
        else:
            db.add(CandidateProfile(user_id=user.id))
        db.commit()
    except IntegrityError as exc:
        # Concurrent registration with the same email: unique
        # constraint wins, report it as the usual 409, not a 500.
        db.rollback()
        raise EmailAlreadyRegisteredError(data.email) from exc
    db.refresh(user)
    return user


# Verified against when the account does not exist, so login timing
# does not reveal whether an email is registered.
_DUMMY_HASH = hash_password("hirehub-dummy-password-for-timing")


def authenticate_user(db: Session, email: str, password: str) -> User | None:
    user = get_user_by_email(db, email)
    if user is None or not user.is_active:
        verify_password(password, _DUMMY_HASH)
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user
