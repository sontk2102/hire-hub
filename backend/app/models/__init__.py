# Import every model here so Alembic can discover them.
from app.models.application import (
    Application,
    ApplicationStatus,
    CandidateCv,
    SavedJob,
)
from app.models.job import (
    ExperienceLevel,
    Job,
    JobStatus,
    JobType,
    Skill,
    job_skills,
)
from app.models.profile import CandidateProfile, Company
from app.models.user import User, UserRole

__all__ = [
    "Application",
    "ApplicationStatus",
    "CandidateCv",
    "CandidateProfile",
    "Company",
    "ExperienceLevel",
    "Job",
    "JobStatus",
    "JobType",
    "SavedJob",
    "Skill",
    "User",
    "UserRole",
    "job_skills",
]
