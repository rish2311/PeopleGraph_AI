"""Unit and API tests for Day 2 decision-maker (contact) discovery."""

from __future__ import annotations

import asyncio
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
from app.modules.leadgen.contacts.emails import (
    check_mx,
    classify_found_email,
    detect_email_pattern,
    infer_email,
    is_generic_email,
)
from app.modules.leadgen.contacts.extract import (
    ExtractedPerson,
    PageExtraction,
    decode_cfemail,
    deobfuscate_emails,
    validate_extraction,
)
from app.modules.leadgen.contacts.fallback import build_company_fallback
from app.modules.leadgen.contacts.pages import rank_candidate_urls
from app.modules.leadgen.contacts.pipeline import run_contact_find
from app.modules.leadgen.contacts.rank import compute_confidence, normalize_title
from app.modules.leadgen.contacts.serp_people import (
    SnippetPerson,
    build_serp_people_queries,
    same_company_gate,
)
from app.modules.leadgen.fetcher import FetchResult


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
        session.add(
            User(
                email="contacts@example.com",
                phone="+919876543210",
                password_hash=hash_password("securepass1"),
                full_name="Contacts Tester",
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


# --- Task 2: Page selector ---


def test_rank_candidate_urls_prioritizes_team_and_contact() -> None:
    links = [
        ("https://acme.in/blog/post-1", "Read blog"),
        ("https://acme.in/our-team", "Leadership Team"),
        ("https://acme.in/assets/logo.png", "Logo"),
        ("https://acme.in/contact-us", "Contact"),
    ]
    ranked = rank_candidate_urls("https://acme.in", links, limit=4)
    assert ranked[0] == "https://acme.in/our-team"
    assert "https://acme.in/assets/logo.png" not in ranked
    assert len(ranked) == 4


# --- Task 3: Email deobfuscation & evidence validation ---


def test_deobfuscate_emails_and_cfemail() -> None:
    # Encode "ravi@acme.in" with key 0x42
    key = 0x42
    encoded = f"{key:02x}" + "".join(f"{ord(c) ^ key:02x}" for c in "ravi@acme.in")
    assert decode_cfemail(encoded) == "ravi@acme.in"

    html = (
        f'<p>Write to priya [at] acme [dot] in</p>'
        f'<a href="mailto:ops@acme.in">Email</a>'
        f'<span data-cfemail="{encoded}">[email]</span>'
    )
    revealed = deobfuscate_emails(html)
    assert "priya@acme.in" in revealed
    assert "ops@acme.in" in revealed
    assert "ravi@acme.in" in revealed


def test_validate_extraction_rejects_fabricated_evidence_and_emails() -> None:
    source = "Leadership: Ravi Kumar is Plant Head at Acme Precision. Reach info@acme.in or +91 98450 12345."
    raw = PageExtraction(
        people=[
            ExtractedPerson(
                name="Ravi Kumar",
                title="Plant Head",
                email="fake@acme.in",  # NOT in source -> stripped
                phone="+91 98450 12345",
                evidence="Ravi Kumar is Plant Head at Acme Precision",
                works_here=True,
            ),
            ExtractedPerson(
                name="Ghost Person",
                title="CEO",
                email="ghost@acme.in",
                evidence="This quote does not appear anywhere on the page.",
                works_here=True,
            ),
        ],
        company_emails=["info@acme.in", "hallucinated@acme.in"],
        company_phones=["+91 98450 12345", "1111111111"],
    )
    clean = validate_extraction(raw, source)
    assert len(clean.people) == 1
    assert clean.people[0].name == "Ravi Kumar"
    assert clean.people[0].email is None  # fabricated email stripped
    assert clean.people[0].phone == "+91 98450 12345"
    assert clean.company_emails == ["info@acme.in"]
    assert clean.company_phones == ["+91 98450 12345"]


# --- Task 4: SERP snippet gate ---


def test_serp_same_company_gate_and_queries() -> None:
    queries = build_serp_people_queries("Acme Precision", "Plant Head", ["Operations Manager", "Factory Head"], "Bangalore")
    assert len(queries) == 3
    assert queries[0][1].startswith('site:linkedin.com/in "Acme Precision"')

    good = SnippetPerson(
        name="Anita Rao",
        title="Plant Head",
        company_in_snippet="Acme Precision Pvt Ltd",
        same_company=True,
        appears_current=True,
        confidence=0.85,
    )
    assert same_company_gate(company_name="Acme Precision", company_domain="acmeprecision.in", parsed=good)

    former = good.model_copy(update={"appears_current": False})
    assert not same_company_gate(company_name="Acme Precision", company_domain="acmeprecision.in", parsed=former)

    collision = good.model_copy(update={"company_in_snippet": "Beta Motors India"})
    assert not same_company_gate(company_name="Acme Precision", company_domain="acmeprecision.in", parsed=collision)


# --- Task 6: Ranking & confidence ---


def test_title_normalization_and_confidence_formula() -> None:
    assert normalize_title("GM - Ops & Mfg.") == "general manager operations manufacturing"
    assert normalize_title("VP, Eng.") == "vice president eng"

    c_web = compute_confidence(source_kind="website", role_score=0.95, has_valid_evidence=True)
    c_li = compute_confidence(source_kind="serp_linkedin", role_score=0.95, has_valid_evidence=True)
    c_old = compute_confidence(source_kind="serp_linkedin", role_score=0.95, has_valid_evidence=True, appears_current=False)
    assert c_web > c_li > c_old


# --- Task 7 & 8: Email inference, MX, fallback ---


def test_email_pattern_inference_and_generic_detection(monkeypatch: pytest.MonkeyPatch) -> None:
    assert is_generic_email("info@acme.in")
    assert is_generic_email("hr.team@acme.in")
    assert not is_generic_email("ravi.kumar@acme.in")
    assert classify_found_email("sales@acme.in") == ("generic", False)
    assert classify_found_email("ravi@gmail.com") == ("found", True)

    assert detect_email_pattern([], "acme.in") is None
    assert detect_email_pattern([("Info", "info@acme.in")], "acme.in") is None

    pat = detect_email_pattern([("Ravi Kumar", "ravi.kumar@acme.in")], "acme.in")
    assert pat == "first.last"
    assert infer_email("Anita Rao", "acme.in", pat) == "anita.rao@acme.in"

    # Mock MX check
    monkeypatch.setitem(check_mx.__globals__["_MX_CACHE"], "acme.in", True)
    assert check_mx("acme.in") is True


def test_company_fallback_when_no_named_person() -> None:
    comp = Company(name="Quiet Mfg", normalized_name="quiet mfg", domain="quietmfg.in", phone="+918023456789")
    fb = build_company_fallback(comp, company_emails=["info@quietmfg.in"])
    assert fb is not None
    assert fb.contact_type == "company"
    assert fb.name is None
    assert fb.email == "info@quietmfg.in"
    assert fb.email_type == "generic"
    assert fb.phone == "+918023456789"


# --- Task 9 & 10: Orchestration, suppression, idempotency, API ---


def test_contact_find_idempotent_suppression_and_api(
    db_session: Session,
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = db_session.scalar(select(User).where(User.email == "contacts@example.com"))
    assert user is not None
    headers = {"X-User-Id": str(user.id)}

    campaign = LeadgenCampaign(
        industry="Manufacturing",
        location="Bangalore",
        role="Plant Head",
        config={"expansion": {"role_synonyms": ["Operations Manager", "Factory Head"]}},
    )
    c_ok = Company(
        name="Alpha Precision Pvt Ltd",
        normalized_name="alpha precision",
        domain="alphaprecision.in",
        website="https://alphaprecision.in",
        phone="+918022223333",
    )
    c_sup = Company(
        name="Blocked Corp",
        normalized_name="blocked",
        domain="blocked.example",
        website="https://blocked.example",
    )
    db_session.add_all([campaign, c_ok, c_sup])
    db_session.flush()
    db_session.add_all(
        [
            LeadgenCampaignCompany(campaign_id=campaign.id, company_id=c_ok.id, status="accepted"),
            LeadgenCampaignCompany(campaign_id=campaign.id, company_id=c_sup.id, status="accepted"),
            SuppressionEntry(kind="domain", value="blocked.example", reason="opt-out"),
        ]
    )
    db_session.commit()

    import app.modules.leadgen.contacts.pipeline as cp

    async def fake_pages(url: str, **kwargs):
        return (
            [
                FetchResult(
                    url=url,
                    final_url=url,
                    status=200,
                    content_type="text/html",
                    text="Team: Ravi Kumar, Plant Head. ravi.kumar@alphaprecision.in. Also Anita Rao, Operations Manager.",
                )
            ],
            False,
        )

    async def fake_extract(**kwargs):
        return PageExtraction(
            people=[
                ExtractedPerson(
                    name="Ravi Kumar",
                    title="Plant Head",
                    email="ravi.kumar@alphaprecision.in",
                    evidence="Ravi Kumar, Plant Head",
                    works_here=True,
                ),
                ExtractedPerson(
                    name="Anita Rao",
                    title="Operations Manager",
                    email=None,
                    evidence="Anita Rao, Operations Manager",
                    works_here=True,
                ),
            ],
            company_emails=["info@alphaprecision.in"],
            company_phones=["+918022223333"],
        )

    monkeypatch.setattr(cp, "select_and_fetch_pages", fake_pages)
    monkeypatch.setattr(cp, "extract_contacts_from_page", fake_extract)
    monkeypatch.setitem(check_mx.__globals__["_MX_CACHE"], "alphaprecision.in", True)

    # Run twice -> idempotent, no duplicates
    res1 = asyncio.run(run_contact_find(db_session, campaign.id, c_ok.id))
    res2 = asyncio.run(run_contact_find(db_session, campaign.id, c_ok.id))
    assert res1["selected_people"] == 2
    assert res2["selected_people"] == 2

    rows = db_session.scalars(select(CampaignContact).where(CampaignContact.company_id == c_ok.id)).all()
    assert len(rows) == 2
    anita = next(r for r in rows if r.name == "Anita Rao")
    assert anita.email == "anita.rao@alphaprecision.in"
    assert anita.email_type == "inferred"

    # Suppressed company produces zero stored rows
    res_sup = asyncio.run(run_contact_find(db_session, campaign.id, c_sup.id))
    assert res_sup["status"] == "suppressed"
    assert db_session.scalars(select(CampaignContact).where(CampaignContact.company_id == c_sup.id)).all() == []

    # API stats & CSV export
    stats_resp = client.get(f"/api/v1/leadgen/campaigns/{campaign.id}/contacts/stats", headers=headers)
    assert stats_resp.status_code == 200
    assert stats_resp.json()["companies_with_selected_person"] == 1

    csv_resp = client.get(f"/api/v1/leadgen/campaigns/{campaign.id}/contacts/export.csv", headers=headers)
    assert csv_resp.status_code == 200
    assert "Ravi Kumar" in csv_resp.text
    assert "inferred" in csv_resp.text
    assert "blocked.example" not in csv_resp.text

    # Enqueue API endpoint
    run_resp = client.post(f"/api/v1/leadgen/campaigns/{campaign.id}/contacts/run", headers=headers)
    assert run_resp.status_code == 200
    assert run_resp.json()["enqueued"] == 2
