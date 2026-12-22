"""Pydantic schemas for the leadgen discovery API (Task 10)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class LeadgenCampaignCreate(BaseModel):
    prompt: str | None = Field(default=None, max_length=1000)
    industry: str | None = Field(default=None, max_length=255)
    location: str | None = Field(default=None, max_length=255)
    role: str = Field(default="", max_length=255)
    max_seeds: int | None = Field(default=None, ge=1, le=2000)
    max_companies: int | None = Field(default=None, ge=1, le=50000)
    max_llm_tokens: int | None = Field(default=None, ge=1000)
    max_api_calls: int | None = Field(default=None, ge=1)


class LeadgenCampaignOut(BaseModel):
    id: int
    industry: str
    location: str
    role: str
    prompt: str | None = None
    status: str
    config: dict[str, Any] | None = None
    summary: dict[str, Any] | None = None
    assumed_role_note: str | None = None
    created_at: datetime
    finished_at: datetime | None = None


class LeadgenCompanyOut(BaseModel):
    company_id: int
    name: str
    domain: str | None = None
    address: str | None = None
    phone: str | None = None
    website: str | None = None
    sub_segment: str | None = None
    summary: str | None = None
    status: str
    is_company: bool | None = None
    matches_industry: bool | None = None
    location_ok: bool | None = None
    confidence: float | None = None
    source_urls: list[str] = Field(default_factory=list)
    fetched_at: datetime | None = None


class LeadgenCompanyListOut(BaseModel):
    total: int
    items: list[LeadgenCompanyOut]
    limit: int
    offset: int


class QueueStatsOut(BaseModel):
    totals: dict[str, int]
    by_type: dict[str, dict[str, int]]


# --- Day 2 Contact Discovery Schemas ---


class ContactRunRequestOut(BaseModel):
    campaign_id: int
    enqueued: int


class CampaignContactOut(BaseModel):
    id: int
    campaign_id: int
    company_id: int
    company_name: str | None = None
    person_id: int | None = None
    name: str | None = None
    title: str | None = None
    normalized_title: str | None = None
    role_score: float
    contact_type: str
    email: str | None = None
    email_type: str | None = None
    email_mx_ok: bool | None = None
    phone: str | None = None
    phone_type: str | None = None
    source_kind: str
    source_url: str
    evidence_snippet: str
    confidence: float
    status: str
    fetched_at: datetime


class CampaignContactListOut(BaseModel):
    total: int
    items: list[CampaignContactOut]


class ContactStatsOut(BaseModel):
    total_contacts: int
    by_contact_type: dict[str, int]
    by_source_kind: dict[str, int]
    accepted_companies: int
    companies_with_selected_person: int
    companies_with_fallback_only: int
    coverage_selected_person: float
    avg_confidence: float


# --- Day 3 Leads, Review & Progress Schemas ---


class LeadCompanyInfo(BaseModel):
    id: int
    name: str
    domain: str | None = None
    address: str | None = None
    sub_segment: str | None = None
    summary: str | None = None


class LeadContactInfo(BaseModel):
    name: str | None = None
    title: str | None = None
    role_score: float = 0.0
    contact_type: str = "person"
    email: str | None = None
    email_type: str | None = None
    email_mx_ok: bool | None = None
    phone: str | None = None
    phone_type: str | None = None


class LeadRowOut(BaseModel):
    id: int
    campaign_id: int
    company: LeadCompanyInfo
    contact: LeadContactInfo
    confidence: float
    source_kind: str
    source_url: str
    evidence_snippet: str
    fetched_at: datetime
    review_status: str = "new"


class LeadListOut(BaseModel):
    total: int
    items: list[LeadRowOut]
    limit: int
    offset: int


class LeadSummaryOut(BaseModel):
    leads: int
    companies: int
    with_email: int
    with_phone: int
    company_only: int
    approved: int
    rejected: int


class LeadReviewUpdate(BaseModel):
    review_status: str = Field(pattern="^(new|approved|rejected)$")


class BulkLeadReviewRequest(BaseModel):
    lead_ids: list[int] = Field(min_length=1, max_length=500)
    review_status: str = Field(pattern="^(new|approved|rejected)$")


class BulkLeadReviewOut(BaseModel):
    updated: int


class ProgressStageCounts(BaseModel):
    seeds_total: int
    seeds_done: int
    companies_found: int
    companies_accepted: int
    companies_enriched: int
    contacts_done: int
    contacts_total: int


class CampaignProgressOut(BaseModel):
    campaign_id: int
    status: str
    stage_counts: ProgressStageCounts
    leads_so_far: int
    stop_reason: str | None = None
    started_at: datetime
    updated_at: datetime | None = None
    error: str | None = None


class CampaignHistoryOut(BaseModel):
    items: list[LeadgenCampaignOut]
