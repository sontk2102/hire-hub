from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.profile import CandidateProfile, Company
from app.models.user import User
from app.schemas.profile import CandidateProfileUpdate, CompanyProfileUpdate


def get_candidate_profile(db: Session, user: User) -> CandidateProfile | None:
    """Lookup only — safe for read paths (GET must not write)."""
    return db.scalar(
        select(CandidateProfile).where(CandidateProfile.user_id == user.id)
    )


def get_or_create_candidate_profile(db: Session, user: User) -> CandidateProfile:
    profile = get_candidate_profile(db, user)
    if profile is None:
        # Users registered before profiles existed get one lazily.
        # Two concurrent first requests can both see "missing" and race
        # to insert; the unique user_id constraint picks one winner and
        # the loser re-reads instead of returning a 500.
        profile = CandidateProfile(user_id=user.id)
        db.add(profile)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            profile = get_candidate_profile(db, user)
            if profile is None:  # pragma: no cover - winner must exist
                raise
            return profile
        db.refresh(profile)
    return profile


def update_candidate_profile(
    db: Session, user: User, data: CandidateProfileUpdate
) -> CandidateProfile:
    profile = get_or_create_candidate_profile(db, user)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(profile, field, value.strip() if isinstance(value, str) else value)
    db.commit()
    db.refresh(profile)
    return profile


def get_company(db: Session, user: User) -> Company | None:
    """Lookup only — safe for read paths (GET must not write)."""
    return db.scalar(select(Company).where(Company.owner_id == user.id))


def get_or_create_company(db: Session, user: User) -> Company:
    company = get_company(db, user)
    if company is None:
        # Same concurrent-first-request race as candidate profiles:
        # unique owner_id decides, the loser re-reads the winner's row.
        company = Company(owner_id=user.id, name=user.full_name)
        db.add(company)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            company = get_company(db, user)
            if company is None:  # pragma: no cover - winner must exist
                raise
            return company
        db.refresh(company)
    return company


def update_company_profile(
    db: Session, user: User, data: CompanyProfileUpdate
) -> Company:
    company = get_or_create_company(db, user)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(company, field, value.strip() if isinstance(value, str) else value)
    db.commit()
    db.refresh(company)
    return company
