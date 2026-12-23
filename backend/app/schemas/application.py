from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.application import ApplicationStatus
from app.models.job import ExperienceLevel, JobStatus, JobType
from app.schemas.job import CompanySummary, JobResponse


class ApplicationCreate(BaseModel):
    cover_letter: str | None = Field(default=None, max_length=5000)

    @field_validator("cover_letter")
    @classmethod
    def strip_cover_letter(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None


class ApplicationStatusUpdate(BaseModel):
    status: ApplicationStatus


class JobSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    location: str
    job_type: JobType
    experience_level: ExperienceLevel
    status: JobStatus
    company: CompanySummary


class CandidateSummary(BaseModel):
    id: int
    full_name: str
    email: str
    headline: str | None = None
    location: str | None = None
    is_premium: bool = False
    skills: list[str] = []


class ApplicationResponse(BaseModel):
    id: int
    job_id: int
    candidate_id: int
    cover_letter: str | None
    status: ApplicationStatus
    # Metadata only: CV bytes are never included in list/detail JSON,
    # they are served solely by the authorized download endpoints.
    # ``has_cv`` describes the immutable snapshot taken at apply time,
    # not the candidate's current CV.
    has_cv: bool
    cv_filename: str | None = None
    cv_size_bytes: int | None = None
    job: JobSummary
    candidate: CandidateSummary
    created_at: datetime
    updated_at: datetime


class ApplicationListResponse(BaseModel):
    items: list[ApplicationResponse]
    total: int
    page: int
    page_size: int


class SavedJobResponse(BaseModel):
    job: JobResponse
    saved_at: datetime


class SavedJobListResponse(BaseModel):
    items: list[SavedJobResponse]
    total: int
    page: int
    page_size: int


class CvMetadataResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    filename: str
    content_type: str
    size_bytes: int
    uploaded_at: datetime


class CompanyDashboardResponse(BaseModel):
    total_jobs: int
    jobs_by_status: dict[str, int]
    total_applications: int
    applications_by_status: dict[str, int]
    recent_applications: list[ApplicationResponse]


class CandidateDashboardResponse(BaseModel):
    total_applications: int
    applications_by_status: dict[str, int]
    saved_jobs: int
    has_cv: bool
    recent_applications: list[ApplicationResponse]
