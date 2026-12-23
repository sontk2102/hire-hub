from datetime import datetime, timedelta, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.job import (
    ExperienceLevel,
    Job,
    JobStatus,
    JobType,
    Skill,
    job_skills,
)
from app.models.billing import JobBoost, SavedSearch
from app.models.notification import NotificationType
from app.models.profile import CandidateProfile, Company
from app.models.user import User, UserRole, utcnow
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


def candidate_skill_names(db: Session, user: User | None) -> list[str]:
    if user is None or user.role != UserRole.CANDIDATE:
        return []
    profile = db.scalar(
        select(CandidateProfile).where(CandidateProfile.user_id == user.id)
    )
    if profile is None:
        return []
    return [skill.name for skill in profile.skills]


def enrich_jobs(db: Session, jobs: list[Job], user: User | None = None) -> list[Job]:
    """Attach featured/premium/match display fields (not columns)."""
    from app.services import billing_service

    now = utcnow()
    boosts = {}
    if jobs:
        for boost in db.scalars(
            select(JobBoost).where(
                JobBoost.job_id.in_([job.id for job in jobs]),
                JobBoost.ends_at > now,
            )
        ):
            current = boosts.get(boost.job_id)
            if current is None or boost.ends_at > current.ends_at:
                boosts[boost.job_id] = boost
    owner_ids = {job.company.owner_id for job in jobs if job.company}
    premium_owners = {
        owner_id
        for owner_id in owner_ids
        if billing_service.current_subscription(db, owner_id) is not None
    }
    my_skills = candidate_skill_names(db, user)
    my_lower = {name.lower() for name in my_skills}
    show_match = bool(
        user is not None
        and user.role == UserRole.CANDIDATE
        and billing_service.is_premium(db, user)
    )
    for job in jobs:
        boost = boosts.get(job.id)
        job.is_featured = boost is not None
        job.featured_until = boost.ends_at if boost else None
        job.company_is_premium = bool(
            job.company and job.company.owner_id in premium_owners
        )
        job_skills = [skill.name for skill in job.skills]
        matched = [name for name in job_skills if name.lower() in my_lower]
        missing = [name for name in job_skills if name.lower() not in my_lower]
        job.matched_skills = matched if show_match else []
        job.missing_skills = missing if show_match else []
        job.match_score = (
            round(100 * len(matched) / len(job_skills))
            if show_match and job_skills
            else (0 if show_match else None)
        )
    return jobs


def job_matches_filters(job: Job, filters: dict) -> bool:
    filters = filters or {}
    search = str(filters.get("search") or "").strip().lower()
    if search and search not in " ".join(
        [job.title, job.description, job.company.name if job.company else ""]
    ).lower():
        return False
    location = str(filters.get("location") or "").strip().lower()
    if location and location not in job.location.lower():
        return False
    if filters.get("job_type") and job.job_type.value != filters["job_type"]:
        return False
    if (
        filters.get("experience_level")
        and job.experience_level.value != filters["experience_level"]
    ):
        return False
    company = str(filters.get("company") or "").strip().lower()
    if company and company not in (job.company.name.lower() if job.company else ""):
        return False
    if filters.get("company_id") and job.company_id != int(filters["company_id"]):
        return False
    salary_min = filters.get("salary_min")
    if salary_min is not None:
        top = job.salary_max if job.salary_max is not None else job.salary_min
        if top is None or top < int(salary_min):
            return False
    salary_max = filters.get("salary_max")
    if salary_max is not None:
        bottom = job.salary_min if job.salary_min is not None else job.salary_max
        if bottom is None or bottom > int(salary_max):
            return False
    wanted = []
    if filters.get("skill"):
        wanted.append(str(filters["skill"]))
    if isinstance(filters.get("skills"), list):
        wanted.extend(str(v) for v in filters["skills"])
    wanted_lower = {w.strip().lower() for w in wanted if w.strip()}
    if wanted_lower:
        have = {skill.name.lower() for skill in job.skills}
        if filters.get("skill_match") == "all":
            if not wanted_lower.issubset(have):
                return False
        elif not (wanted_lower & have):
            return False
    return True


def notify_saved_search_matches(db: Session, job: Job, actor: User | None):
    """Create deduped alerts inside the caller's transaction.
    Returns pending notification events to publish after commit."""
    from app.services import billing_service, notification_service

    if job.status != JobStatus.PUBLISHED:
        return []
    events = []
    searches = db.scalars(
        select(SavedSearch).where(SavedSearch.alert_enabled.is_(True))
    )
    for search in searches:
        if actor is not None and search.user_id == actor.id:
            continue
        candidate = db.get(User, search.user_id)
        if (
            candidate is None
            or not candidate.is_active
            or candidate.role != UserRole.CANDIDATE
            or not billing_service.is_premium(db, candidate)
        ):
            continue
        if not job_matches_filters(job, dict(search.filters_json or {})):
            continue
        notification, created = notification_service.create_notification(
            db,
            recipient_id=candidate.id,
            actor_id=actor.id if actor else None,
            type=NotificationType.SAVED_SEARCH_JOB_MATCH,
            title="Có job mới khớp bộ lọc đã lưu",
            body=f"{job.title} tại {job.company.name if job.company else 'nhà tuyển dụng'} khớp bộ lọc “{search.name}”.",
            link=f"/jobs/{job.id}",
            job_id=job.id,
            metadata={"saved_search_id": search.id, "job_title": job.title},
            dedupe_key=f"saved_search:{search.id}:job:{job.id}",
        )
        if notification is not None and created:
            events.append(
                notification_service.PendingNotificationEvent(
                    recipient_id=candidate.id,
                    kind="notification_created",
                    notification_id=notification.id,
                )
            )
    return events


