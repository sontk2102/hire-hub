from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.db.session import get_db
from app.models.job import ExperienceLevel, JobStatus, JobType
from app.models.user import User, UserRole
from app.schemas.job import (
    JobCreate,
    JobListResponse,
    JobResponse,
    JobUpdate,
    SkillResponse,
)
from app.services import job_service
from app.services.job_service import (
    JobNotFoundError,
    JobOwnershipError,
    JobValidationError,
)

router = APIRouter(tags=["jobs"])

company_only = require_role(UserRole.COMPANY)


def _raise_for_job_error(exc: Exception) -> None:
    if isinstance(exc, JobNotFoundError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Job not found"
        ) from exc
    if isinstance(exc, JobOwnershipError):
        # Same anti-enumeration rule as applications: another company's
        # job looks exactly like a missing job (404). Wrong role is
        # still 403 from require_role.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Job not found"
        ) from exc
    if isinstance(exc, JobValidationError):
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc
    raise exc


@router.get("/jobs", response_model=JobListResponse)
def list_jobs(
    search: str | None = None,
    location: str | None = None,
    job_type: JobType | None = None,
    experience_level: ExperienceLevel | None = None,
    skill: str | None = None,
    salary_min: int | None = Query(default=None, ge=0),
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=10, ge=1, le=100),
    db: Session = Depends(get_db),
):
    items, total = job_service.list_public_jobs(
        db,
        search=search,
        location=location,
        job_type=job_type,
        experience_level=experience_level,
        skill=skill,
        salary_min=salary_min,
        page=page,
        page_size=page_size,
    )
    return JobListResponse(
        items=items, total=total, page=page, page_size=page_size
    )


@router.get("/skills", response_model=list[SkillResponse])
def list_skills(db: Session = Depends(get_db)):
    return job_service.list_skills(db)


@router.get("/company/jobs", response_model=JobListResponse)
def list_my_jobs(
    status_filter: JobStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=10, ge=1, le=100),
    current_user: User = Depends(company_only),
    db: Session = Depends(get_db),
):
    items, total = job_service.list_company_jobs(
        db,
        current_user,
        status=status_filter,
        page=page,
        page_size=page_size,
    )
    return JobListResponse(
        items=items, total=total, page=page, page_size=page_size
    )


@router.get("/company/jobs/{job_id}", response_model=JobResponse)
def read_my_job(
    job_id: int,
    current_user: User = Depends(company_only),
    db: Session = Depends(get_db),
):
    try:
        return job_service.get_owned_job(db, current_user, job_id)
    except (JobNotFoundError, JobOwnershipError) as exc:
        _raise_for_job_error(exc)


@router.post(
    "/jobs", response_model=JobResponse, status_code=status.HTTP_201_CREATED
)
def create_job(
    data: JobCreate,
    current_user: User = Depends(company_only),
    db: Session = Depends(get_db),
):
    return job_service.create_job(db, current_user, data)


@router.get("/jobs/{job_id}", response_model=JobResponse)
def read_job(job_id: int, db: Session = Depends(get_db)):
    job = job_service.get_public_job(db, job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Job not found"
        )
    return job


@router.patch("/jobs/{job_id}", response_model=JobResponse)
def patch_job(
    job_id: int,
    data: JobUpdate,
    current_user: User = Depends(company_only),
    db: Session = Depends(get_db),
):
    try:
        return job_service.update_job(db, current_user, job_id, data)
    except (JobNotFoundError, JobOwnershipError, JobValidationError) as exc:
        _raise_for_job_error(exc)


@router.delete("/jobs/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_job(
    job_id: int,
    current_user: User = Depends(company_only),
    db: Session = Depends(get_db),
):
    try:
        job_service.delete_job(db, current_user, job_id)
    except (JobNotFoundError, JobOwnershipError) as exc:
        _raise_for_job_error(exc)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
