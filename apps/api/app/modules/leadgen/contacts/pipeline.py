"""Day 2 contact_find orchestration, stopping rules, and job handler (Task 9)."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import (
    CampaignContact,
    Company,
    ContactRun,
    LeadgenCampaign,
)
from app.modules.leadgen.contacts.emails import (
    check_mx,
    classify_found_email,
    detect_email_pattern,
    infer_email,
)
from app.modules.leadgen.contacts.extract import extract_contacts_from_page
from app.modules.leadgen.contacts.fallback import build_company_fallback
from app.modules.leadgen.contacts.pages import select_and_fetch_pages
from app.modules.leadgen.contacts.rank import (
    compute_confidence,
    normalize_title,
    score_titles_batch,
    seniority_weight,
)
from app.modules.leadgen.contacts.secondary import discover_secondary_contacts
from app.modules.leadgen.contacts.serp_people import discover_people_from_serp
from app.modules.leadgen.normalize import normalize_name, normalize_phone
from app.modules.leadgen.queue import register_handler
from app.modules.leadgen.suppression import is_contact_suppressed

logger = logging.getLogger(__name__)


@dataclass
class _CandidateRecord:
    name: str
    title: str | None
    email: str | None
    email_type: str | None
    phone: str | None
    phone_type: str | None
    source_kind: str
    source_url: str
    evidence_snippet: str
    appears_current: bool = True
    personal_domain: bool = False
    meta: dict[str, Any] = field(default_factory=dict)


def _record_run(
    db: Session,
    *,
    campaign_id: int,
    company_id: int,
    stage: str,
    status: str,
    found_count: int = 0,
    error: str | None = None,
    api_calls: int = 0,
    tokens: int = 0,
    started_at: datetime | None = None,
) -> None:
    now = datetime.now(timezone.utc)
    db.add(
        ContactRun(
            campaign_id=campaign_id,
            company_id=company_id,
            stage=stage,
            status=status,
            found_count=found_count,
            error=error[:1000] if error else None,
            api_calls=api_calls,
            tokens=tokens,
            started_at=started_at or now,
            finished_at=now,
        )
    )
    db.commit()


def _upsert_contact(
    db: Session,
    *,
    campaign_id: int,
    company: Company,
    name: str | None,
    title: str | None,
    normalized_title: str | None,
    role_score: float,
    contact_type: str,
    email: str | None,
    email_type: str | None,
    email_mx_ok: bool | None,
    phone: str | None,
    phone_type: str | None,
    source_kind: str,
    source_url: str,
    evidence_snippet: str,
    confidence: float,
    status: str,
    meta: dict[str, Any] | None = None,
) -> CampaignContact | None:
    """Apply suppression check BEFORE storage, then upsert idempotently."""
    if is_contact_suppressed(db, company=company, email=email, phone=phone, name=name):
        logger.info("Skipping suppressed contact for company=%s", company.id)
        return None

    name_key = normalize_name(name) if name else ""
    url_key = (source_url or "")[:1024]
    existing = db.scalar(
        select(CampaignContact).where(
            CampaignContact.campaign_id == campaign_id,
            CampaignContact.company_id == company.id,
            CampaignContact.name_key == name_key,
            CampaignContact.source_url == url_key,
        )
    )
    now = datetime.now(timezone.utc)
    if existing is None:
        row = CampaignContact(
            campaign_id=campaign_id,
            company_id=company.id,
            name=name,
            name_key=name_key,
            title=title,
            normalized_title=normalized_title,
            role_score=role_score,
            contact_type=contact_type,
            email=email,
            email_type=email_type,
            email_mx_ok=email_mx_ok,
            phone=phone,
            phone_type=phone_type,
            source_kind=source_kind,
            source_url=url_key,
            evidence_snippet=evidence_snippet,
            fetched_at=now,
            confidence=confidence,
            status=status,
            meta=meta,
        )
        db.add(row)
        db.flush()
        return row

    existing.title = title or existing.title
    existing.normalized_title = normalized_title or existing.normalized_title
    existing.role_score = max(existing.role_score or 0.0, role_score)
    existing.contact_type = contact_type
    if email and not existing.email:
        existing.email = email
        existing.email_type = email_type
        existing.email_mx_ok = email_mx_ok
    if phone and not existing.phone:
        existing.phone = phone
        existing.phone_type = phone_type
    existing.evidence_snippet = evidence_snippet or existing.evidence_snippet
    existing.fetched_at = now
    existing.confidence = confidence
    existing.status = status
    if meta:
        existing.meta = {**(existing.meta or {}), **meta}
    db.flush()
    return existing


def _campaign_contact_api_calls(db: Session, campaign_id: int) -> int:
    return int(
        db.scalar(
            select(func.coalesce(func.sum(ContactRun.api_calls), 0)).where(
                ContactRun.campaign_id == campaign_id
            )
        )
        or 0
    )


def _dedupe_candidates(candidates: list[_CandidateRecord]) -> list[_CandidateRecord]:
    """Dedupe people within a company by normalized name or email, keeping richest fields."""
    by_name: dict[str, _CandidateRecord] = {}
    by_email: dict[str, str] = {}

    for c in candidates:
        nkey = normalize_name(c.name)
        ekey = (c.email or "").strip().lower()
        target_key = nkey or (by_email.get(ekey) if ekey else "") or c.name.lower()
        if ekey and ekey in by_email:
            target_key = by_email[ekey]

        if target_key not in by_name:
            by_name[target_key] = c
            if ekey:
                by_email[ekey] = target_key
            continue

        cur = by_name[target_key]
        if not cur.title and c.title:
            cur.title = c.title
        if not cur.email and c.email:
            cur.email = c.email
            cur.email_type = c.email_type
        if not cur.phone and c.phone:
            cur.phone = c.phone
            cur.phone_type = c.phone_type
        # Prefer own website over secondary sources
        if cur.source_kind != "website" and c.source_kind == "website":
            cur.source_kind = c.source_kind
            cur.source_url = c.source_url
            cur.evidence_snippet = c.evidence_snippet
        if ekey:
            by_email[ekey] = target_key

    return list(by_name.values())


async def run_contact_find(
    db: Session,
    campaign_id: int,
    company_id: int,
    *,
    skip_network_if_mocked: bool = False,
) -> dict[str, Any]:
    """Run staged contact discovery for one accepted company. Idempotent."""
    campaign = db.get(LeadgenCampaign, campaign_id)
    company = db.get(Company, company_id)
    if campaign is None or company is None:
        return {"status": "missing", "contacts": 0}
    if campaign.status == "cancelled" or (campaign.config or {}).get("cancelled"):
        return {"status": "cancelled", "contacts": 0}

    cfg = dict(campaign.config or {})
    role = campaign.role or "Director"
    role_synonyms: list[str] = list(((cfg.get("expansion") or {}).get("role_synonyms")) or [])
    max_api_calls = int(cfg.get("max_contact_api_calls") or settings.leadgen_max_contact_api_calls)

    all_candidates: list[_CandidateRecord] = []
    company_emails: list[str] = []
    company_phones: list[str] = []
    fallback_url: str | None = company.website or (f"https://{company.domain}" if company.domain else None)
    news_results: list[dict[str, Any]] = []

    # Check pre-existing suppression at company level
    if is_contact_suppressed(db, company=company):
        _record_run(db, campaign_id=campaign_id, company_id=company_id, stage="website", status="skipped", error="suppressed_company")
        return {"status": "suppressed", "contacts": 0}

    # --- Stage 1: Company website pages ---
    t0 = datetime.now(timezone.utc)
    if company.domain or company.website:
        try:
            target = company.website or f"https://{company.domain}"
            pages, _is_js_heavy = await select_and_fetch_pages(target, db=db, limit=6)
            stage1_found = 0
            for page in pages:
                extraction = await extract_contacts_from_page(
                    company_name=company.name,
                    url=page.final_url or page.url,
                    page_text=page.text,
                    campaign_id=campaign_id,
                    db=db,
                )
                if extraction.company_emails or extraction.company_phones:
                    fallback_url = page.final_url or page.url
                company_emails.extend(extraction.company_emails)
                company_phones.extend(extraction.company_phones)
                for p in extraction.people:
                    email_type = None
                    personal_domain = False
                    if p.email:
                        email_type, personal_domain = classify_found_email(p.email)
                    phone_norm = normalize_phone(p.phone) if p.phone else None
                    all_candidates.append(
                        _CandidateRecord(
                            name=p.name,
                            title=p.title,
                            email=p.email.lower() if p.email else None,
                            email_type=email_type,
                            phone=phone_norm or p.phone,
                            phone_type="direct" if p.phone else None,
                            source_kind="website",
                            source_url=page.final_url or page.url,
                            evidence_snippet=p.evidence,
                            appears_current=True,
                            personal_domain=personal_domain,
                            meta={"personal_domain": True} if personal_domain else {},
                        )
                    )
                    stage1_found += 1
            _record_run(db, campaign_id=campaign_id, company_id=company_id, stage="website", status="ok", found_count=stage1_found, started_at=t0)
        except Exception as exc:
            _record_run(db, campaign_id=campaign_id, company_id=company_id, stage="website", status="failed", error=str(exc), started_at=t0)
    else:
        _record_run(db, campaign_id=campaign_id, company_id=company_id, stage="website", status="skipped", error="no_domain", started_at=t0)

    # Early check for stage 1 stopping rule (confidence >= 0.7)
    stop_after_stage1 = False
    if all_candidates:
        s1_scores = await score_titles_batch(
            [(c.name, c.title) for c in all_candidates],
            target_role=role,
            role_synonyms=role_synonyms,
            campaign_id=campaign_id,
            db=db,
        )
        for c in all_candidates:
            rs = s1_scores.get((c.name.lower().strip(), (c.title or "").lower().strip()), 0.3)
            conf = compute_confidence(source_kind=c.source_kind, role_score=rs, has_valid_evidence=True)
            if rs >= 0.5 and conf >= 0.7:
                stop_after_stage1 = True
                break

    # --- Stage 2: SERP snippets (NO LinkedIn fetching) ---
    stop_after_stage2 = stop_after_stage1
    if not stop_after_stage1 and _campaign_contact_api_calls(db, campaign_id) < max_api_calls:
        t1 = datetime.now(timezone.utc)
        try:
            snip_cands, news_results, api_calls = await discover_people_from_serp(
                company_name=company.name,
                company_domain=company.domain,
                role=role,
                role_synonyms=role_synonyms,
                location=campaign.location,
                campaign_id=campaign_id,
                db=db,
            )
            for sc in snip_cands:
                all_candidates.append(
                    _CandidateRecord(
                        name=sc.name,
                        title=sc.title,
                        email=None,
                        email_type=None,
                        phone=None,
                        phone_type=None,
                        source_kind=sc.source_kind,
                        source_url=sc.source_url,
                        evidence_snippet=sc.evidence_snippet,
                        appears_current=sc.appears_current,
                    )
                )
            _record_run(
                db,
                campaign_id=campaign_id,
                company_id=company_id,
                stage="serp",
                status="ok",
                found_count=len(snip_cands),
                api_calls=api_calls,
                started_at=t1,
            )
            if snip_cands:
                stop_after_stage2 = True
        except Exception as exc:
            _record_run(db, campaign_id=campaign_id, company_id=company_id, stage="serp", status="failed", error=str(exc), started_at=t1)

    # --- Stage 3: Secondary sources (only if still nothing) ---
    if not stop_after_stage2 and not all_candidates:
        t2 = datetime.now(timezone.utc)
        try:
            sec_results = await discover_secondary_contacts(
                db=db,
                campaign_id=campaign_id,
                company_id=company_id,
                company_name=company.name,
                news_results=news_results,
            )
            sec_found = 0
            for source_kind, url, extraction in sec_results:
                company_emails.extend(extraction.company_emails)
                company_phones.extend(extraction.company_phones)
                for p in extraction.people:
                    email_type = classify_found_email(p.email)[0] if p.email else None
                    all_candidates.append(
                        _CandidateRecord(
                            name=p.name,
                            title=p.title,
                            email=p.email.lower() if p.email else None,
                            email_type=email_type,
                            phone=normalize_phone(p.phone) if p.phone else None,
                            phone_type="direct" if p.phone else None,
                            source_kind=source_kind,
                            source_url=url,
                            evidence_snippet=p.evidence,
                            appears_current=True,
                        )
                    )
                    sec_found += 1
            _record_run(db, campaign_id=campaign_id, company_id=company_id, stage="secondary", status="ok", found_count=sec_found, started_at=t2)
        except Exception as exc:
            _record_run(db, campaign_id=campaign_id, company_id=company_id, stage="secondary", status="failed", error=str(exc), started_at=t2)

    # --- Stage 4: Dedupe, Rank, Email inference/MX, Persist, Company Fallback ---
    t3 = datetime.now(timezone.utc)
    deduped = _dedupe_candidates(all_candidates)
    scores = (
        await score_titles_batch(
            [(c.name, c.title) for c in deduped],
            target_role=role,
            role_synonyms=role_synonyms,
            campaign_id=campaign_id,
            db=db,
        )
        if deduped
        else {}
    )

    # Detect corporate email pattern ONLY from verbatim personal emails at company.domain
    email_samples = [
        (c.name, c.email)
        for c in deduped
        if c.email and c.email_type == "found" and not c.personal_domain
    ]
    pattern = detect_email_pattern(email_samples, company.domain) if company.domain else None
    domain_mx_ok = check_mx(company.domain) if company.domain else None

    ranked: list[tuple[float, float, _CandidateRecord, str, float]] = []
    for c in deduped:
        norm_t = normalize_title(c.title)
        rs = scores.get((c.name.lower().strip(), (c.title or "").lower().strip()), 0.3)
        conf = compute_confidence(
            source_kind=c.source_kind,
            role_score=rs,
            has_valid_evidence=bool(c.evidence_snippet),
            appears_current=c.appears_current,
        )
        sw = seniority_weight(norm_t)
        ranked.append((rs, sw, c, norm_t, conf))

    ranked.sort(key=lambda x: (-x[0], -x[1], -x[4]))

    selected_count = 0
    persisted_count = 0
    has_good_person = False

    for _idx, (rs, _sw, c, norm_t, conf) in enumerate(ranked):
        email = c.email
        email_type = c.email_type
        if not email and pattern and company.domain:
            inferred = infer_email(c.name, company.domain, pattern)
            if inferred:
                email = inferred
                email_type = "inferred"

        mx_ok = None
        if email and "@" in email:
            em_dom = email.split("@", 1)[1]
            mx_ok = domain_mx_ok if em_dom == company.domain else check_mx(em_dom)

        status = "candidate"
        if rs >= 0.5 and selected_count < 3:
            status = "selected"
            selected_count += 1
        if conf >= 0.5:
            has_good_person = True

        saved = _upsert_contact(
            db,
            campaign_id=campaign_id,
            company=company,
            name=c.name,
            title=c.title,
            normalized_title=norm_t or None,
            role_score=rs,
            contact_type="person",
            email=email,
            email_type=email_type,
            email_mx_ok=mx_ok,
            phone=c.phone,
            phone_type=c.phone_type,
            source_kind=c.source_kind,
            source_url=c.source_url,
            evidence_snippet=c.evidence_snippet,
            confidence=conf,
            status=status,
            meta=c.meta or None,
        )
        if saved is not None:
            persisted_count += 1

    fallback_used = False
    if not has_good_person:
        fb = build_company_fallback(
            company,
            company_emails=company_emails,
            company_phones=company_phones,
            source_url=fallback_url,
        )
        if fb is not None:
            saved_fb = _upsert_contact(
                db,
                campaign_id=campaign_id,
                company=company,
                name=None,
                title=fb.title,
                normalized_title="company contact only",
                role_score=0.0,
                contact_type="company",
                email=fb.email,
                email_type=fb.email_type,
                email_mx_ok=fb.email_mx_ok,
                phone=fb.phone,
                phone_type=fb.phone_type,
                source_kind=fb.source_kind,
                source_url=fb.source_url,
                evidence_snippet=fb.evidence_snippet,
                confidence=fb.confidence,
                status="selected",
            )
            if saved_fb is not None:
                persisted_count += 1
                fallback_used = True

    db.commit()
    _record_run(
        db,
        campaign_id=campaign_id,
        company_id=company_id,
        stage="rank_fallback",
        status="ok",
        found_count=persisted_count,
        error="fallback_company_only" if fallback_used else None,
        started_at=t3,
    )
    return {
        "status": "ok",
        "contacts": persisted_count,
        "selected_people": selected_count,
        "fallback_used": fallback_used,
    }


async def _handle_contact_find(db: Session, payload: dict[str, Any]) -> None:
    await run_contact_find(db, int(payload["campaign_id"]), int(payload["company_id"]))


register_handler("contact_find", _handle_contact_find)
