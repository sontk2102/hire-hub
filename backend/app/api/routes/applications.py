from urllib.parse import quote

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.core.rate_limit import apply_rate_limit, cv_upload_rate_limit
from app.db.session import get_db
from app.models.application import ApplicationStatus
from app.models.user import User, UserRole
from app.schemas.application import (
    ApplicationCreate,
    ApplicationListResponse,
    ApplicationResponse,
    ApplicationStatusUpdate,
    CandidateDashboardResponse,
    CompanyDashboardResponse,
    CvMetadataResponse,
    SavedJobListResponse,
    SavedJobResponse,
)
from app.services import application_service
from app.services.application_service import (
    MAX_CV_SIZE_BYTES,
    CvDownload,
    ApplicationNotFoundError,
    ApplicationOwnershipError,
    ApplicationStateError,
    CvNotFoundError,
    CvTooLargeError,
    CvValidationError,
    DuplicateApplicationError,
)
from app.services import chat_service, notification_service
from app.services.chat_realtime import chat_manager
from app.services.job_service import JobNotFoundError, JobOwnershipError

router = APIRouter(tags=["applications"])

candidate_only = require_role(UserRole.CANDIDATE)
company_only = require_role(UserRole.COMPANY)


def _raise_for_error(exc: Exception) -> None:
    if isinstance(exc, (ApplicationNotFoundError, JobNotFoundError)):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Not found"
        ) from exc
    if isinstance(exc, (ApplicationOwnershipError, JobOwnershipError)):
        # Non-owner access looks exactly like a missing resource, so
        # sequential ids cannot be enumerated. (Wrong *role* is still
        # 403 from require_role; only ownership is hidden as 404.)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Not found"
        ) from exc
    if isinstance(exc, DuplicateApplicationError):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You have already applied to this job",
        ) from exc
    if isinstance(exc, ApplicationStateError):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    if isinstance(exc, CvNotFoundError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="CV not found"
        ) from exc
    if isinstance(exc, CvTooLargeError):
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    if isinstance(exc, CvValidationError):
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    raise exc


def _cv_download_response(cv: CvDownload) -> Response:
    # ASCII fallback + RFC 5987 filename* so Vietnamese filenames survive.
    ascii_name = cv.filename.encode("ascii", "ignore").decode() or "cv.pdf"
    if not ascii_name.lower().endswith(".pdf"):
        ascii_name = "cv.pdf"
    disposition = (
        f'attachment; filename="{ascii_name}"; '
        f"filename*=UTF-8''{quote(cv.filename)}"
    )
    return Response(
        content=cv.data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": disposition,
            "Content-Length": str(cv.size_bytes),
            "X-Content-Type-Options": "nosniff",
            # CVs are private documents: never let a shared/browser
            # cache keep a copy after logout or access changes.
            "Cache-Control": "private, no-store",
        },
    )


# --------------------------------------------------------------- applications


@router.post(
    "/jobs/{job_id}/applications",
    response_model=ApplicationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def apply_to_job(
    job_id: int,
    data: ApplicationCreate,
    current_user: User = Depends(candidate_only),
    db: Session = Depends(get_db),
):
    apply_rate_limit(current_user.id)
    try:
        result, events = await run_in_threadpool(
            application_service.apply_to_job,
            db,
            current_user,
            job_id,
            data,
        )
    except (
        ApplicationNotFoundError,
        DuplicateApplicationError,
        ApplicationStateError,  # e.g. application deadline has passed
    ) as exc:
        _raise_for_error(exc)
    # The service committed application + notification together;
    # realtime is pushed only now, never on rollback/duplicate.
    await notification_service.publish_events(events)
    return result


@router.get(
    "/candidate/applications", response_model=ApplicationListResponse
)
def list_my_applications(
    status_filter: ApplicationStatus | None = Query(
        default=None, alias="status"
    ),
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=10, ge=1, le=100),
    current_user: User = Depends(candidate_only),
    db: Session = Depends(get_db),
):
    items, total = application_service.list_candidate_applications(
        db,
        current_user,
        status=status_filter,
        page=page,
        page_size=page_size,
    )
    return ApplicationListResponse(
        items=items, total=total, page=page, page_size=page_size
    )


