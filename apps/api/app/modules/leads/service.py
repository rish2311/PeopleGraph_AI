import re

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.db.models import Company, Employment, Lead, Person, SourceObservation, User
from app.modules.leads.schemas import LeadPersonOut, ManualLeadRequest, UpdateLeadRequest


class LeadError(Exception):
    def __init__(self, message: str, *, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _person_to_lead_out(person: Person, lead_id: int) -> LeadPersonOut:
    current = next((j.company.name for j in person.jobs if j.status == "current"), None)
    return LeadPersonOut(
        id=person.id,
        full_name=person.full_name,
        headline=person.headline,
        location=person.location,
        email=person.email,
        phone=person.phone,
        current_company=current,
        source_count=len(person.sources),
        lead_id=lead_id,
    )


def list_leads_for_user(
    db: Session,
    user: User,
    *,
    q: str = "",
    limit: int = 20,
    offset: int = 0,
) -> tuple[int, list[LeadPersonOut]]:
    filters = [Lead.user_id == user.id]
    if q.strip():
        term = f"%{q.strip()}%"
        filters.append(
            or_(
                Person.full_name.ilike(term),
                Person.headline.ilike(term),
                Person.location.ilike(term),
                Person.email.ilike(term),
            )
        )

    count_stmt = select(func.count(Lead.id)).join(Person, Person.id == Lead.person_id).where(*filters)
    total = db.scalar(count_stmt) or 0

    stmt = (
        select(Lead)
        .join(Person, Person.id == Lead.person_id)
        .where(*filters)
        .options(
            selectinload(Lead.person).selectinload(Person.jobs).selectinload(Employment.company),
            selectinload(Lead.person).selectinload(Person.sources),
        )
        .order_by(Person.full_name, Person.id)
        .offset(offset)
        .limit(limit)
    )
    leads = db.scalars(stmt).unique().all()
    items = [_person_to_lead_out(lead.person, lead.id) for lead in leads]
    return total, items


def lead_person_ids_for_user(db: Session, user: User) -> list[int]:
    return list(db.scalars(select(Lead.person_id).where(Lead.user_id == user.id).order_by(Lead.person_id)).all())


def add_lead(db: Session, user: User, person_id: int) -> Lead:
    person = db.get(Person, person_id)
    if person is None:
        raise LeadError("Person not found in the directory.", status_code=404)

    existing = db.scalar(
        select(Lead).where(Lead.user_id == user.id, Lead.person_id == person_id)
    )
    if existing is not None:
        raise LeadError("This person is already in your leads.", status_code=409)

    lead = Lead(user_id=user.id, person_id=person_id)
    db.add(lead)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise LeadError("This person is already in your leads.", status_code=409) from exc
    db.refresh(lead)
    return lead


def _normalize_name(value: str) -> str:
    return " ".join(value.lower().split())


def _company_domain(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "company"
    return f"{slug}.manual.local"


def _get_or_create_company(db: Session, company_name: str) -> Company:
    normalized = _normalize_name(company_name)
    existing = db.scalar(select(Company).where(Company.normalized_name == normalized))
    if existing is not None:
        return existing
    company = Company(
        name=company_name,
        normalized_name=normalized,
        domain=_company_domain(company_name),
        industry=None,
    )
    db.add(company)
    db.flush()
    return company


def create_manual_lead(db: Session, user: User, payload: ManualLeadRequest) -> Lead:
    """Create a directory person (if needed) and attach it as a lead for this user."""
    assert payload.full_name is not None
    email = str(payload.email).strip().lower() if payload.email else None

    person: Person | None = None
    if email:
        person = db.scalar(
            select(Person)
            .where(func.lower(Person.email) == email)
            .options(selectinload(Person.jobs))
        )

    if person is None:
        person = Person(
            full_name=payload.full_name,
            normalized_name=_normalize_name(payload.full_name),
            headline=payload.headline,
            location=payload.location,
            email=email,
            phone=payload.phone,
            summary="Manually added lead.",
        )
        db.add(person)
        db.flush()
        db.add(
            SourceObservation(
                person_id=person.id,
                source_type="manual_entry",
                source_reference=f"added_by_user:{user.id}",
            )
        )
        if payload.company:
            company = _get_or_create_company(db, payload.company)
            db.add(
                Employment(
                    person_id=person.id,
                    company_id=company.id,
                    title=payload.headline or "Unknown",
                    status="current",
                )
            )
    else:
        # Reuse the existing directory record; fill sparse fields when blank.
        if payload.headline and not person.headline:
            person.headline = payload.headline
        if payload.location and not person.location:
            person.location = payload.location
        if payload.phone and not person.phone:
            person.phone = payload.phone
        if payload.company:
            has_current = any(job.status == "current" for job in person.jobs)
            if not has_current:
                company = _get_or_create_company(db, payload.company)
                db.add(
                    Employment(
                        person_id=person.id,
                        company_id=company.id,
                        title=payload.headline or person.headline or "Unknown",
                        status="current",
                    )
                )

    existing = db.scalar(
        select(Lead).where(Lead.user_id == user.id, Lead.person_id == person.id)
    )
    if existing is not None:
        raise LeadError("This person is already in your leads.", status_code=409)

    lead = Lead(user_id=user.id, person_id=person.id)
    db.add(lead)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise LeadError("This person is already in your leads.", status_code=409) from exc
    db.refresh(lead)
    return lead


def _get_owned_lead(db: Session, user: User, lead_id: int) -> Lead:
    lead = db.scalar(
        select(Lead)
        .where(Lead.id == lead_id, Lead.user_id == user.id)
        .options(
            selectinload(Lead.person).selectinload(Person.jobs).selectinload(Employment.company),
            selectinload(Lead.person).selectinload(Person.sources),
        )
    )
    if lead is None:
        raise LeadError("Lead not found.", status_code=404)
    return lead


def _set_current_company(db: Session, person: Person, company_name: str | None, title: str | None) -> None:
    if not company_name:
        return
    company = _get_or_create_company(db, company_name)
    current = next((job for job in person.jobs if job.status == "current"), None)
    if current is None:
        db.add(
            Employment(
                person_id=person.id,
                company_id=company.id,
                title=title or "Unknown",
                status="current",
            )
        )
        return
    current.company_id = company.id
    if title:
        current.title = title


def update_lead(db: Session, user: User, lead_id: int, payload: UpdateLeadRequest) -> tuple[Lead, LeadPersonOut]:
    assert payload.full_name is not None
    lead = _get_owned_lead(db, user, lead_id)
    person = lead.person

    if payload.email:
        conflict = db.scalar(
            select(Person).where(
                func.lower(Person.email) == payload.email,
                Person.id != person.id,
            )
        )
        if conflict is not None:
            raise LeadError("Another directory person already uses this email.", status_code=409)

    person.full_name = payload.full_name
    person.normalized_name = _normalize_name(payload.full_name)
    person.headline = payload.headline
    person.location = payload.location
    person.email = payload.email
    person.phone = payload.phone
    _set_current_company(db, person, payload.company, payload.headline)

    db.commit()
    lead = _get_owned_lead(db, user, lead_id)
    return lead, _person_to_lead_out(lead.person, lead.id)


def delete_lead(db: Session, user: User, lead_id: int) -> None:
    lead = db.scalar(select(Lead).where(Lead.id == lead_id, Lead.user_id == user.id))
    if lead is None:
        raise LeadError("Lead not found.", status_code=404)
    db.delete(lead)
    db.commit()
