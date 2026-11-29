"""Fictional demo seed ONLY. Never represent these profiles as real employees."""
from sqlalchemy import func, select
from app.db.session import SessionLocal
from app.db.models import Company, Person, Employment, SourceObservation
from app.scripts.demo_people import DEMO_PEOPLE

SUMMARY = "Fictional demo profile for search practice. Not a verified professional record."
SOURCE_REFERENCE = "seed_demo.py (fictional demo, not a verified profile)"


def _company(db, name: str, domain: str, industry: str) -> Company:
    company = db.scalar(select(Company).where(Company.domain == domain))
    if company is None:
        company = Company(name=name, normalized_name=name.lower(), domain=domain, industry=industry)
        db.add(company)
        db.flush()
    return company


def _person(db, full_name: str, headline: str, location: str, company: Company, title: str) -> None:
    if db.scalar(select(Person.id).where(Person.full_name == full_name)) is not None:
        return
    person = Person(
        full_name=full_name,
        normalized_name=full_name.lower(),
        headline=headline,
        location=location,
        summary=SUMMARY,
    )
    db.add(person)
    db.flush()
    db.add(Employment(person_id=person.id, company_id=company.id, title=title, status="current"))
    db.add(SourceObservation(person_id=person.id, source_type="synthetic_fixture", source_reference=SOURCE_REFERENCE))


def run():
    with SessionLocal.begin() as db:
        example = _company(db, "Example Systems (fictional)", "example.test", "Software")
        _person(db, "Avery Demo", "Backend Engineer", "Bengaluru", example, "Backend Engineer")
        for full_name, title, location, company_name, domain, industry in DEMO_PEOPLE:
            company = _company(db, company_name, domain, industry)
            _person(db, full_name, title, location, company, title)
        total = db.scalar(select(func.count()).select_from(Person)) or 0
    print(f"Synthetic demo data ready. {total} people in the database. Never use as real professional intelligence.")


if __name__ == "__main__":
    run()
