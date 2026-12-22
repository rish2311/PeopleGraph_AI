"""Service layer for leadgen discovery API (Task 10)."""

from __future__ import annotations

import csv
import io
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import (
    CampaignContact,
    Company,
    CompanySource,
    ContactRun,
    LeadgenCampaign,
    LeadgenCampaignCompany,
    LeadgenJob,
    SearchSeed,
    User,
)
from app.modules.leadgen.export import build_campaign_xlsx, build_leads_csv
from app.modules.leadgen.pipeline import compute_campaign_summary
from app.modules.leadgen.queue import enqueue
from app.modules.leadgen.schemas import (
    CampaignContactOut,
    CampaignProgressOut,
    ContactStatsOut,
    LeadCompanyInfo,
    LeadContactInfo,
    LeadgenCampaignCreate,
    LeadgenCompanyOut,
    LeadRowOut,
    LeadSummaryOut,
    ProgressStageCounts,
)
from app.modules.leadgen.suppression import is_contact_suppressed, is_suppressed, load_suppression_entries


def create_leadgen_campaign(
    db: Session,
    user: User | None,
    payload: LeadgenCampaignCreate,
    *,
    enqueue_job: bool = True,
) -> LeadgenCampaign:
    cfg: dict[str, Any] = {
        "max_seeds": payload.max_seeds or settings.leadgen_max_seeds,
        "max_companies": payload.max_companies or settings.leadgen_max_companies,
        "max_llm_tokens": payload.max_llm_tokens or settings.leadgen_max_llm_tokens,
        "max_api_calls": payload.max_api_calls or settings.leadgen_max_api_calls,
        "api_calls_used": 0,
        "batch_rates": [],
        "discovery_done": False,
    }
    campaign = LeadgenCampaign(
        industry=(payload.industry or "").strip(),
        location=(payload.location or "").strip(),
        role=(payload.role or "").strip(),
        prompt=(payload.prompt or "").strip() or None,
        status="queued" if enqueue_job else "pending",
        config=cfg,
        summary={},
        created_by=user.id if user is not None else None,
    )
    db.add(campaign)
    db.commit()
    db.refresh(campaign)

    if enqueue_job:
        enqueue(
            db,
            "campaign_expand",
            {"campaign_id": campaign.id},
            campaign_id=campaign.id,
            dedupe_key=f"expand:{campaign.id}",
        )
    return campaign


def count_active_campaigns_for_user(db: Session, user_id: int) -> int:
    active_statuses = ("pending", "queued", "expanding", "discovering", "enriching", "finding_contacts")
    return int(
        db.scalar(
            select(func.count(LeadgenCampaign.id)).where(
                LeadgenCampaign.created_by == user_id,
                LeadgenCampaign.status.in_(active_statuses),
            )
        )
        or 0
    )


def list_campaigns_for_user(db: Session, user: User, *, limit: int = 30) -> list[LeadgenCampaign]:
    return list(
        db.scalars(
            select(LeadgenCampaign)
            .where((LeadgenCampaign.created_by == user.id) | LeadgenCampaign.created_by.is_(None))
            .order_by(LeadgenCampaign.id.desc())
            .limit(limit)
        ).all()
    )


def get_leadgen_campaign(db: Session, campaign_id: int) -> LeadgenCampaign | None:
    campaign = db.get(LeadgenCampaign, campaign_id)
    if campaign is None:
        return None
    if not campaign.summary:
        campaign.summary = compute_campaign_summary(db, campaign_id)
    return campaign


