from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_optional_user, require_role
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
from app.services import billing_service, job_service, notification_service
from app.services.billing_service import BillingError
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
    salary_max: int | None = Query(default=None, ge=0),
    posted_within: str | None = Query(default=None, pattern="^(24h|7d|30d)$"),
    company: str | None = Query(default=None, max_length=255),
    company_id: int | None = Query(default=None, ge=1),
    skills: str | None = Query(default=None, max_length=1000),
    skill_match: str = Query(default="any", pattern="^(any|all)$"),
    sort: str = Query(
        default="newest",
        pattern="^(newest|relevance|match|salary_desc|salary_asc)$",
    ),
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=10, ge=1, le=100),
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    skill_list = [v.strip() for v in (skills or "").split(",") if v.strip()]
    advanced = bool(
        salary_max is not None
        or posted_within
        or company
        or company_id
        or skill_list
        or skill_match == "all"
        or sort != "newest"
    )
    if advanced:
        # Advanced search is a Candidate Premium feature, enforced
        # here in the backend (402 premium_required), not just UI.
        if current_user is None:
            raise HTTPException(
                status_code=402,
                detail={
                    "code": "premium_required",
                    "message": "Tìm kiếm nâng cao dành cho Candidate Premium",
                    "upgrade_url": "/premium",
                },
            )
        try:
            billing_service.require_candidate_premium(db, current_user)
        except BillingError as exc:
            raise HTTPException(
                status_code=exc.status_code,
                detail={"code": exc.code, "message": str(exc), **exc.extra},
            ) from exc
    items, total = job_service.list_public_jobs(
        db,
        search=search,
        location=location,
        job_type=job_type,
        experience_level=experience_level,
        skill=skill,
        salary_min=salary_min,
        salary_max=salary_max,
        posted_within=posted_within,
        company=company,
        company_id=company_id,
        skills=skill_list,
        skill_match=skill_match,
        sort=sort,
        user=current_user,
        page=page,
        page_size=page_size,
    )
    return JobListResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/candidate/recommended-jobs", response_model=JobListResponse)
def recommended_jobs(
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=10, ge=1, le=100),
    current_user: User = Depends(require_role(UserRole.CANDIDATE)),
    db: Session = Depends(get_db),
):
    try:
        billing_service.require_candidate_premium(db, current_user)
    except BillingError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": str(exc), **exc.extra},
        ) from exc
    items, total = job_service.list_public_jobs(
        db, sort="relevance", user=current_user, page=page, page_size=page_size
    )
    return JobListResponse(items=items, total=total, page=page, page_size=page_size)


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
        items=job_service.enrich_jobs(db, items, current_user),
        total=total, page=page, page_size=page_size,
    )


@router.get("/company/jobs/{job_id}", response_model=JobResponse)
def read_my_job(
    job_id: int,
    current_user: User = Depends(company_only),
    db: Session = Depends(get_db),
):
    try:
        job = job_service.get_owned_job(db, current_user, job_id)
        return job_service.enrich_jobs(db, [job], current_user)[0]
    except (JobNotFoundError, JobOwnershipError) as exc:
        _raise_for_job_error(exc)


@router.post(
    "/jobs", response_model=JobResponse, status_code=status.HTTP_201_CREATED
)
async def create_job(
    data: JobCreate,
    current_user: User = Depends(company_only),
    db: Session = Depends(get_db),
):
    try:
        job, events = job_service.create_job(db, current_user, data)
    except BillingError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": str(exc), **exc.extra},
        ) from exc
    await notification_service.publish_events(events)
    return job


@router.get("/jobs/{job_id}", response_model=JobResponse)
def read_job(
    job_id: int,
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    job = job_service.get_public_job(db, job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Job not found"
        )
    return job_service.enrich_jobs(db, [job], current_user)[0]


@router.patch("/jobs/{job_id}", response_model=JobResponse)
async def patch_job(
    job_id: int,
    data: JobUpdate,
    current_user: User = Depends(company_only),
    db: Session = Depends(get_db),
):
    try:
        job, events = job_service.update_job(db, current_user, job_id, data)
    except BillingError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": str(exc), **exc.extra},
        ) from exc
    except (JobNotFoundError, JobOwnershipError, JobValidationError) as exc:
        _raise_for_job_error(exc)
    await notification_service.publish_events(events)
    return job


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


@router.post("/company/jobs/{job_id}/boost", response_model=JobResponse)
def boost_job(
    job_id: int,
    current_user: User = Depends(company_only),
    db: Session = Depends(get_db),
):
    try:
        job = job_service.get_owned_job(db, current_user, job_id)
        billing_service.boost_job(db, current_user, job)
    except BillingError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": str(exc), **exc.extra},
        ) from exc
    except (JobNotFoundError, JobOwnershipError) as exc:
        _raise_for_job_error(exc)
    return job_service.enrich_jobs(db, [job], current_user)[0]