@router.delete(
    "/candidate/applications/{application_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def withdraw_application(
    application_id: int,
    current_user: User = Depends(candidate_only),
    db: Session = Depends(get_db),
):
    # Withdrawing cascades to the conversation; tell any open chat
    # sockets before they try to send into a deleted room.
    conversation_id = chat_service.conversation_id_for_application(
        db, application_id
    )
    try:
        events = await run_in_threadpool(
            application_service.withdraw_application,
            db,
            current_user,
            application_id,
        )
    except (
        ApplicationNotFoundError,
        ApplicationOwnershipError,
        ApplicationStateError,
    ) as exc:
        _raise_for_error(exc)
    await notification_service.publish_events(events)
    if conversation_id is not None:
        await chat_manager.broadcast(
            conversation_id,
            {
                "type": "conversation_deleted",
                "conversation_id": conversation_id,
            },
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/company/jobs/{job_id}/applications",
    response_model=ApplicationListResponse,
)
def list_job_applications(
    job_id: int,
    status_filter: ApplicationStatus | None = Query(
        default=None, alias="status"
    ),
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=10, ge=1, le=100),
    current_user: User = Depends(company_only),
    db: Session = Depends(get_db),
):
    try:
        items, total = application_service.list_job_applications(
            db,
            current_user,
            job_id,
            status=status_filter,
            page=page,
            page_size=page_size,
        )
    except (JobNotFoundError, JobOwnershipError) as exc:
        _raise_for_error(exc)
    return ApplicationListResponse(
        items=items, total=total, page=page, page_size=page_size
    )


@router.get(
    "/company/applications/{application_id}",
    response_model=ApplicationResponse,
)
def read_company_application(
    application_id: int,
    current_user: User = Depends(company_only),
    db: Session = Depends(get_db),
):
    try:
        return application_service.get_company_application(
            db, current_user, application_id
        )
    except (ApplicationNotFoundError, ApplicationOwnershipError) as exc:
        _raise_for_error(exc)


@router.patch(
    "/applications/{application_id}/status",
    response_model=ApplicationResponse,
)
@router.patch(
    "/company/applications/{application_id}/status",
    response_model=ApplicationResponse,
)
async def update_application_status(
    application_id: int,
    data: ApplicationStatusUpdate,
    current_user: User = Depends(company_only),
    db: Session = Depends(get_db),
):
    try:
        result, events = await run_in_threadpool(
            application_service.update_application_status,
            db,
            current_user,
            application_id,
            data.status,
        )
    except (
        ApplicationNotFoundError,
        ApplicationOwnershipError,
        ApplicationStateError,  # invalid status transition -> 409
    ) as exc:
        _raise_for_error(exc)
    await notification_service.publish_events(events)
    conversation_id = chat_service.conversation_id_for_application(
        db, application_id
    )
    if conversation_id is not None:
        await chat_manager.broadcast(
            conversation_id,
            {
                "type": "application_status",
                "conversation_id": conversation_id,
                "application_status": result.status.value,
                "can_send": result.status
                in chat_service.SENDABLE_STATUSES,
            },
        )
    return result


# ------------------------------------------------------------------ saved jobs


@router.post("/jobs/{job_id}/save", response_model=SavedJobResponse)
def save_job(
    job_id: int,
    response: Response,
    current_user: User = Depends(candidate_only),
    db: Session = Depends(get_db),
):
    try:
        saved, created = application_service.save_job(db, current_user, job_id)
    except ApplicationNotFoundError as exc:
        _raise_for_error(exc)
    response.status_code = (
        status.HTTP_201_CREATED if created else status.HTTP_200_OK
    )
    return saved


