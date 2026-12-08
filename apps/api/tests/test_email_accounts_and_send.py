from collections.abc import Iterator
from datetime import datetime, timezone
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.db.base import Base
from app.db.models import Campaign, CampaignMember, Company, Employment, Lead, Person, User, UserEmailAccount
from app.db.session import get_db
from app.main import app
from app.modules.auth.security import hash_password
from app.modules.email_accounts.crypto import decrypt_secret, encrypt_secret, sign_state, verify_state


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
        user = User(
            email="owner@example.com",
            phone="+14155550111",
            password_hash=hash_password("securepass1"),
            full_name="Owner User",
        )
        company = Company(
            name="Example Systems",
            normalized_name="example systems",
            domain="example.test",
            industry="Software",
        )
        session.add_all([user, company])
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
        person_no_email = Person(
            full_name="No Email",
            normalized_name="no email",
            headline="Ops",
            location="Remote",
            email=None,
        )
        session.add_all([person, person_no_email])
        session.flush()
        session.add(
            Employment(
                person_id=person.id,
                company_id=company.id,
                title="Backend Engineer",
                status="current",
            )
        )
        session.add_all(
            [
                Lead(user_id=user.id, person_id=person.id),
                Lead(user_id=user.id, person_id=person_no_email.id),
            ]
        )
        campaign = Campaign(user_id=user.id, name="Outreach", status="draft", config_version=1)
        session.add(campaign)
        session.flush()
        session.add_all(
            [
                CampaignMember(
                    campaign_id=campaign.id,
                    person_id=person.id,
                    email_subject="Hello Avery",
                    email_body="Quick note for you.",
                    email_status="draft",
                    email_generated_at=datetime.now(timezone.utc),
                ),
                CampaignMember(
                    campaign_id=campaign.id,
                    person_id=person_no_email.id,
                    email_subject="Hello",
                    email_body="Body",
                    email_status="draft",
                ),
            ]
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


@pytest.fixture()
def owner_headers(db_session: Session) -> dict[str, str]:
    user = db_session.scalar(select(User).where(User.email == "owner@example.com"))
    assert user is not None
    return {"X-User-Id": str(user.id)}


@pytest.fixture()
def crypto_key(monkeypatch: pytest.MonkeyPatch) -> str:
    key = "test-token-encryption-key"
    monkeypatch.setattr(settings, "token_encryption_key", key)
    monkeypatch.setattr(settings, "google_oauth_client_id", "google-client")
    monkeypatch.setattr(settings, "google_oauth_client_secret", "google-secret")
    monkeypatch.setattr(settings, "microsoft_oauth_client_id", "ms-client")
    monkeypatch.setattr(settings, "microsoft_oauth_client_secret", "ms-secret")
    monkeypatch.setattr(settings, "web_app_url", "http://localhost:3000")
    monkeypatch.setattr(settings, "oauth_redirect_base_url", "http://localhost:8000")
    return key


def test_token_encryption_round_trip(crypto_key: str):
    token = encrypt_secret(crypto_key, "access-token-value")
    assert decrypt_secret(crypto_key, token) == "access-token-value"
    state = sign_state(crypto_key, {"user_id": 7, "provider": "google"})
    payload = verify_state(crypto_key, state)
    assert payload["user_id"] == 7
    assert payload["provider"] == "google"


def test_oauth_start_requires_auth(client: TestClient, crypto_key: str):
    assert client.get("/api/v1/email-accounts/oauth/google/start").status_code == 401


def test_oauth_start_returns_authorize_url(client: TestClient, owner_headers: dict[str, str], crypto_key: str):
    response = client.get("/api/v1/email-accounts/oauth/google/start", headers=owner_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["provider"] == "google"
    assert "accounts.google.com" in body["authorize_url"]
    assert "state=" in body["authorize_url"]


def test_update_member_email_draft(client: TestClient, db_session: Session, owner_headers: dict[str, str]):
    campaign = db_session.scalar(select(Campaign).where(Campaign.name == "Outreach"))
    member = db_session.scalar(
        select(CampaignMember).where(CampaignMember.campaign_id == campaign.id).order_by(CampaignMember.id.asc())
    )
    assert campaign and member

    response = client.patch(
        f"/api/v1/campaigns/{campaign.id}/members/{member.id}/email",
        headers=owner_headers,
        json={"email_subject": "Updated subject", "email_body": "Updated body text"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["email_subject"] == "Updated subject"
    assert payload["email_body"] == "Updated body text"
    assert payload["email_status"] == "draft"

    db_session.refresh(member)
    assert member.email_subject == "Updated subject"
    assert member.email_body == "Updated body text"


def test_send_skips_without_recipient_email(
    client: TestClient,
    db_session: Session,
    owner_headers: dict[str, str],
    crypto_key: str,
):
    user = db_session.scalar(select(User).where(User.email == "owner@example.com"))
    campaign = db_session.scalar(select(Campaign).where(Campaign.name == "Outreach"))
    assert user and campaign
    db_session.add(
        UserEmailAccount(
            user_id=user.id,
            provider="google",
            email_address="sender@example.com",
            access_token_enc=encrypt_secret(crypto_key, "access"),
            refresh_token_enc=encrypt_secret(crypto_key, "refresh"),
            is_default=True,
        )
    )
    db_session.commit()

    member = db_session.scalar(
        select(CampaignMember)
        .join(Person, Person.id == CampaignMember.person_id)
        .where(CampaignMember.campaign_id == campaign.id, Person.email.is_(None))
    )
    assert member is not None

    response = client.post(
        f"/api/v1/campaigns/{campaign.id}/members/{member.id}/send",
        headers=owner_headers,
        json={},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "skipped"
    assert "no email" in (body["error"] or "").lower()


def test_send_member_success_with_mocked_provider(
    client: TestClient,
    db_session: Session,
    owner_headers: dict[str, str],
    crypto_key: str,
):
    user = db_session.scalar(select(User).where(User.email == "owner@example.com"))
    campaign = db_session.scalar(select(Campaign).where(Campaign.name == "Outreach"))
    member = db_session.scalar(
        select(CampaignMember)
        .join(Person, Person.id == CampaignMember.person_id)
        .where(CampaignMember.campaign_id == campaign.id, Person.email.is_not(None))
    )
    assert user and campaign and member
    db_session.add(
        UserEmailAccount(
            user_id=user.id,
            provider="google",
            email_address="sender@example.com",
            access_token_enc=encrypt_secret(crypto_key, "access"),
            refresh_token_enc=encrypt_secret(crypto_key, "refresh"),
            token_expires_at=datetime.now(timezone.utc).replace(year=2099),
            is_default=True,
        )
    )
    db_session.commit()

    with patch("app.modules.campaigns.send.send_email") as mocked_send:
        response = client.post(
            f"/api/v1/campaigns/{campaign.id}/members/{member.id}/send",
            headers=owner_headers,
            json={},
        )
        assert response.status_code == 200
        assert response.json()["status"] == "sent"
        mocked_send.assert_called_once()

    db_session.refresh(member)
    assert member.email_status == "sent"
    assert member.email_sent_at is not None


def test_bulk_send_counts(
    client: TestClient,
    db_session: Session,
    owner_headers: dict[str, str],
    crypto_key: str,
):
    user = db_session.scalar(select(User).where(User.email == "owner@example.com"))
    campaign = db_session.scalar(select(Campaign).where(Campaign.name == "Outreach"))
    assert user and campaign
    db_session.add(
        UserEmailAccount(
            user_id=user.id,
            provider="microsoft",
            email_address="sender@outlook.test",
            access_token_enc=encrypt_secret(crypto_key, "access"),
            refresh_token_enc=encrypt_secret(crypto_key, "refresh"),
            token_expires_at=datetime.now(timezone.utc).replace(year=2099),
            is_default=True,
        )
    )
    db_session.commit()

    with patch("app.modules.campaigns.send.send_email") as mocked_send:
        response = client.post(f"/api/v1/campaigns/{campaign.id}/send", headers=owner_headers, json={})
        assert response.status_code == 200
        body = response.json()
        assert body["sent_count"] == 1
        assert body["skipped_count"] == 1
        assert body["failed_count"] == 0
        mocked_send.assert_called_once()
