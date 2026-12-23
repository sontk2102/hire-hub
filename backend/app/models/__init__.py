# Import every model here so Alembic can discover them.
from app.models.application import (
    Application,
    ApplicationStatus,
    CandidateCv,
    SavedJob,
)
from app.models.audit import AdminAuditLog
from app.models.billing import (
    JobBoost,
    PaymentOrder,
    PremiumPlan,
    SavedSearch,
    Subscription,
    Wallet,
    WalletTransaction,
)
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
from app.models.profile import CandidateProfile, Company, candidate_skills
from app.models.rbac import (
    AdminRole,
    Permission,
    admin_role_permissions,
    user_admin_roles,
)
from app.models.user import User, UserRole

__all__ = [
    "AdminAuditLog",
    "AdminRole",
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
    "Permission",
    "SavedJob",
    "Skill",
    "JobBoost",
    "PaymentOrder",
    "PremiumPlan",
    "SavedSearch",
    "Subscription",
    "Wallet",
    "WalletTransaction",
    "candidate_skills",
    "User",
    "UserRole",
    "admin_role_permissions",
    "job_skills",
    "user_admin_roles",
]
