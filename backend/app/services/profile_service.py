from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.profile import CandidateProfile, Company
from app.models.user import User
from app.schemas.profile import CandidateProfileUpdate, CompanyProfileUpdate


def get_or_create_candidate_profile(db: Session, user: User) -> CandidateProfile:
    profile = db.scalar(
        select(CandidateProfile).where(CandidateProfile.user_id == user.id)
    )
    if profile is None:
        # Users registered before profiles existed get one lazily.
        profile = CandidateProfile(user_id=user.id)
        db.add(profile)
        db.commit()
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


def get_or_create_company(db: Session, user: User) -> Company:
    company = db.scalar(select(Company).where(Company.owner_id == user.id))
    if company is None:
        company = Company(owner_id=user.id, name=user.full_name)
        db.add(company)
        db.commit()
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
