from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.job import ExperienceLevel, JobStatus, JobType

MAX_SKILLS_PER_JOB = 20


def _strip_required(value: str | None, field: str) -> str:
    if value is None or not value.strip():
        raise ValueError(f"{field} must not be empty")
    return value.strip()


def _normalize_skill_names(values: list[str] | None) -> list[str]:
    if values is None:
        raise ValueError("skills must be a list of names")
    normalized: list[str] = []
    seen: set[str] = set()
    for raw in values:
        name = " ".join(raw.split())
        if not name:
            continue
        if len(name) > 100:
            raise ValueError("Each skill name must be at most 100 characters")
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        normalized.append(name)
    if len(normalized) > MAX_SKILLS_PER_JOB:
        raise ValueError(
            f"A job can have at most {MAX_SKILLS_PER_JOB} skills"
        )
    return normalized


class JobCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    description: str = Field(min_length=1, max_length=20000)
    location: str = Field(min_length=1, max_length=255)
    job_type: JobType
    experience_level: ExperienceLevel
    salary_min: int | None = Field(default=None, ge=0, le=2_147_483_647)
    salary_max: int | None = Field(default=None, ge=0, le=2_147_483_647)
    status: JobStatus = JobStatus.DRAFT
    application_deadline: date | None = None
    skills: list[str] = Field(default_factory=list)

    @field_validator("title", "description", "location")
    @classmethod
    def strip_required_fields(cls, value: str, info) -> str:
        return _strip_required(value, info.field_name)

    @field_validator("skills")
    @classmethod
    def normalize_skills(cls, value: list[str]) -> list[str]:
        return _normalize_skill_names(value)

    @model_validator(mode="after")
    def salary_range_must_be_valid(self) -> "JobCreate":
        if (
            self.salary_min is not None
            and self.salary_max is not None
            and self.salary_min > self.salary_max
        ):
            raise ValueError("salary_min must be less than or equal to salary_max")
        return self


class JobUpdate(BaseModel):
    """Partial update: omitting a field means "no change".

    salary_min/salary_max/application_deadline may be sent as null to clear
    them; the other fields reject null/blank instead of crashing on the
    NOT NULL columns.
    """

    title: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=20000)
    location: str | None = Field(default=None, max_length=255)
    job_type: JobType | None = None
    experience_level: ExperienceLevel | None = None
    salary_min: int | None = Field(default=None, ge=0, le=2_147_483_647)
    salary_max: int | None = Field(default=None, ge=0, le=2_147_483_647)
    status: JobStatus | None = None
    application_deadline: date | None = None
    skills: list[str] | None = None

    @field_validator("title", "description", "location")
    @classmethod
    def strip_required_fields(cls, value: str | None, info) -> str:
        return _strip_required(value, info.field_name)

    @field_validator("job_type", "experience_level", "status")
    @classmethod
    def enum_fields_must_not_be_null(cls, value, info):
        if value is None:
            raise ValueError(f"{info.field_name} must not be null")
        return value

    @field_validator("skills")
    @classmethod
    def normalize_skills(cls, value: list[str] | None) -> list[str]:
        return _normalize_skill_names(value)


class SkillResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class CompanySummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    location: str | None
    logo_url: str | None
    website: str | None


class JobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    company: CompanySummary
    title: str
    description: str
    location: str
    job_type: JobType
    experience_level: ExperienceLevel
    salary_min: int | None
    salary_max: int | None
    status: JobStatus
    application_deadline: date | None
    skills: list[SkillResponse]
    is_featured: bool = False
    featured_until: datetime | None = None
    company_is_premium: bool = False
    match_score: int | None = None
    matched_skills: list[str] = []
    missing_skills: list[str] = []
    created_at: datetime
    updated_at: datetime


class JobListResponse(BaseModel):
    items: list[JobResponse]
    total: int
    page: int
    page_size: int