def list_campaign_companies(
    db: Session,
    campaign_id: int,
    *,
    status: str | None = None,
    limit: int = 100,
    offset: int = 0,
    exclude_suppressed: bool = False,
) -> tuple[int, list[LeadgenCompanyOut]]:
    base_stmt = (
        select(LeadgenCampaignCompany, Company)
        .join(Company, Company.id == LeadgenCampaignCompany.company_id)
        .where(LeadgenCampaignCompany.campaign_id == campaign_id)
    )
    count_stmt = select(func.count(LeadgenCampaignCompany.company_id)).where(
        LeadgenCampaignCompany.campaign_id == campaign_id
    )
    if status:
        base_stmt = base_stmt.where(LeadgenCampaignCompany.status == status)
        count_stmt = count_stmt.where(LeadgenCampaignCompany.status == status)

    rows = db.execute(
        base_stmt.order_by(Company.name.asc()).offset(offset).limit(limit)
    ).all()
    total = int(db.scalar(count_stmt) or 0)

    company_ids = [company.id for _link, company in rows]
    sources_by_company: dict[int, list[CompanySource]] = {}
    if company_ids:
        src_rows = db.scalars(
            select(CompanySource).where(
                CompanySource.campaign_id == campaign_id,
                CompanySource.company_id.in_(company_ids),
            )
        ).all()
        for src in src_rows:
            if src.company_id is not None:
                sources_by_company.setdefault(src.company_id, []).append(src)

    items: list[LeadgenCompanyOut] = []
    for link, company in rows:
        if exclude_suppressed and is_suppressed(db, company):
            continue
        srcs = sources_by_company.get(company.id, [])
        urls = sorted({s.url for s in srcs if s.url})
        fetched_at = max((s.fetched_at for s in srcs if s.fetched_at), default=None)
        items.append(
            LeadgenCompanyOut(
                company_id=company.id,
                name=company.name,
                domain=company.domain,
                address=company.address,
                phone=company.phone,
                website=company.website,
                sub_segment=link.sub_segment,
                summary=link.summary,
                status=link.status,
                is_company=link.is_company,
                matches_industry=link.matches_industry,
                location_ok=link.location_ok,
                confidence=link.confidence,
                source_urls=urls,
                fetched_at=fetched_at,
            )
        )
    return total, items


def export_campaign_csv(db: Session, campaign_id: int, *, status: str | None = None) -> str:
    """Export discovered companies as CSV, excluding governance-suppressed entries."""
    _total, items = list_campaign_companies(
        db,
        campaign_id,
        status=status,
        limit=100_000,
        offset=0,
        exclude_suppressed=True,
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "name",
            "domain",
            "address",
            "phone",
            "sub_segment",
            "summary",
            "status",
            "confidence",
            "source_urls",
            "fetched_at",
        ]
    )
    for item in items:
        writer.writerow(
            [
                item.name,
                item.domain or "",
                item.address or "",
                item.phone or "",
                item.sub_segment or "",
                item.summary or "",
                item.status,
                "" if item.confidence is None else f"{item.confidence:.2f}",
                "; ".join(item.source_urls),
                item.fetched_at.isoformat() if item.fetched_at else "",
            ]
        )
    return buf.getvalue()


# --- Day 2 Contact Discovery Service ---


def enqueue_contact_find_for_campaign(
    db: Session,
    campaign_id: int,
    *,
    company_id: int | None = None,
) -> int:
    """Enqueue ``contact_find`` jobs for accepted companies in a campaign."""
    stmt = select(LeadgenCampaignCompany.company_id).where(
        LeadgenCampaignCompany.campaign_id == campaign_id,
        LeadgenCampaignCompany.status == "accepted",
    )
    if company_id is not None:
        stmt = stmt.where(LeadgenCampaignCompany.company_id == company_id)
    company_ids = list(db.scalars(stmt).all())
    for cid in company_ids:
        enqueue(
            db,
            "contact_find",
            {"campaign_id": campaign_id, "company_id": cid},
            campaign_id=campaign_id,
            dedupe_key=f"contact:{campaign_id}:{cid}",
        )
    return len(company_ids)


