"""Unit and API tests for Day 3 (intent, leads view, review, progress, cancel, XLSX/CSV export)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.models import (
    CampaignContact,
    Company,
    LeadgenCampaign,
    LeadgenCampaignCompany,
    SuppressionEntry,
    User,
)
from app.db.session import get_db
from app.main import app
from app.modules.auth.security import hash_password
from app.modules.leadgen.export import build_leads_csv, sanitize_cell
from app.modules.leadgen.intent import CampaignIntent, normalize_and_validate_intent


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
        session.add_all(
            [
                User(
                    email="owner@example.com",
                    phone="+919876543210",
                    password_hash=hash_password("securepass1"),
                    full_name="Owner",
                ),
                User(
                    email="other@example.com",
                    phone="+919876543211",
                    password_hash=hash_password("securepass1"),
                    full_name="Other",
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


def test_intent_validation_cases() -> None:
    # 1. Complete prompt
    i1, note1 = normalize_and_validate_intent(
        CampaignIntent(industry="Engineering colleges", location="Karnataka", role="Principal", target_count=50)
    )
    assert i1.clarification_needed is None and i1.target_count == 50 and note1 is None

    # 2. Missing location -> clarification
    i2, _ = normalize_and_validate_intent(CampaignIntent(industry="Manufacturing", location=None, role="Plant Head"))
    assert i2.clarification_needed is not None

    # 3. Missing role -> defaults to "decision maker"
    i3, note3 = normalize_and_validate_intent(CampaignIntent(industry="Hospitals", location="Mysuru", role=None))
    assert i3.clarification_needed is None and i3.role == "decision maker" and note3 is not None

    # 4. Vague prompt -> clarification
    i4, _ = normalize_and_validate_intent(CampaignIntent())
    assert i4.clarification_needed is not None

    # 5. target_count clamps to max_companies
    i5, _ = normalize_and_validate_intent(
        CampaignIntent(industry="SaaS", location="Pune", role="CTO", target_count=999999),
        max_companies=500,
    )
    assert i5.target_count == 500


def test_spreadsheet_injection_protection() -> None:
    assert sanitize_cell("=CMD|' /C calc'!A0") == "'=CMD|' /C calc'!A0"
    assert sanitize_cell("+12345") == "'+12345"
    assert sanitize_cell("-12345") == "'-12345"
    assert sanitize_cell("@SUM(A1)") == "'@SUM(A1)"
    assert sanitize_cell("Normal text") == "Normal text"

    csv_text = build_leads_csv(
        [
            {
                "company": {"name": "=EVIL()", "domain": "evil.test"},
                "contact": {"name": "+Bad Name", "contact_type": "person", "email": "a@b.test"},
                "confidence": 0.9,
                "source_kind": "website",
                "source_url": "https://evil.test",
                "evidence_snippet": "@mention",
                "review_status": "new",
            }
        ]
    )
    assert "'=EVIL()" in csv_text
    assert "'+Bad Name" in csv_text
    assert "'@mention" in csv_text


def test_leads_filters_review_progress_cancel_and_permissions(
    db_session: Session,
    client: TestClient,
) -> None:
    owner = db_session.scalar(select(User).where(User.email == "owner@example.com"))
    other = db_session.scalar(select(User).where(User.email == "other@example.com"))
    assert owner is not None and other is not None
    h_owner = {"X-User-Id": str(owner.id)}
    h_other = {"X-User-Id": str(other.id)}

    camp = LeadgenCampaign(
        industry="Manufacturing",
        location="Bangalore",
        role="Plant Head",
        status="discovering",
        created_by=owner.id,
    )
    c1 = Company(name="Acme Precision", normalized_name="acme precision", domain="acme.in")
    c2 = Company(name="Beta Tooling", normalized_name="beta tooling", domain="beta.in")
    c_sup = Company(name="Suppressed Co", normalized_name="suppressed", domain="suppressed.test")
    db_session.add_all([camp, c1, c2, c_sup])
    db_session.flush()
    db_session.add_all(
        [
            LeadgenCampaignCompany(campaign_id=camp.id, company_id=c1.id, status="accepted"),
            LeadgenCampaignCompany(campaign_id=camp.id, company_id=c2.id, status="accepted"),
            CampaignContact(
                campaign_id=camp.id,
                company_id=c1.id,
                name="Ravi Kumar",
                name_key="ravi kumar",
                title="Plant Head",
                role_score=0.95,
                contact_type="person",
                email="ravi@acme.in",
                email_type="found",
                source_kind="website",
                source_url="https://acme.in/team",
                evidence_snippet="Ravi Kumar - Plant Head",
                confidence=0.9,
                status="selected",
                review_status="new",
            ),
            CampaignContact(
                campaign_id=camp.id,
                company_id=c2.id,
                name=None,
                name_key="",
                title="company contact only",
                role_score=0.0,
                contact_type="company",
                phone="+918022223333",
                phone_type="company",
                source_kind="directory",
                source_url="https://beta.in",
                evidence_snippet="Company fallback",
                confidence=0.45,
                status="selected",
                review_status="new",
            ),
            CampaignContact(
                campaign_id=camp.id,
                company_id=c_sup.id,
                name="Hidden Person",
                name_key="hidden person",
                contact_type="person",
                source_kind="website",
                source_url="https://suppressed.test",
                evidence_snippet="Hidden",
                confidence=0.9,
                status="selected",
                review_status="new",
            ),
            SuppressionEntry(kind="domain", value="suppressed.test"),
        ]
    )
    db_session.commit()

    # Cross-user access blocked
    assert client.get(f"/api/v1/leadgen/campaigns/{camp.id}/leads", headers=h_other).status_code == 403

    # Leads list excludes suppressed
    r = client.get(f"/api/v1/leadgen/campaigns/{camp.id}/leads", headers=h_owner)
    assert r.status_code == 200
    assert r.json()["total"] == 2

    # Filter by has_email
    r_em = client.get(f"/api/v1/leadgen/campaigns/{camp.id}/leads?has_email=true", headers=h_owner)
    assert r_em.json()["total"] == 1
    lead_id = r_em.json()["items"][0]["id"]

    # Review single lead
    r_rev = client.patch(
        f"/api/v1/leadgen/campaigns/{camp.id}/leads/{lead_id}",
        headers=h_owner,
        json={"review_status": "approved"},
    )
    assert r_rev.status_code == 200 and r_rev.json()["review_status"] == "approved"

    # Summary reflects approval
    r_sum = client.get(f"/api/v1/leadgen/campaigns/{camp.id}/leads/summary", headers=h_owner)
    assert r_sum.json()["approved"] == 1
    assert r_sum.json()["company_only"] == 1

    # Progress & cancel
    r_prog = client.get(f"/api/v1/leadgen/campaigns/{camp.id}/progress", headers=h_owner)
    assert r_prog.status_code == 200 and r_prog.json()["leads_so_far"] == 3

    r_cancel = client.post(f"/api/v1/leadgen/campaigns/{camp.id}/cancel", headers=h_owner)
    assert r_cancel.status_code == 200 and r_cancel.json()["status"] == "cancelled"

    # CSV export excludes suppressed
    r_csv = client.get(f"/api/v1/leadgen/campaigns/{camp.id}/export.csv", headers=h_owner)
    assert r_csv.status_code == 200
    assert "Ravi Kumar" in r_csv.text
    assert "suppressed.test" not in r_csv.text


def test_import_discovered_into_outreach_campaign_is_idempotent(
    db_session: Session,
    client: TestClient,
) -> None:
    from app.db.models import Campaign, CampaignMember, Lead

    owner = db_session.scalar(select(User).where(User.email == "owner@example.com"))
    assert owner is not None
    h_owner = {"X-User-Id": str(owner.id)}

    outreach = Campaign(user_id=owner.id, name="Q1 Outreach")
    disc = LeadgenCampaign(industry="Manufacturing", location="Bangalore", role="Plant Head", created_by=owner.id)
    c1 = Company(name="Apex Precision", normalized_name="apex precision", domain="apex.in")
    c2 = Company(name="NoMail Co", normalized_name="nomail", domain="nomail.in")
    c_sup = Company(name="OptOut Co", normalized_name="optout", domain="optout.test")
    db_session.add_all([outreach, disc, c1, c2, c_sup])
    db_session.flush()

    ct1 = CampaignContact(
        campaign_id=disc.id,
        company_id=c1.id,
        name="Suresh Nair",
        name_key="suresh nair",
        title="Plant Head",
        contact_type="person",
        email="suresh@apex.in",
        email_type="found",
        source_kind="website",
        source_url="https://apex.in/team",
        evidence_snippet="Suresh Nair, Plant Head",
        confidence=0.9,
        status="selected",
        review_status="approved",
    )
    ct2 = CampaignContact(
        campaign_id=disc.id,
        company_id=c2.id,
        name="No Email Lead",
        name_key="no email lead",
        contact_type="person",
        email=None,
        source_kind="serp_linkedin",
        source_url="https://linkedin.com/in/noemail",
        evidence_snippet="No email",
        confidence=0.6,
        status="selected",
        review_status="approved",
    )
    ct_sup = CampaignContact(
        campaign_id=disc.id,
        company_id=c_sup.id,
        name="Blocked Person",
        name_key="blocked person",
        contact_type="person",
        email="hi@optout.test",
        source_kind="website",
        source_url="https://optout.test",
        evidence_snippet="Blocked",
        confidence=0.8,
        status="selected",
        review_status="approved",
    )
    db_session.add_all([ct1, ct2, ct_sup, SuppressionEntry(kind="domain", value="optout.test")])
    db_session.commit()

    # First import: 1 imported, 1 no email, 1 suppressed
    r1 = client.post(
        f"/api/v1/campaigns/{outreach.id}/import-discovered",
        headers=h_owner,
        json={"discovery_campaign_id": disc.id, "only_approved": True, "require_email": True},
    )
    assert r1.status_code == 200
    assert r1.json() == {
        "imported": 1,
        "skipped_no_email": 1,
        "skipped_duplicate": 0,
        "skipped_suppressed": 1,
    }

    # Second import with explicit lead_ids: idempotent duplicate skip
    r2 = client.post(
        f"/api/v1/campaigns/{outreach.id}/import-discovered",
        headers=h_owner,
        json={"discovery_campaign_id": disc.id, "lead_ids": [ct1.id], "require_email": True},
    )
    assert r2.status_code == 200
    assert r2.json()["imported"] == 0 and r2.json()["skipped_duplicate"] == 1

    # Person, Lead, CampaignMember, and back-link all exist
    db_session.refresh(ct1)
    assert ct1.person_id is not None
    assert db_session.scalar(select(Lead).where(Lead.user_id == owner.id, Lead.person_id == ct1.person_id)) is not None
    assert db_session.scalar(
        select(CampaignMember).where(CampaignMember.campaign_id == outreach.id, CampaignMember.person_id == ct1.person_id)
    ) is not None