def list_public_jobs(
    db: Session,
    *,
    search: str | None = None,
    location: str | None = None,
    job_type: JobType | None = None,
    experience_level: ExperienceLevel | None = None,
    skill: str | None = None,
    salary_min: int | None = None,
    salary_max: int | None = None,
    posted_within: str | None = None,
    company: str | None = None,
    company_id: int | None = None,
    skills: list[str] | None = None,
    skill_match: str = "any",
    sort: str = "newest",
    user: User | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[Job], int]:
    """Only published jobs are visible. Featured (boosted) jobs rank
    first; premium sorts (match/relevance/salary) are enforced by
    the route before this is called."""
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
    wanted = []
    if skill and skill.strip():
        wanted.append(skill.strip())
    for name in skills or []:
        if name.strip() and name.strip().lower() not in {w.lower() for w in wanted}:
            wanted.append(name.strip())
    if wanted:
        if skill_match == "all":
            for name in wanted:
                query = query.where(
                    Job.id.in_(
                        select(job_skills.c.job_id)
                        .join(Skill, Skill.id == job_skills.c.skill_id)
                        .where(func.lower(Skill.name) == name.lower())
                    )
                )
        else:
            query = query.join(Job.skills).where(
                func.lower(Skill.name).in_([w.lower() for w in wanted])
            )
    if salary_min is not None:
        query = query.where(
            or_(
                Job.salary_max >= salary_min,
                and_(Job.salary_max.is_(None), Job.salary_min >= salary_min),
            )
        )
    if salary_max is not None:
        query = query.where(
            or_(
                Job.salary_min <= salary_max,
                and_(Job.salary_min.is_(None), Job.salary_max <= salary_max),
            )
        )
    if posted_within:
        days = {"24h": 1, "7d": 7, "30d": 30}.get(posted_within)
        if days:
            query = query.where(Job.created_at >= utcnow() - timedelta(days=days))
    if company and company.strip():
        pattern = f"%{_escape_like(company.strip())}%"
        query = query.where(Company.name.ilike(pattern, escape="\\"))
    if company_id is not None:
        query = query.where(Job.company_id == company_id)

    # Fetch then rank in Python: featured-first + match/relevance
    # need computed fields. The demo catalog is small; filters above
    # still run in SQL.
    items = list(db.scalars(query).unique())
    enrich_jobs(db, items, user)
    total = len(items)

    def created_key(job):
        value = job.created_at
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value

    if sort == "salary_desc":
        items.sort(key=lambda j: (j.is_featured, j.salary_max or j.salary_min or -1, created_key(j)), reverse=True)
    elif sort == "salary_asc":
        items.sort(key=lambda j: (not j.is_featured, j.salary_min if j.salary_min is not None else 10**18, -created_key(j).timestamp()))
    elif sort in {"match", "relevance"}:
        items.sort(key=lambda j: (j.is_featured, j.match_score or 0, created_key(j)), reverse=True)
    else:
        items.sort(key=lambda j: (j.is_featured, created_key(j), j.id), reverse=True)
    start = (page - 1) * page_size
    return items[start : start + page_size], total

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


def create_job(db: Session, user: User, data: JobCreate):
    from app.services import billing_service

    if data.status == JobStatus.PUBLISHED:
        billing_service.ensure_company_can_publish(db, user)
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
    db.flush()
    job = db.scalar(_job_query().where(Job.id == job.id))
    events = notify_saved_search_matches(db, job, user)
    db.commit()
    from app.services import notification_service

    return enrich_jobs(db, [job], user)[0], notification_service.materialize_events(db, events)


def get_owned_job(db: Session, user: User, job_id: int) -> Job:
    """Fetch a job for its owner; other companies get an ownership error."""
    job = db.scalar(_job_query().where(Job.id == job_id))
    if job is None:
        raise JobNotFoundError(job_id)
    company = get_company(db, user)
    if company is None or job.company_id != company.id:
        raise JobOwnershipError(job_id)
    return job


def update_job(db: Session, user: User, job_id: int, data: JobUpdate):
    from app.services import billing_service

    job = get_owned_job(db, user, job_id)
    was_published = job.status == JobStatus.PUBLISHED
    if data.status == JobStatus.PUBLISHED and not was_published:
        billing_service.ensure_company_can_publish(db, user)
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

    db.flush()
    job = db.scalar(_job_query().where(Job.id == job.id))
    events = []
    if job.status == JobStatus.PUBLISHED and not was_published:
        events = notify_saved_search_matches(db, job, user)
    db.commit()
    from app.services import notification_service

    return enrich_jobs(db, [job], user)[0], notification_service.materialize_events(db, events)


def delete_job(db: Session, user: User, job_id: int) -> None:
    job = get_owned_job(db, user, job_id)
    db.delete(job)
    db.commit()