def list_campaign_contacts(
    db: Session,
    campaign_id: int,
    *,
    company_id: int | None = None,
    status: str | None = None,
    contact_type: str | None = None,
    min_confidence: float | None = None,
    contacts_ready_for_review: bool = False,
    exclude_suppressed: bool = True,
) -> tuple[int, list[CampaignContactOut]]:
    stmt = (
        select(CampaignContact, Company)
        .join(Company, Company.id == CampaignContact.company_id)
        .where(CampaignContact.campaign_id == campaign_id)
    )
    if company_id is not None:
        stmt = stmt.where(CampaignContact.company_id == company_id)
    if status:
        stmt = stmt.where(CampaignContact.status == status)
    if contact_type:
        stmt = stmt.where(CampaignContact.contact_type == contact_type)
    if min_confidence is not None:
        stmt = stmt.where(CampaignContact.confidence >= min_confidence)
    if contacts_ready_for_review:
        stmt = stmt.where(
            CampaignContact.status == "selected",
            CampaignContact.evidence_snippet != "",
        )

    rows = db.execute(
        stmt.order_by(CampaignContact.company_id.asc(), CampaignContact.confidence.desc())
    ).all()
    suppressions = load_suppression_entries(db) if exclude_suppressed else []

    items: list[CampaignContactOut] = []
    for contact, company in rows:
        if exclude_suppressed and suppressions and is_contact_suppressed(
            db,
            company=company,
            email=contact.email,
            phone=contact.phone,
            name=contact.name,
            entries=suppressions,
        ):
            continue
        items.append(
            CampaignContactOut(
                id=contact.id,
                campaign_id=contact.campaign_id,
                company_id=contact.company_id,
                company_name=company.name,
                person_id=contact.person_id,
                name=contact.name,
                title=contact.title,
                normalized_title=contact.normalized_title,
                role_score=contact.role_score,
                contact_type=contact.contact_type,
                email=contact.email,
                email_type=contact.email_type,
                email_mx_ok=contact.email_mx_ok,
                phone=contact.phone,
                phone_type=contact.phone_type,
                source_kind=contact.source_kind,
                source_url=contact.source_url,
                evidence_snippet=contact.evidence_snippet,
                confidence=contact.confidence,
                status=contact.status,
                fetched_at=contact.fetched_at,
            )
        )
    return len(items), items


def get_contact_stats(db: Session, campaign_id: int) -> ContactStatsOut:
    accepted_companies = int(
        db.scalar(
            select(func.count(LeadgenCampaignCompany.company_id)).where(
                LeadgenCampaignCompany.campaign_id == campaign_id,
                LeadgenCampaignCompany.status == "accepted",
            )
        )
        or 0
    )
    rows = db.scalars(
        select(CampaignContact).where(CampaignContact.campaign_id == campaign_id)
    ).all()

    by_type: dict[str, int] = {}
    by_source: dict[str, int] = {}
    person_companies: set[int] = set()
    company_only: set[int] = set()
    conf_sum = 0.0

    for c in rows:
        by_type[c.contact_type] = by_type.get(c.contact_type, 0) + 1
        by_source[c.source_kind] = by_source.get(c.source_kind, 0) + 1
        conf_sum += float(c.confidence or 0.0)
        if c.status == "selected" and c.contact_type == "person":
            person_companies.add(c.company_id)
        elif c.contact_type == "company":
            company_only.add(c.company_id)

    fallback_only = company_only - person_companies
    coverage = (len(person_companies) / accepted_companies) if accepted_companies > 0 else 0.0
    avg_conf = (conf_sum / len(rows)) if rows else 0.0

    return ContactStatsOut(
        total_contacts=len(rows),
        by_contact_type=by_type,
        by_source_kind=by_source,
        accepted_companies=accepted_companies,
        companies_with_selected_person=len(person_companies),
        companies_with_fallback_only=len(fallback_only),
        coverage_selected_person=round(coverage, 4),
        avg_confidence=round(avg_conf, 4),
    )


def export_contacts_csv(
    db: Session,
    campaign_id: int,
    *,
    contacts_ready_for_review: bool = False,
) -> str:
    """Export contacts as CSV, excluding governance-suppressed entries."""
    _total, items = list_campaign_contacts(
        db,
        campaign_id,
        contacts_ready_for_review=contacts_ready_for_review,
        exclude_suppressed=True,
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "company",
            "contact_name",
            "title",
            "contact_type",
            "role_score",
            "email",
            "email_type",
            "mx_ok",
            "phone",
            "phone_type",
            "source_kind",
            "source_url",
            "evidence",
            "confidence",
            "status",
            "fetched_at",
        ]
    )
    for item in items:
        writer.writerow(
            [
                item.company_name or "",
                item.name or "company contact only",
                item.title or "",
                item.contact_type,
                f"{item.role_score:.2f}",
                item.email or "",
                item.email_type or "",
                "" if item.email_mx_ok is None else str(item.email_mx_ok),
                item.phone or "",
                item.phone_type or "",
                item.source_kind,
                item.source_url,
                item.evidence_snippet,
                f"{item.confidence:.2f}",
                item.status,
                item.fetched_at.isoformat() if item.fetched_at else "",
            ]
        )
    return buf.getvalue()


