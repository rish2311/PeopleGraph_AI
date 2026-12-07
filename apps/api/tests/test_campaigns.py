from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.models import Campaign, CampaignMember, Company, Employment, Lead, Person, User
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
        session.add(Lead(user_id=user_a.id, person_id=person.id))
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


def test_create_list_and_scope_campaigns(client: TestClient, db_session: Session):
    owner_id = _user_id(db_session, "owner@example.com")
    other_id = _user_id(db_session, "other@example.com")
    headers = {"X-User-Id": str(owner_id)}

    created = client.post(
        "/api/v1/campaigns",
        headers=headers,
        json={
            "name": "Q1 Outreach",
            "description": "Warm intros",
            "objective": "book_demo",
            "target_audience": "Ops managers at SaaS companies",
            "system_prompt": "Research each lead and write a concise note.",
            "tone_style": "professional",
            "personalization_instructions": "Mention their current company.",
            "email_length": "medium",
            "call_to_action": "Book a 20-minute demo",
            "email_sending_mode": "require_approval",
            "status": "active",
        },
    )
    assert created.status_code == 201
    body = created.json()
    assert body["name"] == "Q1 Outreach"
    assert body["status"] == "active"
    assert body["objective"] == "book_demo"
    assert body["tone_style"] == "professional"
    assert body["email_length"] == "medium"
    assert body["email_sending_mode"] == "require_approval"
    assert body["member_count"] == 0
    campaign_id = body["id"]

    listed = client.get("/api/v1/campaigns", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["id"] == campaign_id
    assert listed.json()["items"][0]["objective"] == "book_demo"

    other_list = client.get("/api/v1/campaigns", headers={"X-User-Id": str(other_id)})
    assert other_list.status_code == 200
    assert other_list.json()["total"] == 0


def test_add_lead_member_and_reject_non_lead(client: TestClient, db_session: Session):
    owner_id = _user_id(db_session, "owner@example.com")
    other_id = _user_id(db_session, "other@example.com")
    person_id = _person_id(db_session)
    headers = {"X-User-Id": str(owner_id)}

    campaign = client.post(
        "/api/v1/campaigns",
        headers=headers,
        json={"name": "Launch"},
    ).json()
    campaign_id = campaign["id"]

    added = client.post(
        f"/api/v1/campaigns/{campaign_id}/members",
        headers=headers,
        json={"person_id": person_id},
    )
    assert added.status_code == 201
    member_id = added.json()["member_id"]

    detail = client.get(f"/api/v1/campaigns/{campaign_id}", headers=headers)
    assert detail.status_code == 200
    payload = detail.json()
    assert payload["campaign"]["member_count"] == 1
    assert payload["members"][0]["id"] == person_id
    assert payload["members"][0]["member_id"] == member_id
    assert payload["members"][0]["current_company"] == "Example Systems"

    duplicate = client.post(
        f"/api/v1/campaigns/{campaign_id}/members",
        headers=headers,
        json={"person_id": person_id},
    )
    assert duplicate.status_code == 409

    # Other user has no lead for this person.
    other_campaign = client.post(
        "/api/v1/campaigns",
        headers={"X-User-Id": str(other_id)},
        json={"name": "Other"},
    ).json()
    rejected = client.post(
        f"/api/v1/campaigns/{other_campaign['id']}/members",
        headers={"X-User-Id": str(other_id)},
        json={"person_id": person_id},
    )
    assert rejected.status_code == 400
    assert "leads" in rejected.json()["detail"].lower()


def test_update_remove_member_and_delete_campaign(client: TestClient, db_session: Session):
    owner_id = _user_id(db_session, "owner@example.com")
    other_id = _user_id(db_session, "other@example.com")
    person_id = _person_id(db_session)
    headers = {"X-User-Id": str(owner_id)}

    campaign_id = client.post(
        "/api/v1/campaigns",
        headers=headers,
        json={"name": "Delete Me"},
    ).json()["id"]

    member_id = client.post(
        f"/api/v1/campaigns/{campaign_id}/members",
        headers=headers,
        json={"person_id": person_id},
    ).json()["member_id"]

    updated = client.patch(
        f"/api/v1/campaigns/{campaign_id}",
        headers=headers,
        json={
            "name": "Updated Name",
            "status": "archived",
            "objective": "partnership",
            "tone_style": "friendly",
            "email_sending_mode": "automatic",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Updated Name"
    assert updated.json()["status"] == "archived"
    assert updated.json()["objective"] == "partnership"
    assert updated.json()["tone_style"] == "friendly"
    assert updated.json()["email_sending_mode"] == "automatic"
    assert updated.json()["member_count"] == 1

    forbidden = client.patch(
        f"/api/v1/campaigns/{campaign_id}",
        headers={"X-User-Id": str(other_id)},
        json={"name": "Hacked"},
    )
    assert forbidden.status_code == 404

    removed = client.delete(
        f"/api/v1/campaigns/{campaign_id}/members/{member_id}",
        headers=headers,
    )
    assert removed.status_code == 204
    assert (
        db_session.scalar(select(CampaignMember).where(CampaignMember.id == member_id)) is None
    )

    deleted = client.delete(f"/api/v1/campaigns/{campaign_id}", headers=headers)
    assert deleted.status_code == 204
    assert db_session.scalar(select(Campaign).where(Campaign.id == campaign_id)) is None


def test_campaigns_require_auth(client: TestClient):
    assert client.get("/api/v1/campaigns").status_code == 401
    assert client.post("/api/v1/campaigns", json={"name": "Nope"}).status_code == 401


def test_run_requires_members(client: TestClient, db_session: Session):
    owner_id = _user_id(db_session, "owner@example.com")
    headers = {"X-User-Id": str(owner_id)}

    campaign_id = client.post(
        "/api/v1/campaigns",
        headers=headers,
        json={"name": "Email Run", "system_prompt": "Be concise."},
    ).json()["id"]

    empty_run = client.post(f"/api/v1/campaigns/{campaign_id}/run", headers=headers)
    assert empty_run.status_code == 400
    assert "lead" in empty_run.json()["detail"].lower()
