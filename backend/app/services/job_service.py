from sqlalchemy.exc import IntegrityError
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.job import (
    ExperienceLevel,
    Job,
    JobStatus,
    JobType,
    Skill,
)
from app.models.profile import Company
from app.models.user import User
from app.schemas.job import JobCreate, JobUpdate
from app.services.profile_service import get_company, get_or_create_company


class JobNotFoundError(Exception):
    pass


class JobOwnershipError(Exception):
    pass


class JobValidationError(Exception):
    pass


def _job_query():
    return select(Job).options(
        joinedload(Job.company), selectinload(Job.skills)
    )


def _paginate(db: Session, query, page: int, page_size: int):
    total = db.scalar(
        select(func.count()).select_from(
            query.with_only_columns(Job.id).distinct().subquery()
        )
    )
    items = list(
        db.scalars(
            query.order_by(Job.created_at.desc(), Job.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).unique()
    )
    return items, total or 0


def _escape_like(value: str) -> str:
    return (
        value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    )


def list_public_jobs(
    db: Session,
    *,
    search: str | None = None,
    location: str | None = None,
    job_type: JobType | None = None,
    experience_level: ExperienceLevel | None = None,
    skill: str | None = None,
    salary_min: int | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[Job], int]:
    """Only published jobs are ever visible to the public."""
    query = (
        _job_query()
        .join(Job.company)
        .where(Job.status == JobStatus.PUBLISHED)
    )

    if search and search.strip():
        pattern = f"%{_escape_like(search.strip())}%"
        query = query.where(
            or_(
                Job.title.ilike(pattern, escape="\\"),
                Job.description.ilike(pattern, escape="\\"),
                Company.name.ilike(pattern, escape="\\"),
            )
        )
    if location and location.strip():
        pattern = f"%{_escape_like(location.strip())}%"
        query = query.where(Job.location.ilike(pattern, escape="\\"))
    if job_type is not None:
        query = query.where(Job.job_type == job_type)
    if experience_level is not None:
        query = query.where(Job.experience_level == experience_level)
    if skill and skill.strip():
        query = query.join(Job.skills).where(
            func.lower(Skill.name) == skill.strip().lower()
        )
    if salary_min is not None:
        # "Pays at least X": the top of the range (or the only bound
        # given) must reach X. Jobs with no salary info are excluded.
        query = query.where(
            or_(
                Job.salary_max >= salary_min,
                and_(
                    Job.salary_max.is_(None),
                    Job.salary_min >= salary_min,
                ),
            )
        )

    return _paginate(db, query, page, page_size)


def get_public_job(db: Session, job_id: int) -> Job | None:
    """Draft/closed jobs look exactly like missing ones to the public."""
    return db.scalar(
        _job_query().where(
            Job.id == job_id, Job.status == JobStatus.PUBLISHED
        )
    )


def list_company_jobs(
    db: Session,
    user: User,
    *,
    status: JobStatus | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[Job], int]:
    # Read path: a company user without a profile yet simply has no
    # jobs. Creating the profile is left to write paths (create_job,
    # profile update) so GET never writes to the database.
    company = get_company(db, user)
    if company is None:
        return [], 0
    query = _job_query().where(Job.company_id == company.id)
    if status is not None:
        query = query.where(Job.status == status)
    return _paginate(db, query, page, page_size)


def get_or_create_skills(db: Session, names: list[str]) -> list[Skill]:
    """Resolve skill names to rows, creating missing ones.

    Matching is case-insensitive so "React", "react" and " React " all
    point at the same skill row.
    """
    if not names:
        return []
    lowered = [name.lower() for name in names]
    existing = {
        skill.name.lower(): skill
        for skill in db.scalars(
            select(Skill).where(func.lower(Skill.name).in_(lowered))
        )
    }
    skills: list[Skill] = []
    for name in names:
        skill = existing.get(name.lower())
        if skill is None:
            skill = Skill(name=name)
            db.add(skill)
            try:
                # Savepoint: a concurrent insert of the same skill
                # (unique lower(name)) must not poison the outer
                # transaction or 500 the whole job creation.
                with db.begin_nested():
                    db.flush()
            except IntegrityError:
                skill = db.scalar(
                    select(Skill).where(func.lower(Skill.name) == name.lower())
                )
                if skill is None:  # pragma: no cover
                    raise
            existing[name.lower()] = skill
        skills.append(skill)
    return skills


def list_skills(db: Session) -> list[Skill]:
    return list(db.scalars(select(Skill).order_by(func.lower(Skill.name))))


def create_job(db: Session, user: User, data: JobCreate) -> Job:
    company = get_or_create_company(db, user)
    job = Job(
        company_id=company.id,
        title=data.title,
        description=data.description,
        location=data.location,
        job_type=data.job_type,
        experience_level=data.experience_level,
        salary_min=data.salary_min,
        salary_max=data.salary_max,
        status=data.status,
        application_deadline=data.application_deadline,
        skills=get_or_create_skills(db, data.skills),
    )
    db.add(job)
    db.commit()
    return db.scalar(_job_query().where(Job.id == job.id))


def get_owned_job(db: Session, user: User, job_id: int) -> Job:
    """Fetch a job for its owner; other companies get an ownership error."""
    job = db.scalar(_job_query().where(Job.id == job_id))
    if job is None:
        raise JobNotFoundError(job_id)
    company = get_company(db, user)
    if company is None or job.company_id != company.id:
        raise JobOwnershipError(job_id)
    return job


def update_job(db: Session, user: User, job_id: int, data: JobUpdate) -> Job:
    job = get_owned_job(db, user, job_id)
    changes = data.model_dump(exclude_unset=True)
    skill_names = changes.pop("skills", None)

    # Validate the merged salary range: patching only one bound can
    # still produce salary_min > salary_max.
    new_min = changes.get("salary_min", job.salary_min)
    new_max = changes.get("salary_max", job.salary_max)
    if new_min is not None and new_max is not None and new_min > new_max:
        raise JobValidationError(
            "salary_min must be less than or equal to salary_max"
        )

    for field, value in changes.items():
        setattr(job, field, value)
    if skill_names is not None:
        job.skills = get_or_create_skills(db, skill_names)

    db.commit()
    return db.scalar(_job_query().where(Job.id == job.id))


def delete_job(db: Session, user: User, job_id: int) -> None:
    job = get_owned_job(db, user, job_id)
    db.delete(job)
    db.commit()