# --- Day 3 Leads View, Reviews, Progress & Export ---


def list_leads(
    db: Session,
    campaign_id: int,
    *,
    review_status: str | None = None,
    contact_type: str | None = None,
    min_confidence: float | None = None,
    has_email: bool | None = None,
    has_phone: bool | None = None,
    q: str = "",
    sort: str = "confidence",
    limit: int = 50,
    offset: int = 0,
    exclude_rejected: bool = False,
) -> tuple[int, list[LeadRowOut]]:
    """Query the Day 3 leads view: one row per (company, selected contact)."""
    stmt = (
        select(CampaignContact, Company, LeadgenCampaignCompany)
        .join(Company, Company.id == CampaignContact.company_id)
        .outerjoin(
            LeadgenCampaignCompany,
            (LeadgenCampaignCompany.campaign_id == CampaignContact.campaign_id)
            & (LeadgenCampaignCompany.company_id == CampaignContact.company_id),
        )
        .where(
            CampaignContact.campaign_id == campaign_id,
            CampaignContact.status == "selected",
        )
    )
    if exclude_rejected:
        stmt = stmt.where(CampaignContact.review_status != "rejected")
    if review_status:
        stmt = stmt.where(CampaignContact.review_status == review_status)
    if contact_type:
        stmt = stmt.where(CampaignContact.contact_type == contact_type)
    if min_confidence is not None:
        stmt = stmt.where(CampaignContact.confidence >= min_confidence)
    if has_email is True:
        stmt = stmt.where(CampaignContact.email.is_not(None), CampaignContact.email != "")
    elif has_email is False:
        stmt = stmt.where((CampaignContact.email.is_(None)) | (CampaignContact.email == ""))
    if has_phone is True:
        stmt = stmt.where(CampaignContact.phone.is_not(None), CampaignContact.phone != "")
    elif has_phone is False:
        stmt = stmt.where((CampaignContact.phone.is_(None)) | (CampaignContact.phone == ""))

    term = q.strip().lower()
    rows = db.execute(stmt).all()
    suppressions = load_suppression_entries(db)
    filtered: list[tuple[CampaignContact, Company, LeadgenCampaignCompany | None]] = []
    for ct, comp, link in rows:
        if suppressions and is_contact_suppressed(db, company=comp, email=ct.email, phone=ct.phone, name=ct.name, entries=suppressions):
            continue
        if term:
            hay = " ".join(
                [comp.name or "", ct.name or "", ct.title or "", comp.domain or ""]
            ).lower()
            if term not in hay:
                continue
        filtered.append((ct, comp, link))

    if sort == "role_score":
        filtered.sort(key=lambda r: (-(r[0].role_score or 0.0), -(r[0].confidence or 0.0)))
    elif sort == "company":
        filtered.sort(key=lambda r: (r[1].name or "").lower())
    elif sort == "created_at":
        filtered.sort(key=lambda r: r[0].id, reverse=True)
    else:
        filtered.sort(key=lambda r: (-(r[0].confidence or 0.0), -(r[0].role_score or 0.0)))

    total = len(filtered)
    page = filtered[offset : offset + limit]
    items = [
        LeadRowOut(
            id=ct.id,
            campaign_id=ct.campaign_id,
            company=LeadCompanyInfo(
                id=comp.id,
                name=comp.name,
                domain=comp.domain,
                address=comp.address,
                sub_segment=link.sub_segment if link else None,
                summary=link.summary if link else None,
            ),
            contact=LeadContactInfo(
                name=ct.name,
                title=ct.title,
                role_score=ct.role_score,
                contact_type=ct.contact_type,
                email=ct.email,
                email_type=ct.email_type,
                email_mx_ok=ct.email_mx_ok,
                phone=ct.phone,
                phone_type=ct.phone_type,
            ),
            confidence=ct.confidence,
            source_kind=ct.source_kind,
            source_url=ct.source_url,
            evidence_snippet=ct.evidence_snippet,
            fetched_at=ct.fetched_at,
            review_status=ct.review_status or "new",
        )
        for ct, comp, link in page
    ]
    return total, items


