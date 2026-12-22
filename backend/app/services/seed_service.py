"""Idempotent demo accounts, skills and jobs for the public deployment.

Only runs when SEED_DEMO_DATA=true (set in render.yaml). The credentials
are intentionally public so visitors can try both roles without signing
up; never enable this on a deployment that holds real user data.
"""

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.job import (
    ExperienceLevel,
    Job,
    JobStatus,
    JobType,
)
from app.models.profile import CandidateProfile, Company
from app.models.user import User, UserRole
from app.services.job_service import get_or_create_skills

DEMO_PASSWORD = "Demo1234!"

DEMO_CANDIDATE = {
    "email": "candidate@hirehub.demo",
    "full_name": "Nguyễn Văn Demo",
    "headline": "Fullstack Developer (ReactJS + FastAPI)",
    "bio": "Tài khoản demo: ứng viên mẫu để xem luồng tìm việc và nộp hồ sơ.",
    "location": "TP. Hồ Chí Minh",
}

DEMO_COMPANY = {
    "email": "company@hirehub.demo",
    "full_name": "HireHub Demo Company",
    "name": "TechDemo Vietnam",
    "description": "Tài khoản demo: công ty mẫu để xem luồng đăng tin tuyển dụng.",
    "website": "https://example.com",
    "location": "Hà Nội",
}


DEMO_SKILLS = [
    "React",
    "TypeScript",
    "JavaScript",
    "Python",
    "FastAPI",
    "PostgreSQL",
    "Docker",
    "Java",
    "Spring Boot",
    "Node.js",
    "SQL",
    "Git",
    "REST API",
]

# Salaries are monthly VND. Deadlines are relative to the seed run so the
# demo jobs never look expired on a fresh deployment.
DEMO_JOBS = [
    {
        "title": "Fullstack Developer (ReactJS + FastAPI)",
        "description": (
            "Phát triển tính năng end-to-end cho nền tảng tuyển dụng: "
            "giao diện ReactJS, API FastAPI và PostgreSQL. "
            "Yêu cầu 2+ năm kinh nghiệm, quen Docker và REST API."
        ),
        "location": "TP. Hồ Chí Minh",
        "job_type": JobType.FULL_TIME,
        "experience_level": ExperienceLevel.MID,
        "salary_min": 25_000_000,
        "salary_max": 40_000_000,
        "deadline_days": 30,
        "skills": ["React", "Python", "FastAPI", "PostgreSQL", "Docker"],
    },
    {
        "title": "Frontend Developer (React + TypeScript)",
        "description": (
            "Xây dựng UI tuyển dụng với React, TypeScript và TanStack Query. "
            "Làm việc remote toàn thời gian, review code cùng team."
        ),
        "location": "Remote",
        "job_type": JobType.REMOTE,
        "experience_level": ExperienceLevel.JUNIOR,
        "salary_min": 18_000_000,
        "salary_max": 30_000_000,
        "deadline_days": 21,
        "skills": ["React", "TypeScript", "JavaScript", "Git"],
    },
    {
        "title": "Senior Backend Developer (Python)",
        "description": (
            "Thiết kế API và hệ thống backend chịu tải cao bằng Python, "
            "FastAPI, PostgreSQL. Dẫn dắt kỹ thuật và mentoring thành viên."
        ),
        "location": "Hà Nội",
        "job_type": JobType.FULL_TIME,
        "experience_level": ExperienceLevel.SENIOR,
        "salary_min": 35_000_000,
        "salary_max": 55_000_000,
        "deadline_days": 45,
        "skills": ["Python", "FastAPI", "PostgreSQL", "REST API", "Docker"],
    },
    {
        "title": "Java Backend Intern",
        "description": (
            "Thực tập backend Java/Spring Boot: viết API, truy vấn SQL, "
            "được mentor 1-1 và có cơ hội lên chính thức sau 3 tháng."
        ),
        "location": "Đà Nẵng",
        "job_type": JobType.INTERNSHIP,
        "experience_level": ExperienceLevel.INTERN,
        "salary_min": 5_000_000,
        "salary_max": 8_000_000,
        "deadline_days": 14,
        "skills": ["Java", "Spring Boot", "SQL", "Git"],
    },
    {
        "title": "Part-time Node.js Developer",
        "description": (
            "Bảo trì và phát triển API Node.js ngoài giờ hành chính, "
            "phù hợp cho developer muốn làm thêm dự án."
        ),
        "location": "TP. Hồ Chí Minh",
        "job_type": JobType.PART_TIME,
        "experience_level": ExperienceLevel.MID,
        "salary_min": 12_000_000,
        "salary_max": 20_000_000,
        "deadline_days": 30,
        "skills": ["Node.js", "JavaScript", "PostgreSQL", "REST API"],
    },
]


def _seed_demo_jobs(db: Session, company: Company) -> None:
    """Create demo skills/jobs once; existing jobs (by title) are left
    untouched so edits made by demo visitors survive redeploys."""
    get_or_create_skills(db, DEMO_SKILLS)
    existing_titles = set(
        db.scalars(
            select(Job.title).where(Job.company_id == company.id)
        )
    )
    for spec in DEMO_JOBS:
        if spec["title"] in existing_titles:
            continue
        db.add(
            Job(
                company_id=company.id,
                title=spec["title"],
                description=spec["description"],
                location=spec["location"],
                job_type=spec["job_type"],
                experience_level=spec["experience_level"],
                salary_min=spec["salary_min"],
                salary_max=spec["salary_max"],
                status=JobStatus.PUBLISHED,
                application_deadline=date.today()
                + timedelta(days=spec["deadline_days"]),
                skills=get_or_create_skills(db, spec["skills"]),
            )
        )


def _get_or_create_user(
    db: Session, email: str, full_name: str, role: UserRole
) -> tuple[User, bool]:
    user = db.scalar(select(User).where(User.email == email))
    if user is not None:
        return user, False
    user = User(
        email=email,
        password_hash=hash_password(DEMO_PASSWORD),
        full_name=full_name,
        role=role,
    )
    db.add(user)
    db.flush()
    return user, True


def seed_demo_data(db: Session) -> None:
    """Create demo accounts/skills/jobs if missing. Safe to run repeatedly;
    existing rows (and any edits visitors made) are left untouched."""
    candidate, created = _get_or_create_user(
        db,
        DEMO_CANDIDATE["email"],
        DEMO_CANDIDATE["full_name"],
        UserRole.CANDIDATE,
    )
    if created:
        db.add(
            CandidateProfile(
                user_id=candidate.id,
                headline=DEMO_CANDIDATE["headline"],
                bio=DEMO_CANDIDATE["bio"],
                location=DEMO_CANDIDATE["location"],
            )
        )

    company_user, _created = _get_or_create_user(
        db,
        DEMO_COMPANY["email"],
        DEMO_COMPANY["full_name"],
        UserRole.COMPANY,
    )
    company = db.scalar(
        select(Company).where(Company.owner_id == company_user.id)
    )
    if company is None:
        company = Company(
            owner_id=company_user.id,
            name=DEMO_COMPANY["name"],
            description=DEMO_COMPANY["description"],
            website=DEMO_COMPANY["website"],
            location=DEMO_COMPANY["location"],
        )
        db.add(company)
        db.flush()

    _seed_demo_jobs(db, company)

    db.commit()
