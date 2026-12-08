from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.models import Company, Employment, Lead, Person, SourceObservation, User
from app.db.session import get_db
from app.main import app
from app.modules.auth.security import hash_password


@pytest.fixture()
def db_session() -> Iterator[Session]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    with TestingSessionLocal() as session:
        user_a = User(
            email="owner@example.com",
            phone="+14155550111",
            password_hash=hash_password("securepass1"),
            full_name="Owner User",
        )
        user_b = User(
            email="other@example.com",
            phone="+14155550112",
            password_hash=hash_password("securepass1"),
            full_name="Other User",
        )
        company = Company(
            name="Example Systems",
            normalized_name="example systems",
            domain="example.test",
            industry="Software",
        )
        session.add_all([user_a, user_b, company])
        session.flush()

        person = Person(
            full_name="Avery Demo",
            normalized_name="avery demo",
            headline="Backend Engineer",
            location="Bengaluru",
            email="avery@example.test",
            phone="+910000000001",
            summary="Synthetic fixture",
        )
        session.add(person)
        session.flush()
        session.add(
            Employment(
                person_id=person.id,
                company_id=company.id,
                title="Backend Engineer",
                status="current",
            )
        )
        session.add(
            SourceObservation(
                person_id=person.id,
                source_type="synthetic_fixture",
                source_reference="test",
            )
        )
        session.commit()
        yield session

    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client(db_session: Session) -> Iterator[TestClient]:
    def override_get_db() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _user_id(db_session: Session, email: str) -> int:
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    return user.id


def _person_id(db_session: Session) -> int:
    person = db_session.scalar(select(Person).where(Person.full_name == "Avery Demo"))
    assert person is not None
    return person.id


def test_add_and_list_leads_for_owner(client: TestClient, db_session: Session):
    owner_id = _user_id(db_session, "owner@example.com")
    person_id = _person_id(db_session)

    created = client.post(
        "/api/v1/leads",
        headers={"X-User-Id": str(owner_id)},
        json={"person_id": person_id},
    )
    assert created.status_code == 201
    assert created.json()["person_id"] == person_id

    listed = client.get("/api/v1/leads", headers={"X-User-Id": str(owner_id)})
    assert listed.status_code == 200
    body = listed.json()
    assert body["total"] == 1
    assert body["items"][0]["id"] == person_id
    assert body["items"][0]["full_name"] == "Avery Demo"
    assert body["items"][0]["current_company"] == "Example Systems"


def test_duplicate_lead_rejected(client: TestClient, db_session: Session):
    owner_id = _user_id(db_session, "owner@example.com")
    person_id = _person_id(db_session)
    headers = {"X-User-Id": str(owner_id)}

    assert client.post("/api/v1/leads", headers=headers, json={"person_id": person_id}).status_code == 201
    duplicate = client.post("/api/v1/leads", headers=headers, json={"person_id": person_id})
    assert duplicate.status_code == 409
    assert "already" in duplicate.json()["detail"].lower()


def test_leads_are_scoped_to_user(client: TestClient, db_session: Session):
    owner_id = _user_id(db_session, "owner@example.com")
    other_id = _user_id(db_session, "other@example.com")
    person_id = _person_id(db_session)

    assert (
        client.post(
            "/api/v1/leads",
            headers={"X-User-Id": str(owner_id)},
            json={"person_id": person_id},
        ).status_code
        == 201
    )

    other_list = client.get("/api/v1/leads", headers={"X-User-Id": str(other_id)})
    assert other_list.status_code == 200
    assert other_list.json()["total"] == 0
    assert other_list.json()["items"] == []

    ids = client.get("/api/v1/leads/person-ids", headers={"X-User-Id": str(owner_id)})
    assert ids.status_code == 200
    assert ids.json()["person_ids"] == [person_id]

    other_ids = client.get("/api/v1/leads/person-ids", headers={"X-User-Id": str(other_id)})
    assert other_ids.json()["person_ids"] == []


def test_leads_require_auth(client: TestClient, db_session: Session):
    person_id = _person_id(db_session)
    assert client.get("/api/v1/leads").status_code == 401
    assert client.post("/api/v1/leads", json={"person_id": person_id}).status_code == 401