def get_leads_summary(db: Session, campaign_id: int) -> LeadSummaryOut:
    _total, items = list_leads(db, campaign_id, limit=100_000, offset=0)
    company_ids = {i.company.id for i in items}
    return LeadSummaryOut(
        leads=len(items),
        companies=len(company_ids),
        with_email=sum(1 for i in items if i.contact.email),
        with_phone=sum(1 for i in items if i.contact.phone),
        company_only=sum(1 for i in items if i.contact.contact_type == "company"),
        approved=sum(1 for i in items if i.review_status == "approved"),
        rejected=sum(1 for i in items if i.review_status == "rejected"),
    )


def update_lead_review(db: Session, campaign_id: int, lead_id: int, review_status: str) -> CampaignContact | None:
    row = db.scalar(
        select(CampaignContact).where(
            CampaignContact.id == lead_id,
            CampaignContact.campaign_id == campaign_id,
        )
    )
    if row is None:
        return None
    row.review_status = review_status
    db.commit()
    db.refresh(row)
    return row


def bulk_update_lead_review(db: Session, campaign_id: int, lead_ids: list[int], review_status: str) -> int:
    rows = db.scalars(
        select(CampaignContact).where(
            CampaignContact.campaign_id == campaign_id,
            CampaignContact.id.in_(lead_ids),
        )
    ).all()
    for row in rows:
        row.review_status = review_status
    db.commit()
    return len(rows)


def get_campaign_progress(db: Session, campaign: LeadgenCampaign) -> CampaignProgressOut:
    cid = campaign.id
    # Single roundtrip using scalar subqueries (much faster against remote Postgres).
    row = db.execute(
        select(
            select(func.count(SearchSeed.id)).where(SearchSeed.campaign_id == cid).scalar_subquery(),
            select(func.count(SearchSeed.id))
            .where(SearchSeed.campaign_id == cid, SearchSeed.status.in_(("done", "failed")))
            .scalar_subquery(),
            select(func.count(LeadgenCampaignCompany.company_id))
            .where(LeadgenCampaignCompany.campaign_id == cid)
            .scalar_subquery(),
            select(func.count(LeadgenCampaignCompany.company_id))
            .where(LeadgenCampaignCompany.campaign_id == cid, LeadgenCampaignCompany.status == "accepted")
            .scalar_subquery(),
            select(func.count(LeadgenCampaignCompany.company_id))
            .where(LeadgenCampaignCompany.campaign_id == cid, LeadgenCampaignCompany.status != "pending")
            .scalar_subquery(),
            select(func.count(func.distinct(ContactRun.company_id)))
            .where(ContactRun.campaign_id == cid, ContactRun.stage == "rank_fallback")
            .scalar_subquery(),
            select(func.count(CampaignContact.id))
            .where(CampaignContact.campaign_id == cid, CampaignContact.status == "selected")
            .scalar_subquery(),
            select(func.count(LeadgenJob.id))
            .where(LeadgenJob.campaign_id == cid, LeadgenJob.status == "failed")
            .scalar_subquery(),
            select(func.count(LeadgenJob.id))
            .where(LeadgenJob.campaign_id == cid, LeadgenJob.status.in_(("pending", "running")))
            .scalar_subquery(),
        )
    ).one()

    (
        seeds_total,
        seeds_done,
        companies_found,
        companies_accepted,
        companies_enriched,
        contacts_done,
        leads_so_far,
        failed_jobs,
        pending_jobs,
    ) = (int(v or 0) for v in row)

    summary = dict(campaign.summary or {})
    stop_reason = summary.get("stop_reason") or (campaign.config or {}).get("stop_reason")

    if campaign.status == "cancelled":
        derived_status = "cancelled"
    elif campaign.status == "failed":
        derived_status = "failed"
    elif seeds_total == 0 and pending_jobs > 0:
        derived_status = "expanding" if campaign.status == "expanding" else "queued"
    elif seeds_done < seeds_total and pending_jobs > 0:
        derived_status = "discovering"
    elif companies_enriched < companies_found and pending_jobs > 0:
        derived_status = "enriching"
    elif contacts_done < companies_accepted and pending_jobs > 0:
        derived_status = "finding_contacts"
    elif campaign.status == "done" or (pending_jobs == 0 and seeds_total > 0):
        derived_status = "partial" if (failed_jobs > 0 or stop_reason in {"max_companies", "max_llm_tokens", "max_api_calls"}) else "done"
    else:
        derived_status = campaign.status or "queued"

    return CampaignProgressOut(
        campaign_id=cid,
        status=derived_status,
        stage_counts=ProgressStageCounts(
            seeds_total=seeds_total,
            seeds_done=seeds_done,
            companies_found=companies_found,
            companies_accepted=companies_accepted,
            companies_enriched=companies_enriched,
            contacts_done=contacts_done,
            contacts_total=companies_accepted,
        ),
        leads_so_far=leads_so_far,
        stop_reason=stop_reason,
        started_at=campaign.created_at,
        updated_at=campaign.finished_at or campaign.created_at,
        error=f"{failed_jobs} background job(s) failed." if failed_jobs > 0 else None,
    )


