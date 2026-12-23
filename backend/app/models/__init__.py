# Import every model here so Alembic can discover them.
from app.models.application import (
    Application,
    ApplicationStatus,
    CandidateCv,
    SavedJob,
)
from app.models.audit import AdminAuditLog
from app.models.chat import Conversation, Message
from app.models.job import (
    ExperienceLevel,
    Job,
    JobStatus,
    JobType,
    Skill,
    job_skills,
)
from app.models.notification import Notification, NotificationType
from app.models.profile import CandidateProfile, Company
from app.models.user import User, UserRole

__all__ = [
    "AdminAuditLog",
    "Application",
    "ApplicationStatus",
    "CandidateCv",
    "CandidateProfile",
    "Company",
    "Conversation",
    "ExperienceLevel",
    "Job",
    "JobStatus",
    "JobType",
    "Message",
    "Notification",
    "NotificationType",
    "SavedJob",
    "Skill",
    "User",
    "UserRole",
    "job_skills",
]
