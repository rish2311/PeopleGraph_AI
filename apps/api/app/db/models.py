from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON
from app.db.base import Base

# JSON works on SQLite tests; JSONB preferred on Postgres when available.
JsonType = JSON().with_variant(JSONB(), "postgresql")


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    phone: Mapped[str] = mapped_column(String(32))
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    role: Mapped[str] = mapped_column(String(32), default="user")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    leads: Mapped[list["Lead"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    campaigns: Mapped[list["Campaign"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    campaign_executions: Mapped[list["CampaignExecution"]] = relationship(back_populates="user")
    email_accounts: Mapped[list["UserEmailAccount"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class Company(Base):
    __tablename__ = 'companies'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    normalized_name: Mapped[str] = mapped_column(String(255), index=True)
    domain: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    industry: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    address: Mapped[str | None] = mapped_column(Text(), nullable=True)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    pincode: Mapped[str | None] = mapped_column(String(20), nullable=True)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    website: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    places_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    places_types: Mapped[list[Any] | None] = mapped_column(JsonType, nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=True
    )
    jobs: Mapped[list['Employment']] = relationship(back_populates='company')

class Person(Base):
    __tablename__ = 'people'
    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(255))
    normalized_name: Mapped[str] = mapped_column(String(255), index=True)
    headline: Mapped[str | None] = mapped_column(String(255), nullable=True)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    summary: Mapped[str | None] = mapped_column(Text(), nullable=True)
    jobs: Mapped[list['Employment']] = relationship(back_populates='person', cascade='all, delete-orphan')
    sources: Mapped[list['SourceObservation']] = relationship(back_populates='person', cascade='all, delete-orphan')
    leads: Mapped[list["Lead"]] = relationship(back_populates="person", cascade="all, delete-orphan")
    campaign_memberships: Mapped[list["CampaignMember"]] = relationship(
        back_populates="person", cascade="all, delete-orphan"
    )


class Lead(Base):
    """Associates a directory person with the user who saved them as a lead."""

    __tablename__ = "leads"
    __table_args__ = (UniqueConstraint("user_id", "person_id", name="uq_leads_user_person"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("people.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped[User] = relationship(back_populates="leads")
    person: Mapped[Person] = relationship(back_populates="leads")


class Campaign(Base):
    """User-owned outreach campaign that can include people from their leads."""

    __tablename__ = "campaigns"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text(), nullable=True)
    objective: Mapped[str | None] = mapped_column(String(64), nullable=True)
    target_audience: Mapped[str | None] = mapped_column(Text(), nullable=True)
    product_service_context: Mapped[str | None] = mapped_column(Text(), nullable=True)
    value_proposition: Mapped[str | None] = mapped_column(Text(), nullable=True)
    system_prompt: Mapped[str | None] = mapped_column(Text(), nullable=True)
    tone_style: Mapped[str | None] = mapped_column(String(64), nullable=True)
    personalization_instructions: Mapped[str | None] = mapped_column(Text(), nullable=True)
    research_instructions: Mapped[str | None] = mapped_column(Text(), nullable=True)
    restrictions: Mapped[str | None] = mapped_column(Text(), nullable=True)
    research_config: Mapped[dict[str, Any] | None] = mapped_column(JsonType, nullable=True)
    email_length: Mapped[str | None] = mapped_column(String(32), nullable=True)
    call_to_action: Mapped[str | None] = mapped_column(Text(), nullable=True)
    email_sending_mode: Mapped[str | None] = mapped_column(String(32), nullable=True)
    config_version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(32), default="draft")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped[User] = relationship(back_populates="campaigns")
    members: Mapped[list["CampaignMember"]] = relationship(
        back_populates="campaign", cascade="all, delete-orphan"
    )
    executions: Mapped[list["CampaignExecution"]] = relationship(
        back_populates="campaign", cascade="all, delete-orphan"
    )


class CampaignMember(Base):
    """Links a directory person into a campaign (must already be one of the owner's leads)."""

    __tablename__ = "campaign_members"
    __table_args__ = (UniqueConstraint("campaign_id", "person_id", name="uq_campaign_members_campaign_person"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"), index=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("people.id", ondelete="CASCADE"), index=True)
    email_subject: Mapped[str | None] = mapped_column(String(500), nullable=True)
    email_body: Mapped[str | None] = mapped_column(Text(), nullable=True)
    email_status: Mapped[str] = mapped_column(String(32), default="pending")
    email_generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    email_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    email_send_error: Mapped[str | None] = mapped_column(Text(), nullable=True)
    latest_execution_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    campaign: Mapped[Campaign] = relationship(back_populates="members")
    person: Mapped[Person] = relationship(back_populates="campaign_memberships")
    executions: Mapped[list["CampaignExecution"]] = relationship(back_populates="member")


class UserEmailAccount(Base):
    """OAuth-connected mailbox a user can send campaign emails from."""

    __tablename__ = "user_email_accounts"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "provider",
            "email_address",
            name="uq_user_email_accounts_user_provider_email",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(32))
    email_address: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    access_token_enc: Mapped[str] = mapped_column(Text())
    refresh_token_enc: Mapped[str | None] = mapped_column(Text(), nullable=True)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    scopes: Mapped[str | None] = mapped_column(Text(), nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user: Mapped[User] = relationship(back_populates="email_accounts")


class CampaignExecution(Base):
    """Tracks one n8n outreach generation job for a campaign member."""

    __tablename__ = "campaign_executions"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_campaign_executions_idempotency_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"), index=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("campaign_members.id", ondelete="CASCADE"), index=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("people.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    idempotency_key: Mapped[str] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(String(32), default="queued", index=True)
    config_version: Mapped[int] = mapped_column(Integer)
    config_snapshot: Mapped[dict[str, Any]] = mapped_column(JsonType)
    request_payload: Mapped[dict[str, Any] | None] = mapped_column(JsonType, nullable=True)
    n8n_execution_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    email_subject: Mapped[str | None] = mapped_column(String(500), nullable=True)
    email_body: Mapped[str | None] = mapped_column(Text(), nullable=True)
    personalization_rationale: Mapped[str | None] = mapped_column(Text(), nullable=True)
    research_summary: Mapped[str | None] = mapped_column(Text(), nullable=True)
    research_sources: Mapped[list[Any] | None] = mapped_column(JsonType, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text(), nullable=True)
    retryable: Mapped[bool] = mapped_column(default=False)
    dispatch_attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    campaign: Mapped[Campaign] = relationship(back_populates="executions")
    member: Mapped[CampaignMember] = relationship(back_populates="executions")
    person: Mapped[Person] = relationship()
    user: Mapped[User] = relationship(back_populates="campaign_executions")


class Employment(Base):
    __tablename__ = 'employment_history'
    id: Mapped[int] = mapped_column(primary_key=True)
    person_id: Mapped[int] = mapped_column(ForeignKey('people.id', ondelete='CASCADE'))
    company_id: Mapped[int] = mapped_column(ForeignKey('companies.id'))
    title: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(20), default='unknown')
    person: Mapped[Person] = relationship(back_populates='jobs')
    company: Mapped[Company] = relationship(back_populates='jobs')

class SourceObservation(Base):
    __tablename__ = 'source_observations'
    id: Mapped[int] = mapped_column(primary_key=True)
    person_id: Mapped[int] = mapped_column(ForeignKey('people.id', ondelete='CASCADE'))
    source_type: Mapped[str] = mapped_column(String(50))
    source_reference: Mapped[str] = mapped_column(String(1024))
    person: Mapped[Person] = relationship(back_populates='sources')


# --- Leadgen Company Discovery (Day 1) ---


class LeadgenCampaign(Base):
    """Company discovery campaign ({industry, location, role})."""

    __tablename__ = "leadgen_campaigns"

    id: Mapped[int] = mapped_column(primary_key=True)
    industry: Mapped[str] = mapped_column(String(255))
    location: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(255), default="")
    prompt: Mapped[str | None] = mapped_column(Text(), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    config: Mapped[dict[str, Any] | None] = mapped_column(JsonType, nullable=True)
    summary: Mapped[dict[str, Any] | None] = mapped_column(JsonType, nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SearchSeed(Base):
    __tablename__ = "search_seeds"

    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("leadgen_campaigns.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(32))  # "serp", "serp_maps", "places"
    query: Mapped[str] = mapped_column(String(500))
    sub_segment: Mapped[str | None] = mapped_column(String(255), nullable=True)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    radius_m: Mapped[int | None] = mapped_column(Integer, nullable=True)
    priority: Mapped[int] = mapped_column(Integer, default=100)
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    result_count: Mapped[int] = mapped_column(Integer, default=0)
    new_company_count: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RawHitRecord(Base):
    __tablename__ = "raw_hits"

    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("leadgen_campaigns.id", ondelete="CASCADE"), index=True)
    seed_id: Mapped[int | None] = mapped_column(ForeignKey("search_seeds.id", ondelete="SET NULL"), nullable=True, index=True)
    source: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str | None] = mapped_column(String(500), nullable=True)
    address: Mapped[str | None] = mapped_column(Text(), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    website: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    external_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    payload: Mapped[dict[str, Any] | None] = mapped_column(JsonType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LeadgenCampaignCompany(Base):
    __tablename__ = "leadgen_campaign_companies"

    campaign_id: Mapped[int] = mapped_column(
        ForeignKey("leadgen_campaigns.id", ondelete="CASCADE"), primary_key=True
    )
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), primary_key=True
    )
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    is_company: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    matches_industry: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    location_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    sub_segment: Mapped[str | None] = mapped_column(String(255), nullable=True)
    summary: Mapped[str | None] = mapped_column(Text(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CompanySource(Base):
    __tablename__ = "company_sources"

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int | None] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), nullable=True, index=True
    )
    campaign_id: Mapped[int] = mapped_column(
        ForeignKey("leadgen_campaigns.id", ondelete="CASCADE"), index=True
    )
    source: Mapped[str] = mapped_column(String(64))
    url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    seed_id: Mapped[int | None] = mapped_column(
        ForeignKey("search_seeds.id", ondelete="SET NULL"), nullable=True
    )
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class FetchCache(Base):
    __tablename__ = "fetch_cache"
    __table_args__ = (Index("ix_fetch_cache_fetched_at", "fetched_at"),)

    url: Mapped[str] = mapped_column(String(2048), primary_key=True)
    final_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    content_type: Mapped[str | None] = mapped_column(String(255), nullable=True)
    text_content: Mapped[str | None] = mapped_column(Text(), nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    error: Mapped[str | None] = mapped_column(String(255), nullable=True)


class LlmUsage(Base):
    __tablename__ = "llm_usage"

    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int | None] = mapped_column(
        ForeignKey("leadgen_campaigns.id", ondelete="CASCADE"), nullable=True, index=True
    )
    step: Mapped[str] = mapped_column(String(64))
    model: Mapped[str] = mapped_column(String(128))
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LeadgenJob(Base):
    __tablename__ = "leadgen_jobs"
    __table_args__ = (
        Index("ix_leadgen_jobs_status_run_after", "status", "run_after"),
        UniqueConstraint("dedupe_key", name="uq_leadgen_jobs_dedupe_key"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    job_type: Mapped[str] = mapped_column(String(64), index=True)
    campaign_id: Mapped[int | None] = mapped_column(
        ForeignKey("leadgen_campaigns.id", ondelete="CASCADE"), nullable=True, index=True
    )
    payload: Mapped[dict[str, Any]] = mapped_column(JsonType, default=dict)
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    dedupe_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    run_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    locked_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class RateLimit(Base):
    __tablename__ = "rate_limits"

    key: Mapped[str] = mapped_column(String(255), primary_key=True)
    next_allowed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class SuppressionEntry(Base):
    """Governance suppression list excluded from leadgen exports."""

    __tablename__ = "suppression_entries"
    __table_args__ = (UniqueConstraint("kind", "value", name="uq_suppression_kind_value"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(32))  # "domain", "phone", "company_name", "email", "person_name"
    value: Mapped[str] = mapped_column(String(255), index=True)
    reason: Mapped[str | None] = mapped_column(Text(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# --- Leadgen Contact / Decision-Maker Discovery (Day 2) ---


class CampaignContact(Base):
    """Discovered decision-maker or company-level fallback contact with provenance."""

    __tablename__ = "campaign_contacts"
    __table_args__ = (
        UniqueConstraint(
            "campaign_id",
            "company_id",
            "name_key",
            "source_url",
            name="uq_campaign_contacts_idem",
        ),
        Index("ix_campaign_contacts_camp_review", "campaign_id", "review_status"),
        Index("ix_campaign_contacts_camp_conf", "campaign_id", "confidence"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int] = mapped_column(
        ForeignKey("leadgen_campaigns.id", ondelete="CASCADE"), index=True
    )
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    person_id: Mapped[int | None] = mapped_column(
        ForeignKey("people.id", ondelete="SET NULL"), nullable=True, index=True
    )
    name: Mapped[str | None] = mapped_column(Text(), nullable=True)
    name_key: Mapped[str] = mapped_column(String(255), default="")
    title: Mapped[str | None] = mapped_column(Text(), nullable=True)
    normalized_title: Mapped[str | None] = mapped_column(Text(), nullable=True)
    role_score: Mapped[float] = mapped_column(Float, default=0.0)
    contact_type: Mapped[str] = mapped_column(String(16), default="person")  # "person" | "company"
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    email_type: Mapped[str | None] = mapped_column(String(16), nullable=True)  # "found" | "generic" | "inferred"
    email_mx_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    phone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    phone_type: Mapped[str | None] = mapped_column(String(16), nullable=True)  # "company" | "direct" | "unknown"
    source_kind: Mapped[str] = mapped_column(String(32))  # "website" | "serp_linkedin" | "directory" | "news" | "job_post"
    source_url: Mapped[str] = mapped_column(String(1024))
    evidence_snippet: Mapped[str] = mapped_column(Text(), default="")
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(16), default="candidate", index=True)  # "candidate" | "selected" | "rejected"
    review_status: Mapped[str] = mapped_column(String(16), default="new", index=True)  # "new" | "approved" | "rejected"
    meta: Mapped[dict[str, Any] | None] = mapped_column(JsonType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ContactRun(Base):
    """Per-company stage audit trail for contact_find."""

    __tablename__ = "contact_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int] = mapped_column(
        ForeignKey("leadgen_campaigns.id", ondelete="CASCADE"), index=True
    )
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    stage: Mapped[str] = mapped_column(String(32))  # "website" | "serp" | "secondary" | "rank_fallback"
    status: Mapped[str] = mapped_column(String(32))  # "ok" | "skipped" | "failed" | "stopped"
    found_count: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text(), nullable=True)
    api_calls: Mapped[int] = mapped_column(Integer, default=0)
    tokens: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
