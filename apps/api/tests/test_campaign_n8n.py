from collections.abc import Iterator
from contextlib import contextmanager
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.db.base import Base
from app.db.models import CampaignExecution, Company, Employment, Lead, Person, User
from app.db.session import get_db
from app.main import app
from app.modules.auth.security import hash_password
from app.modules.n8n.client import N8nDispatchError, N8nDispatchResult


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
def client(db_session: Session, monkeypatch) -> Iterator[TestClient]:
    def override_get_db() -> Iterator[Session]:
        yield db_session

    @contextmanager
    def shared_session():
        yield db_session

    # Background/single dispatch should reuse the in-memory test session.
    monkeypatch.setattr("app.modules.campaigns.executions.SessionLocal", shared_session)

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def n8n_settings(monkeypatch):
    monkeypatch.setattr(settings, "n8n_webhook_url", "https://n8n.example.test/webhook/outreach")
    monkeypatch.setattr(settings, "n8n_webhook_secret", "dispatch-secret")
    monkeypatch.setattr(settings, "n8n_callback_secret", "callback-secret")
    monkeypatch.setattr(settings, "n8n_public_api_base_url", "http://localhost:8000")
    monkeypatch.setattr(settings, "n8n_dispatch_max_attempts", 2)
    monkeypatch.setattr(settings, "n8n_bulk_concurrency", 2)


def _user_id(db_session: Session, email: str) -> int:
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    return user.id


def _person_id(db_session: Session) -> int:
    person = db_session.scalar(select(Person).where(Person.full_name == "Avery Demo"))
    assert person is not None
    return person.id


def test_generate_email_dispatches_to_n8n(client: TestClient, db_session: Session, monkeypatch):
    owner_id = _user_id(db_session, "owner@example.com")
    headers = {"X-User-Id": str(owner_id)}
    person_id = _person_id(db_session)

    campaign_id = client.post(
        "/api/v1/campaigns",
        headers=headers,
        json={
            "name": "Ops",
            "system_prompt": "Be brief.",
            "objective": "book_demo",
            "tone_style": "professional",
            "email_length": "short",
            "personalization_instructions": "Mention their company.",
        },
    ).json()["id"]
    member_id = client.post(
        f"/api/v1/campaigns/{campaign_id}/members",
        headers=headers,
        json={"person_id": person_id},
    ).json()["member_id"]

    mock_client = MagicMock()
    mock_client.dispatch.return_value = N8nDispatchResult(accepted=True, n8n_execution_ref="n8n-1")
    monkeypatch.setattr("app.modules.campaigns.executions.N8nClient", lambda cfg: mock_client)

    generated = client.post(
        f"/api/v1/campaigns/{campaign_id}/members/{member_id}/generate-email",
        headers=headers,
    )
    assert generated.status_code == 200
    body = generated.json()
    assert body["status"] == "dispatched"
    assert body["config_version"] == 1
    assert body["n8n_execution_ref"] == "n8n-1"
    mock_client.dispatch.assert_called_once()
    payload = mock_client.dispatch.call_args.args[0]
    assert payload["execution"]["campaign_id"] == campaign_id
    assert payload["execution"]["member_id"] == member_id
    assert payload["system_prompt"] == "Be brief."
    assert payload["campaign_config"]["system_prompt"] == "Be brief."
    assert payload["campaign_config"]["objective"] == "book_demo"
    assert payload["campaign_config"]["tone_style"] == "professional"
    assert payload["campaign_config"]["tone"] == "professional"
    assert payload["campaign_config"]["email_length"] == "short"
    assert payload["campaign"]["system_prompt"] == "Be brief."
    assert payload["lead"]["email"] == "avery@example.test"
    assert payload["settings"]["generate_draft_only"] is True
    assert payload["settings"]["system_prompt_source"] == "campaign"


