"""Fictional demo seed ONLY. Never represent these profiles as real employees."""
from sqlalchemy import select
from app.db.session import SessionLocal
from app.db.models import Company, Person, Employment, SourceObservation

def run():
    with SessionLocal.begin() as db:
        company = db.scalar(select(Company).where(Company.domain == 'example.test'))
        if company is None:
            company = Company(name='Example Systems (fictional)', normalized_name='example systems', domain='example.test', industry='Software')
            db.add(company)
            db.flush()
        if db.scalar(select(Person).where(Person.full_name == 'Avery Demo')) is None:
            person = Person(full_name='Avery Demo', normalized_name='avery demo', headline='Backend Engineer', location='Bengaluru', summary='Synthetic development fixture; not a real professional.')
            db.add(person)
            db.flush()
            db.add(Employment(person_id=person.id, company_id=company.id, title='Backend Engineer', status='current'))
            db.add(SourceObservation(person_id=person.id, source_type='synthetic_fixture', source_reference='seed_demo.py (fictional example)'))
    print('Synthetic demo data ready. Never use as real professional intelligence.')

if __name__ == '__main__':
    run()
