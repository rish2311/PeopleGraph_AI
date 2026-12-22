"""Tests for Python/Gemini personalized outreach email generation."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.db.base import Base
from app.db.models import (
    Campaign,
    CampaignContact,
    CampaignExecution,
    CampaignMember,
    Company,
    Employment,
    FetchCache,
    Person,
    User,
)
from app.modules.auth.security import hash_password
from app.modules.campaigns.email_generator import (
    GeneratedEmailSchema,
    generate_email_for_execution_async,
)
from app.modules.campaigns.executions import _should_use_gemini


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
        yield session
    Base.metadata.drop_all(bind=engine)


def test_should_use_gemini_switch() -> None:
    assert _should_use_gemini(Settings(email_generation_provider="gemini")) is True
    assert _should_use_gemini(Settings(email_generation_provider="n8n")) is False
    assert (
        _should_use_gemini(
            Settings(email_generation_provider="auto", gemini_api_key="k", n8n_webhook_url="")
        )
        is True
    )
    assert (
        _should_use_gemini(
            Settings(
                email_generation_provider="auto",
                gemini_api_key="",
                n8n_webhook_url="https://n8n.example/hook",
            )
        )
        is False
    )


def test_generate_email_uses_cached_discovery_context(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = User(
        email="sender@example.com",
        phone="+919999999999",
        password_hash=hash_password("pass12345"),
        full_name="Alex Sender",
    )
    company = Company(
        name="Apex CNC",
        normalized_name="apex cnc",
        domain="apexcnc.in",
        website="https://apexcnc.in",
        industry="Manufacturing",
    )
    person = Person(
        full_name="Ravi Kumar",
        normalized_name="ravi kumar",
        headline="Plant Head",
        email="ravi@apexcnc.in",
    )
    db_session.add_all([user, company, person])
    db_session.flush()
    db_session.add(Employment(person_id=person.id, company_id=company.id, title="Plant Head", status="current"))
    db_session.add(
        FetchCache(
            url="https://apexcnc.in",
            final_url="https://apexcnc.in",
            status=200,
            text_content="Apex CNC manufactures precision aerospace components in Peenya, Bangalore.",
        )
    )
    db_session.add(
        CampaignContact(
            campaign_id=1,
            company_id=company.id,
            person_id=person.id,
            name="Ravi Kumar",
            name_key="ravi kumar",
            title="Plant Head",
            contact_type="person",
            email="ravi@apexcnc.in",
            source_kind="website",
            source_url="https://apexcnc.in/team",
            evidence_snippet="Ravi Kumar serves as Plant Head at Apex CNC.",
            confidence=0.9,
            status="selected",
        )
    )
    campaign = Campaign(
        user_id=user.id,
        name="Bangalore CNC Outreach",
        objective="book_demo",
        product_service_context="AI lead discovery",
        value_proposition="Find verified decision-makers faster",
        tone_style="friendly",
    )
    db_session.add(campaign)
    db_session.flush()
    member = CampaignMember(campaign_id=campaign.id, person_id=person.id)
    db_session.add(member)
    db_session.flush()
    execution = CampaignExecution(
        id="exec-test-1",
        campaign_id=campaign.id,
        member_id=member.id,
        person_id=person.id,
        user_id=user.id,
        idempotency_key="idem-1",
        status="generating",
        config_version=1,
        config_snapshot={"name": campaign.name, "objective": "book_demo", "tone_style": "friendly"},
    )
    db_session.add(execution)
    db_session.commit()

    captured_prompt: dict[str, str] = {}

    async def fake_structured(prompt: str, schema, **kwargs):
        captured_prompt["text"] = prompt
        return GeneratedEmailSchema(
            subject="Quick idea for Apex CNC's Peenya operations",
            body="Hi Ravi,\n\nSaw Apex CNC's precision aerospace work in Peenya. Worth a quick 10-minute chat?\n\nBest,\nAlex",
            personalization_rationale="Referenced Peenya aerospace manufacturing from website.",
            research_summary="Apex CNC makes precision aerospace components in Bangalore.",
        )

    import app.modules.campaigns.email_generator as eg

    monkeypatch.setattr(eg, "structured", fake_structured)
    result = asyncio.run(generate_email_for_execution_async(db_session, execution))
    assert "Apex CNC" in result.subject
    assert "Peenya" in captured_prompt["text"]
    assert "Ravi Kumar serves as Plant Head" in captured_prompt["text"]
    assert execution.research_sources is not None and len(execution.research_sources) == 2