def test_missing_system_prompt_uses_platform_default(client: TestClient, db_session: Session, monkeypatch):
    owner_id = _user_id(db_session, "owner@example.com")
    headers = {"X-User-Id": str(owner_id)}
    person_id = _person_id(db_session)
    campaign_id = client.post(
        "/api/v1/campaigns",
        headers=headers,
        json={"name": "No Prompt", "tone_style": "friendly"},
    ).json()["id"]
    member_id = client.post(
        f"/api/v1/campaigns/{campaign_id}/members",
        headers=headers,
        json={"person_id": person_id},
    ).json()["member_id"]

    mock_client = MagicMock()
    mock_client.dispatch.return_value = N8nDispatchResult(accepted=True, n8n_execution_ref="n8n-default")
    monkeypatch.setattr("app.modules.campaigns.executions.N8nClient", lambda cfg: mock_client)

    response = client.post(
        f"/api/v1/campaigns/{campaign_id}/members/{member_id}/generate-email",
        headers=headers,
    )
    assert response.status_code == 200
    payload = mock_client.dispatch.call_args.args[0]
    assert payload["system_prompt"] == settings.n8n_default_system_prompt
    assert payload["campaign_config"]["system_prompt"] in (None, "")
    assert payload["campaign_config"]["tone_style"] == "friendly"
    assert payload["settings"]["system_prompt_source"] == "platform_default"


def test_bulk_run_queues_without_sync_wait(client: TestClient, db_session: Session, monkeypatch):
    owner_id = _user_id(db_session, "owner@example.com")
    headers = {"X-User-Id": str(owner_id)}
    person_id = _person_id(db_session)
    campaign_id = client.post(
        "/api/v1/campaigns",
        headers=headers,
        json={"name": "Bulk", "system_prompt": "Prompt"},
    ).json()["id"]
    client.post(
        f"/api/v1/campaigns/{campaign_id}/members",
        headers=headers,
        json={"person_id": person_id},
    )

    calls: list[str] = []

    def fake_dispatch(execution_ids, cfg=None):
        calls.extend(execution_ids)

    monkeypatch.setattr(
        "app.modules.campaigns.router.dispatch_executions_concurrently",
        fake_dispatch,
    )

    ran = client.post(f"/api/v1/campaigns/{campaign_id}/run", headers=headers, json={})
    assert ran.status_code == 200
    body = ran.json()
    assert body["queued_count"] == 1
    assert len(body["execution_ids"]) == 1
    assert body["status"] == "active"
    assert calls == body["execution_ids"]


def test_duplicate_in_flight_blocked_unless_forced(client: TestClient, db_session: Session, monkeypatch):
    owner_id = _user_id(db_session, "owner@example.com")
    headers = {"X-User-Id": str(owner_id)}
    person_id = _person_id(db_session)
    campaign_id = client.post(
        "/api/v1/campaigns",
        headers=headers,
        json={"name": "Dup", "system_prompt": "Prompt"},
    ).json()["id"]
    member_id = client.post(
        f"/api/v1/campaigns/{campaign_id}/members",
        headers=headers,
        json={"person_id": person_id},
    ).json()["member_id"]

    mock_client = MagicMock()
    mock_client.dispatch.return_value = N8nDispatchResult(accepted=True, n8n_execution_ref="n8n-1")
    monkeypatch.setattr("app.modules.campaigns.executions.N8nClient", lambda cfg: mock_client)

    first = client.post(
        f"/api/v1/campaigns/{campaign_id}/members/{member_id}/generate-email",
        headers=headers,
    )
    assert first.status_code == 200
    first_id = first.json()["id"]
    second = client.post(
        f"/api/v1/campaigns/{campaign_id}/members/{member_id}/generate-email",
        headers=headers,
    )
    assert second.status_code == 409

    regenerated = client.post(
        f"/api/v1/campaigns/{campaign_id}/members/{member_id}/generate-email?force=true",
        headers=headers,
    )
    assert regenerated.status_code == 200
    assert regenerated.json()["id"] != first_id
    old = db_session.get(CampaignExecution, first_id)
    assert old is not None
    assert old.status == "failed"
    assert old.error_code == "superseded"


