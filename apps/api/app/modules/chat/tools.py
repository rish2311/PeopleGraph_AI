import re
from typing import Any
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.db.models import Company, Employment, Person, SourceObservation
from app.modules.chat.schemas import GetPersonArgs, ListCompaniesArgs, SearchPeopleArgs


class InvalidToolCallError(ValueError):
    """Raised when the model requests an unknown tool, invalid args, or an unauthorized person_id."""


def is_fictional_person(sources: list[SourceObservation]) -> bool:
    for src in sources:
        if src.source_type == "synthetic_fixture":
            return True
        if "fictional" in src.source_reference.lower():
            return True
    return False


_STOPWORDS = {
    "a", "an", "the", "of", "at", "in", "for", "and", "or", "to",
    "who", "is", "are", "was", "what", "which", "does", "do",
    "email", "mail", "phone", "number", "contact", "mobile",
}
# Short titles people type, matched against the full title stored on the profile.
_ROLE_ALIASES = {
    "ceo": "chief executive",
    "cto": "chief technology",
    "cfo": "chief financial",
    "coo": "chief operating",
    "svp": "senior vice president",
    "vp": "vice president",
}


def _query_tokens(q: str) -> list[str]:
    tokens = []
    for raw in re.findall(r"[A-Za-z0-9]+", q):
        if raw.lower() in _STOPWORDS:
            continue
        tokens.append(raw)
    return tokens


def _token_clause(token: str):
    term = f"%{token}%"
    options = [
        Person.full_name.ilike(term),
        Person.headline.ilike(term),
        Person.location.ilike(term),
        Person.jobs.any(Employment.title.ilike(term)),
        Person.jobs.any(Employment.company.has(Company.name.ilike(term))),
    ]
    alias = _ROLE_ALIASES.get(token.lower())
    if alias:
        alias_term = f"%{alias}%"
        options.append(Person.headline.ilike(alias_term))
        options.append(Person.jobs.any(Employment.title.ilike(alias_term)))
    return or_(*options)


def _token_filter(q: str):
    """Require every meaningful word to match the person, their title, or their company."""
    tokens = _query_tokens(q)
    if not tokens:
        return None
    return and_(*(_token_clause(token) for token in tokens))


def search_people(
    db: Session,
    q: str = "",
    company: str = "",
    limit: int = 20,
) -> dict[str, Any]:
    args = SearchPeopleArgs(q=q, company=company)
    stmt = select(Person)
    if args.q.strip():
        token_filter = _token_filter(args.q)
        if token_filter is not None:
            stmt = stmt.where(token_filter)
    if args.company.strip():
        stmt = stmt.where(
            Person.jobs.any(
                Employment.company.has(Company.name.ilike(f"%{args.company.strip()}%"))
            )
        )

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    records = db.scalars(
        stmt.options(
            selectinload(Person.jobs).selectinload(Employment.company),
            selectinload(Person.sources),
        )
        .order_by(Person.full_name, Person.id)
        .limit(limit)
    ).all()

    items: list[dict[str, Any]] = []
    for person in records:
        current_company = next(
            (job.company.name for job in person.jobs if job.status == "current"),
            None,
        )
        items.append(
            {
                "id": person.id,
                "full_name": person.full_name,
                "headline": person.headline,
                "location": person.location,
                "email": person.email,
                "phone": person.phone,
                "current_company": current_company,
                "source_count": len(person.sources),
                "is_fictional": is_fictional_person(person.sources),
            }
        )

    return {"total": total, "items": items}


def get_person(
    db: Session,
    person_id: int,
    allowed_person_ids: set[int],
) -> dict[str, Any]:
    args = GetPersonArgs(person_id=person_id)
    if args.person_id not in allowed_person_ids:
        raise InvalidToolCallError(
            f"person_id {args.person_id} was not returned by search_people in this request."
        )

    person = db.scalar(
        select(Person)
        .where(Person.id == args.person_id)
        .options(
            selectinload(Person.jobs).selectinload(Employment.company),
            selectinload(Person.sources),
        )
    )
    if person is None:
        raise InvalidToolCallError(f"Person {args.person_id} not found.")

    return {
        "id": person.id,
        "full_name": person.full_name,
        "headline": person.headline,
        "location": person.location,
        "email": person.email,
        "phone": person.phone,
        "summary": person.summary,
        "is_fictional": is_fictional_person(person.sources),
        "employment": [
            {
                "company": job.company.name,
                "title": job.title,
                "status": job.status,
            }
            for job in person.jobs
        ],
        "sources": [
            {
                "person_id": person.id,
                "type": src.source_type,
                "reference": src.source_reference,
            }
            for src in person.sources
        ],
    }


def list_companies(db: Session, limit: int = 100) -> list[dict[str, Any]]:
    ListCompaniesArgs()
    companies = db.scalars(select(Company).order_by(Company.name).limit(limit)).all()
    return [
        {
            "id": company.id,
            "name": company.name,
            "domain": company.domain,
            "industry": company.industry,
        }
        for company in companies
    ]