def test_add_unknown_person_returns_404(client: TestClient, db_session: Session):
    owner_id = _user_id(db_session, "owner@example.com")
    response = client.post(
        "/api/v1/leads",
        headers={"X-User-Id": str(owner_id)},
        json={"person_id": 99999},
    )
    assert response.status_code == 404


def test_manual_lead_creates_person_and_lead(client: TestClient, db_session: Session):
    owner_id = _user_id(db_session, "owner@example.com")
    response = client.post(
        "/api/v1/leads/manual",
        headers={"X-User-Id": str(owner_id)},
        json={
            "full_name": "Casey Manual",
            "headline": "Account Executive",
            "company": "Northstar Labs",
            "location": "Austin, TX",
            "email": "casey@northstar.test",
            "phone": "+1 (512) 555-0199",
        },
    )
    assert response.status_code == 201
    person_id = response.json()["person_id"]

    person = db_session.scalar(select(Person).where(Person.id == person_id))
    assert person is not None
    assert person.full_name == "Casey Manual"
    assert person.email == "casey@northstar.test"

    listed = client.get("/api/v1/leads", headers={"X-User-Id": str(owner_id)})
    assert listed.status_code == 200
    names = [item["full_name"] for item in listed.json()["items"]]
    assert "Casey Manual" in names

    directory = client.get("/api/v1/people?q=Casey")
    assert directory.status_code == 200
    assert any(item["full_name"] == "Casey Manual" for item in directory.json()["items"])


def test_manual_lead_reuses_existing_email_and_blocks_duplicate(client: TestClient, db_session: Session):
    owner_id = _user_id(db_session, "owner@example.com")
    headers = {"X-User-Id": str(owner_id)}
    payload = {
        "full_name": "Avery Alias",
        "email": "avery@example.test",
        "company": "Example Systems",
    }
    first = client.post("/api/v1/leads/manual", headers=headers, json=payload)
    assert first.status_code == 201
    assert first.json()["person_id"] == _person_id(db_session)

    duplicate = client.post("/api/v1/leads/manual", headers=headers, json=payload)
    assert duplicate.status_code == 409


def test_update_and_delete_owned_lead(client: TestClient, db_session: Session):
    owner_id = _user_id(db_session, "owner@example.com")
    other_id = _user_id(db_session, "other@example.com")
    headers = {"X-User-Id": str(owner_id)}

    created = client.post(
        "/api/v1/leads/manual",
        headers=headers,
        json={
            "full_name": "Edit Target",
            "headline": "Analyst",
            "company": "Orbit Co",
            "email": "edit.target@orbit.test",
        },
    )
    assert created.status_code == 201
    lead_id = created.json()["lead_id"]

    updated = client.patch(
        f"/api/v1/leads/{lead_id}",
        headers=headers,
        json={
            "full_name": "Edit Target Updated",
            "headline": "Senior Analyst",
            "company": "Orbit Co",
            "location": "Denver, CO",
            "email": "edit.target@orbit.test",
            "phone": "+1 (303) 555-0101",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["person"]["full_name"] == "Edit Target Updated"
    assert updated.json()["person"]["headline"] == "Senior Analyst"
    assert updated.json()["person"]["location"] == "Denver, CO"

    forbidden = client.patch(
        f"/api/v1/leads/{lead_id}",
        headers={"X-User-Id": str(other_id)},
        json={"full_name": "Hacker"},
    )
    assert forbidden.status_code == 404

    deleted = client.delete(f"/api/v1/leads/{lead_id}", headers=headers)
    assert deleted.status_code == 204

    listed = client.get("/api/v1/leads", headers=headers)
    names = [item["full_name"] for item in listed.json()["items"]]
    assert "Edit Target Updated" not in names

    # Person remains in the shared directory.
    directory = client.get("/api/v1/people?q=Edit%20Target")
    assert any(item["full_name"] == "Edit Target Updated" for item in directory.json()["items"])

    missing = client.delete(f"/api/v1/leads/{lead_id}", headers=headers)
    assert missing.status_code == 404