def cancel_campaign(db: Session, campaign: LeadgenCampaign) -> LeadgenCampaign:
    campaign.status = "cancelled"
    cfg = dict(campaign.config or {})
    cfg["cancelled"] = True
    cfg["stop_reason"] = "cancelled"
    campaign.config = cfg
    db.commit()
    db.refresh(campaign)
    return campaign


def export_filtered_leads_xlsx(
    db: Session,
    campaign: LeadgenCampaign,
    *,
    review_status: str | None = None,
    contact_type: str | None = None,
    min_confidence: float | None = None,
    has_email: bool | None = None,
    has_phone: bool | None = None,
    q: str = "",
) -> bytes:
    _t, lead_rows = list_leads(
        db,
        campaign.id,
        review_status=review_status,
        contact_type=contact_type,
        min_confidence=min_confidence,
        has_email=has_email,
        has_phone=has_phone,
        q=q,
        limit=100_000,
        offset=0,
        exclude_rejected=(review_status is None),
    )
    _tc, comp_rows = list_campaign_companies(db, campaign.id, limit=100_000, offset=0, exclude_suppressed=True)
    _tct, all_contacts = list_campaign_contacts(db, campaign.id, exclude_suppressed=True)

    return build_campaign_xlsx(
        campaign={
            "id": campaign.id,
            "prompt": campaign.prompt,
            "industry": campaign.industry,
            "location": campaign.location,
            "role": campaign.role,
            "status": campaign.status,
            "created_at": campaign.created_at,
            "summary": campaign.summary or compute_campaign_summary(db, campaign.id),
        },
        leads=[r.model_dump() for r in lead_rows],
        companies=[c.model_dump() for c in comp_rows],
        all_contacts=[c.model_dump() for c in all_contacts],
    )


def export_filtered_leads_csv(
    db: Session,
    campaign: LeadgenCampaign,
    *,
    review_status: str | None = None,
    contact_type: str | None = None,
    min_confidence: float | None = None,
    has_email: bool | None = None,
    has_phone: bool | None = None,
    q: str = "",
) -> str:
    _t, lead_rows = list_leads(
        db,
        campaign.id,
        review_status=review_status,
        contact_type=contact_type,
        min_confidence=min_confidence,
        has_email=has_email,
        has_phone=has_phone,
        q=q,
        limit=100_000,
        offset=0,
        exclude_rejected=(review_status is None),
    )
    return build_leads_csv([r.model_dump() for r in lead_rows])