def test_unauthorized_and_cross_tenant(client: TestClient, db_session: Session, monkeypatch):
    owner_id = _user_id(db_session, "owner@example.com")
    other_id = _user_id(db_session, "other@example.com")
    person_id = _person_id(db_session)
    headers = {"X-User-Id": str(owner_id)}

    campaign_id = client.post(
        "/api/v1/campaigns",
        headers=headers,
        json={"name": "Owned", "system_prompt": "Prompt"},
    ).json()["id"]
    member_id = client.post(
        f"/api/v1/campaigns/{campaign_id}/members",
        headers=headers,
        json={"person_id": person_id},
    ).json()["member_id"]

    assert client.post(
        f"/api/v1/campaigns/{campaign_id}/members/{member_id}/generate-email",
    ).status_code == 401

    assert (
        client.post(
            f"/api/v1/campaigns/{campaign_id}/members/{member_id}/generate-email",
            headers={"X-User-Id": str(other_id)},
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/campaigns/{campaign_id}/executions",
            headers={"X-User-Id": str(other_id)},
        ).status_code
        == 404
    )


def test_dispatch_failure_marks_failed(client: TestClient, db_session: Session, monkeypatch):
    owner_id = _user_id(db_session, "owner@example.com")
    headers = {"X-User-Id": str(owner_id)}
    person_id = _person_id(db_session)
    campaign_id = client.post(
        "/api/v1/campaigns",
        headers=headers,
        json={"name": "Fail", "system_prompt": "Prompt"},
    ).json()["id"]
    member_id = client.post(
        f"/api/v1/campaigns/{campaign_id}/members",
        headers=headers,
        json={"person_id": person_id},
    ).json()["member_id"]

    mock_client = MagicMock()
    mock_client.dispatch.side_effect = N8nDispatchError("down", retryable=False, status_code=400)
    monkeypatch.setattr("app.modules.campaigns.executions.N8nClient", lambda cfg: mock_client)

    response = client.post(
        f"/api/v1/campaigns/{campaign_id}/members/{member_id}/generate-email",
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["status"] == "failed"
    assert response.json()["retryable"] is False


def test_callback_success_failure_and_idempotency(client: TestClient, db_session: Session, monkeypatch):
    owner_id = _user_id(db_session, "owner@example.com")
    headers = {"X-User-Id": str(owner_id)}
    person_id = _person_id(db_session)
    campaign_id = client.post(
        "/api/v1/campaigns",
        headers=headers,
        json={"name": "Cb", "system_prompt": "Prompt"},
    ).json()["id"]
    member_id = client.post(
        f"/api/v1/campaigns/{campaign_id}/members",
        headers=headers,
        json={"person_id": person_id},
    ).json()["member_id"]

    mock_client = MagicMock()
    mock_client.dispatch.return_value = N8nDispatchResult(accepted=True, n8n_execution_ref="n8n-9")
    monkeypatch.setattr("app.modules.campaigns.executions.N8nClient", lambda cfg: mock_client)

    execution = client.post(
        f"/api/v1/campaigns/{campaign_id}/members/{member_id}/generate-email",
        headers=headers,
    ).json()
    execution_id = execution["id"]

    assert client.post(
        "/api/v1/webhooks/n8n/campaign-executions",
        json={
            "execution_id": execution_id,
            "campaign_id": campaign_id,
            "member_id": member_id,
            "lead_id": person_id,
            "status": "draft_generated",
            "email_subject": "Hello Avery",
            "email_body": "Would love to connect.",
            "personalization_rationale": "Referenced current role.",
            "research_summary": "SaaS ops team.",
            "research_sources": [{"title": "Site", "url": "https://example.test"}],
        },
    ).status_code == 401

    ok = client.post(
        "/api/v1/webhooks/n8n/campaign-executions",
        headers={"Authorization": "Bearer callback-secret"},
        json={
            "execution_id": execution_id,
            "campaign_id": campaign_id,
            "member_id": member_id,
            "lead_id": person_id,
            "status": "draft_generated",
            "email_subject": "Hello Avery",
            "email_body": "Would love to connect.",
            "personalization_rationale": "Referenced current role.",
            "research_summary": "SaaS ops team.",
            "research_sources": [{"title": "Site", "url": "https://example.test"}],
            "n8n_execution_ref": "n8n-9",
        },
    )
    assert ok.status_code == 200
    assert ok.json()["status"] == "draft_generated"
    assert ok.json()["email_subject"] == "Hello Avery"

    detail = client.get(f"/api/v1/campaigns/{campaign_id}", headers=headers)
    member = detail.json()["members"][0]
    assert member["email_subject"] == "Hello Avery"
    assert member["email_status"] == "draft"
    assert member["latest_execution_id"] == execution_id

    # Duplicate success callback is idempotent.
    dup = client.post(
        "/api/v1/webhooks/n8n/campaign-executions",
        headers={"X-Webhook-Secret": "callback-secret"},
        json={
            "execution_id": execution_id,
            "status": "draft_generated",
            "email_subject": "Hello Avery",
            "email_body": "Would love to connect.",
        },
    )
    assert dup.status_code == 200
    assert (
        db_session.scalars(select(CampaignExecution).where(CampaignExecution.id == execution_id)).one().email_subject
        == "Hello Avery"
    )

    # Config snapshot preserved after campaign edit.
    patched = client.patch(
        f"/api/v1/campaigns/{campaign_id}",
        headers=headers,
        json={"system_prompt": "Updated prompt"},
    )
    assert patched.status_code == 200
    assert patched.json()["config_version"] == 2
    execution_row = db_session.get(CampaignExecution, execution_id)
    assert execution_row is not None
    assert execution_row.config_snapshot["system_prompt"] == "Prompt"
    assert execution_row.config_version == 1

    # Re-dispatch of the same execution must still use the frozen snapshot prompt.
    from app.modules.campaigns.executions import build_dispatch_payload

    redispatched = build_dispatch_payload(db_session, execution_row, settings)
    assert redispatched["system_prompt"] == "Prompt"
    assert redispatched["campaign_config"]["system_prompt"] == "Prompt"
    assert redispatched["campaign_config"]["config_version"] == 1
    assert "Updated prompt" not in redispatched["system_prompt"]


def test_callback_failure_and_mismatch(client: TestClient, db_session: Session, monkeypatch):
    owner_id = _user_id(db_session, "owner@example.com")
    headers = {"X-User-Id": str(owner_id)}
    person_id = _person_id(db_session)
    campaign_id = client.post(
        "/api/v1/campaigns",
        headers=headers,
        json={"name": "FailCb", "system_prompt": "Prompt"},
    ).json()["id"]
    member_id = client.post(
        f"/api/v1/campaigns/{campaign_id}/members",
        headers=headers,
        json={"person_id": person_id},
    ).json()["member_id"]

    mock_client = MagicMock()
    mock_client.dispatch.return_value = N8nDispatchResult(accepted=True)
    monkeypatch.setattr("app.modules.campaigns.executions.N8nClient", lambda cfg: mock_client)
    execution_id = client.post(
        f"/api/v1/campaigns/{campaign_id}/members/{member_id}/generate-email",
        headers=headers,
    ).json()["id"]

    mismatch = client.post(
        "/api/v1/webhooks/n8n/campaign-executions",
        headers={"Authorization": "Bearer callback-secret"},
        json={
            "execution_id": execution_id,
            "campaign_id": campaign_id + 99,
            "status": "failed",
            "error_message": "boom",
        },
    )
    assert mismatch.status_code == 400

    failed = client.post(
        "/api/v1/webhooks/n8n/campaign-executions",
        headers={"Authorization": "Bearer callback-secret"},
        json={
            "execution_id": execution_id,
            "campaign_id": campaign_id,
            "member_id": member_id,
            "lead_id": person_id,
            "status": "failed",
            "error_code": "research_timeout",
            "error_message": "Research timed out",
            "retryable": True,
        },
    )
    assert failed.status_code == 200
    assert failed.json()["status"] == "failed"
    assert failed.json()["retryable"] is True
