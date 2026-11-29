from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from app.db.session import get_db
from app.db.models import Person, Employment, Company

router = APIRouter(prefix='/people', tags=['people'])

class PersonOut(BaseModel):
    id: int
    full_name: str
    headline: str | None
    location: str | None
    email: str | None = None
    phone: str | None = None
    current_company: str | None
    source_count: int

class SearchOut(BaseModel):
    total: int
    items: list[PersonOut]

@router.get('', response_model=SearchOut)
def list_people(
    q: str = Query('', max_length=120),
    company: str = Query('', max_length=120),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    from sqlalchemy import func, or_
    stmt = select(Person)
    if q.strip():
        term = f'%{q.strip()}%'
        stmt = stmt.where(or_(Person.full_name.ilike(term), Person.headline.ilike(term), Person.location.ilike(term)))
    if company.strip():
        stmt = stmt.where(Person.jobs.any(Employment.company.has(Company.name.ilike(f'%{company.strip()}%'))))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    records = db.scalars(stmt.options(selectinload(Person.jobs).selectinload(Employment.company), selectinload(Person.sources)).order_by(Person.full_name, Person.id).offset(offset).limit(limit)).all()
    items = []
    for p in records:
        current = next((j.company.name for j in p.jobs if j.status == 'current'), None)
        items.append(PersonOut(id=p.id, full_name=p.full_name, headline=p.headline, location=p.location, email=p.email, phone=p.phone, current_company=current, source_count=len(p.sources)))
    return SearchOut(total=total, items=items)

@router.get('/{person_id}')
def get_person(person_id: int, db: Session = Depends(get_db)):
    person = db.scalar(select(Person).where(Person.id == person_id).options(selectinload(Person.jobs).selectinload(Employment.company), selectinload(Person.sources)))
    if person is None:
        raise HTTPException(status_code=404, detail='Person not found')
    return {'id': person.id, 'full_name': person.full_name, 'headline': person.headline, 'location': person.location, 'email': person.email, 'phone': person.phone, 'summary': person.summary,
            'employment': [{'company': j.company.name, 'title': j.title, 'status': j.status} for j in person.jobs],
            'sources': [{'type': s.source_type, 'reference': s.source_reference} for s in person.sources]}