@router.delete(
    "/jobs/{job_id}/save", status_code=status.HTTP_204_NO_CONTENT
)
def unsave_job(
    job_id: int,
    current_user: User = Depends(candidate_only),
    db: Session = Depends(get_db),
):
    application_service.unsave_job(db, current_user, job_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/candidate/saved-job-ids", response_model=list[int])
def list_saved_job_ids(
    current_user: User = Depends(candidate_only),
    db: Session = Depends(get_db),
):
    return application_service.list_saved_job_ids(db, current_user)


@router.get("/candidate/applied-job-ids", response_model=list[int])
def list_applied_job_ids(
    current_user: User = Depends(candidate_only),
    db: Session = Depends(get_db),
):
    return application_service.list_applied_job_ids(db, current_user)


@router.get("/candidate/saved-jobs", response_model=SavedJobListResponse)
def list_saved_jobs(
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=10, ge=1, le=100),
    current_user: User = Depends(candidate_only),
    db: Session = Depends(get_db),
):
    items, total = application_service.list_saved_jobs(
        db, current_user, page=page, page_size=page_size
    )
    return SavedJobListResponse(
        items=items, total=total, page=page, page_size=page_size
    )


# -------------------------------------------------------------------------- CV


@router.post("/candidate/cv", response_model=CvMetadataResponse)
@router.put("/candidate/cv", response_model=CvMetadataResponse)
async def upload_cv(
    response: Response,
    file: UploadFile = File(...),
    current_user: User = Depends(candidate_only),
    db: Session = Depends(get_db),
):
    cv_upload_rate_limit(current_user.id)
    # Read in chunks and stop just past the limit instead of loading an
    # arbitrarily large upload into memory first.
    chunks: list[bytes] = []
    total = 0
    while chunk := await file.read(1024 * 1024):
        total += len(chunk)
        if total > MAX_CV_SIZE_BYTES:
            _raise_for_error(
                CvTooLargeError(
                    f"CV must be at most "
                    f"{MAX_CV_SIZE_BYTES // (1024 * 1024)} MB"
                )
            )
        chunks.append(chunk)
    try:
        # PDF parsing + DB commit are synchronous CPU/IO work; keep
        # them off the event loop so one upload cannot stall every
        # other request on this single-instance deployment.
        metadata, created = await run_in_threadpool(
            application_service.upload_cv,
            db,
            current_user,
            filename=file.filename,
            content_type=file.content_type,
            data=b"".join(chunks),
        )
    except (CvValidationError, CvTooLargeError) as exc:
        _raise_for_error(exc)
    response.status_code = (
        status.HTTP_201_CREATED if created else status.HTTP_200_OK
    )
    return metadata


@router.get("/candidate/cv", response_model=CvMetadataResponse)
def read_cv_metadata(
    current_user: User = Depends(candidate_only),
    db: Session = Depends(get_db),
):
    try:
        return application_service.get_cv_metadata(db, current_user)
    except CvNotFoundError as exc:
        _raise_for_error(exc)


@router.delete("/candidate/cv", status_code=status.HTTP_204_NO_CONTENT)
def delete_cv(
    current_user: User = Depends(candidate_only),
    db: Session = Depends(get_db),
):
    try:
        application_service.delete_cv(db, current_user)
    except CvNotFoundError as exc:
        _raise_for_error(exc)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/candidate/cv/download")
def download_own_cv(
    current_user: User = Depends(candidate_only),
    db: Session = Depends(get_db),
):
    try:
        cv = application_service.download_own_cv(db, current_user)
    except CvNotFoundError as exc:
        _raise_for_error(exc)
    return _cv_download_response(cv)


@router.get("/company/applications/{application_id}/cv")
def download_applicant_cv(
    application_id: int,
    current_user: User = Depends(company_only),
    db: Session = Depends(get_db),
):
    try:
        cv = application_service.download_applicant_cv(
            db, current_user, application_id
        )
    except (
        ApplicationNotFoundError,
        ApplicationOwnershipError,
        CvNotFoundError,
    ) as exc:
        _raise_for_error(exc)
    return _cv_download_response(cv)


# ------------------------------------------------------------------ dashboards


@router.get("/company/dashboard", response_model=CompanyDashboardResponse)
def company_dashboard(
    current_user: User = Depends(company_only),
    db: Session = Depends(get_db),
):
    return application_service.company_dashboard(db, current_user)


@router.get(
    "/candidate/dashboard", response_model=CandidateDashboardResponse
)
def candidate_dashboard(
    current_user: User = Depends(candidate_only),
    db: Session = Depends(get_db),
):
    return application_service.candidate_dashboard(db, current_user)
