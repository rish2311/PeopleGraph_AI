"""Fictional demo seed ONLY. Never represent these profiles as real employees."""
import re
import unicodedata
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


def demo_email(full_name: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", full_name).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", ".", ascii_name.lower()).strip(".")
    return f"{slug}@example.com"


def demo_phone(index: int) -> str:
    # 555 numbers are reserved for fiction. These are not real phone numbers.
    return f"+1-555-{index:04d}"


def _person(db, full_name: str, headline: str, location: str, company: Company, title: str, index: int) -> None:
    email = demo_email(full_name)
    phone = demo_phone(index)
    existing = db.scalar(select(Person).where(Person.full_name == full_name))
    if existing is not None:
        existing.email = email
        existing.phone = phone
        return
    person = Person(
        full_name=full_name,
        normalized_name=full_name.lower(),
        headline=headline,
        location=location,
        email=email,
        phone=phone,
        summary=SUMMARY,
    )
    db.add(person)
    db.flush()
    db.add(Employment(person_id=person.id, company_id=company.id, title=title, status="current"))
    db.add(SourceObservation(person_id=person.id, source_type="synthetic_fixture", source_reference=SOURCE_REFERENCE))


def run():
    with SessionLocal.begin() as db:
        example = _company(db, "Example Systems (fictional)", "example.test", "Software")
        _person(db, "Avery Demo", "Backend Engineer", "Bengaluru", example, "Backend Engineer", 1)
        for index, (full_name, title, location, company_name, domain, industry) in enumerate(DEMO_PEOPLE, start=2):
            company = _company(db, company_name, domain, industry)
            _person(db, full_name, title, location, company, title, index)
        total = db.scalar(select(func.count()).select_from(Person)) or 0
    print(f"Synthetic demo data ready. {total} people in the database. Never use as real professional intelligence.")


if __name__ == "__main__":
    run()
