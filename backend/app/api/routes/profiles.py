from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.db.session import get_db
from app.models.user import User, UserRole
from app.schemas.profile import (
    CandidateProfileResponse,
    CandidateProfileUpdate,
    CompanyProfileResponse,
    CompanyProfileUpdate,
)
from app.services.profile_service import (
    candidate_profile_response,
    get_or_create_candidate_profile,
    get_or_create_company,
    update_candidate_profile,
    update_company_profile,
)

router = APIRouter(tags=["profiles"])


@router.get("/candidate/profile", response_model=CandidateProfileResponse)
def read_candidate_profile(
    current_user: User = Depends(require_role(UserRole.CANDIDATE)),
    db: Session = Depends(get_db),
):
    return candidate_profile_response(db, get_or_create_candidate_profile(db, current_user))


@router.patch("/candidate/profile", response_model=CandidateProfileResponse)
def patch_candidate_profile(
    data: CandidateProfileUpdate,
    current_user: User = Depends(require_role(UserRole.CANDIDATE)),
    db: Session = Depends(get_db),
):
    return candidate_profile_response(db, update_candidate_profile(db, current_user, data))


@router.get("/company/profile", response_model=CompanyProfileResponse)
def read_company_profile(
    current_user: User = Depends(require_role(UserRole.COMPANY)),
    db: Session = Depends(get_db),
):
    return get_or_create_company(db, current_user)


@router.patch("/company/profile", response_model=CompanyProfileResponse)
def patch_company_profile(
    data: CompanyProfileUpdate,
    current_user: User = Depends(require_role(UserRole.COMPANY)),
    db: Session = Depends(get_db),
):
    return update_company_profile(db, current_user, data)
