"""Leadgen discovery pipeline, saturation loop, and job handlers (Task 9)."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import (
    Company,
    CompanySource,
    FetchCache,
    LeadgenCampaign,
    LeadgenCampaignCompany,
    LlmUsage,
    RawHitRecord,
    SearchSeed,
)
from app.modules.leadgen.classify import classify_company
from app.modules.leadgen.expand import Expansion, build_seeds, expand_campaign
from app.modules.leadgen.fetcher import fetch_url
from app.modules.leadgen.geo import filter_points_in_radius, geocode, make_grid
from app.modules.leadgen.normalize import upsert_hit
from app.modules.leadgen.queue import (
    enqueue,
    pending_job_count,
    register_handler,
)
from app.modules.leadgen.saturation import is_saturated
from app.modules.leadgen.sources.base import RawHit, SeedInput, Source
from app.modules.leadgen.sources.places import PlacesSource
from app.modules.leadgen.sources.serp import SerperSource

logger = logging.getLogger(__name__)


def _campaign_cfg(campaign: LeadgenCampaign) -> dict[str, Any]:
    cfg = dict(campaign.config or {})
    cfg.setdefault("max_seeds", settings.leadgen_max_seeds)
    cfg.setdefault("max_companies", settings.leadgen_max_companies)
    cfg.setdefault("max_llm_tokens", settings.leadgen_max_llm_tokens)
    cfg.setdefault("max_api_calls", settings.leadgen_max_api_calls)
    cfg.setdefault("api_calls_used", 0)
    cfg.setdefault("batch_rates", [])
    cfg.setdefault("discovery_done", False)
    return cfg


def _llm_tokens_used(db: Session, campaign_id: int) -> int:
    row = db.execute(
        select(
            func.coalesce(func.sum(LlmUsage.input_tokens), 0),
            func.coalesce(func.sum(LlmUsage.output_tokens), 0),
        ).where(LlmUsage.campaign_id == campaign_id)
    ).one()
    return int(row[0] or 0) + int(row[1] or 0)


def _unique_campaign_companies(db: Session, campaign_id: int) -> int:
    return int(
        db.scalar(
            select(func.count(LeadgenCampaignCompany.company_id)).where(
                LeadgenCampaignCompany.campaign_id == campaign_id
            )
        )
        or 0
    )


def compute_campaign_summary(
    db: Session,
    campaign_id: int,
    *,
    stop_reason: str | None = None,
) -> dict[str, Any]:
    seeds_run = int(
        db.scalar(
            select(func.count(SearchSeed.id)).where(
                SearchSeed.campaign_id == campaign_id,
                SearchSeed.status.in_(("done", "failed")),
            )
        )
        or 0
    )
    raw_hits = int(
        db.scalar(
            select(func.count(RawHitRecord.id)).where(RawHitRecord.campaign_id == campaign_id)
        )
        or 0
    )
    status_rows = db.execute(
        select(LeadgenCampaignCompany.status, func.count(LeadgenCampaignCompany.company_id))
        .where(LeadgenCampaignCompany.campaign_id == campaign_id)
        .group_by(LeadgenCampaignCompany.status)
    ).all()
    counts = {"accepted": 0, "candidate": 0, "rejected": 0, "pending": 0}
    for st, cnt in status_rows:
        counts[st] = int(cnt)
    unique_companies = sum(counts.values())

    source_rows = db.execute(
        select(CompanySource.source, func.count(CompanySource.id))
        .where(CompanySource.campaign_id == campaign_id)
        .group_by(CompanySource.source)
    ).all()
    per_source_yield = {src: int(cnt) for src, cnt in source_rows}

    token_row = db.execute(
        select(
            func.coalesce(func.sum(LlmUsage.input_tokens), 0),
            func.coalesce(func.sum(LlmUsage.output_tokens), 0),
        ).where(LlmUsage.campaign_id == campaign_id)
    ).one()

    campaign = db.get(LeadgenCampaign, campaign_id)
    existing_summary = dict((campaign.summary if campaign else None) or {})
    return {
        "seeds_run": seeds_run,
        "raw_hits": raw_hits,
        "unique_companies": unique_companies,
        "accepted": counts["accepted"],
        "candidate": counts["candidate"],
        "rejected": counts["rejected"],
        "pending": counts["pending"],
        "per_source_yield": per_source_yield,
        "llm_input_tokens": int(token_row[0] or 0),
        "llm_output_tokens": int(token_row[1] or 0),
        "stop_reason": stop_reason or existing_summary.get("stop_reason"),
    }


def _finalize_if_complete(db: Session, campaign_id: int) -> None:
    campaign = db.get(LeadgenCampaign, campaign_id)
    if campaign is None:
        return
    cfg = _campaign_cfg(campaign)
    if not cfg.get("discovery_done"):
        return
    remaining = int(
        db.scalar(
            select(func.count(LeadgenCampaignCompany.company_id)).where(
                LeadgenCampaignCompany.campaign_id == campaign_id,
                LeadgenCampaignCompany.status == "pending",
            )
        )
        or 0
    )
    if remaining == 0:
        campaign.status = "done"
        campaign.finished_at = datetime.now(timezone.utc)
        campaign.summary = compute_campaign_summary(db, campaign_id, stop_reason=cfg.get("stop_reason"))
        db.commit()


def _check_cost_guards(db: Session, campaign: LeadgenCampaign, cfg: dict[str, Any]) -> str | None:
    if _unique_campaign_companies(db, campaign.id) >= int(cfg["max_companies"]):
        return "max_companies"
    if _llm_tokens_used(db, campaign.id) >= int(cfg["max_llm_tokens"]):
        return "max_llm_tokens"
    if int(cfg.get("api_calls_used", 0)) >= int(cfg["max_api_calls"]):
        return "max_api_calls"
    return None


async def run_campaign_expand(
    db: Session,
    campaign_id: int,
    *,
    enqueue_next: bool = True,
) -> list[int]:
    """Expand a campaign into sub-segments, geocode areas, build seeds, persist them."""
    campaign = db.get(LeadgenCampaign, campaign_id)
    if campaign is None or campaign.status == "cancelled" or (campaign.config or {}).get("cancelled"):
        logger.info("campaign_expand: campaign %s missing or cancelled", campaign_id)
        return []

    # Idempotency: if seeds already exist, don't duplicate expansion.
    existing_seed_ids = list(
        db.scalars(
            select(SearchSeed.id)
            .where(SearchSeed.campaign_id == campaign_id)
            .order_by(SearchSeed.priority.asc(), SearchSeed.id.asc())
        ).all()
    )
    if existing_seed_ids:
        return existing_seed_ids

    campaign.status = "expanding"
    db.commit()
    logger.info("campaign=%s expanding (%s / %s)...", campaign_id, campaign.industry, campaign.location)

    cfg = _campaign_cfg(campaign)
    expansion: Expansion = await expand_campaign(
        campaign.industry,
        campaign.location,
        campaign.role,
        campaign_id=campaign.id,
        db=db,
    )

    center = await geocode(campaign.location)
    area_points: list[tuple[str, float, float]] = []
    grid_points: list[tuple[float, float]] = []
    if center is not None:
        raw_named = []
        for area in expansion.areas[:15]:
            pt = await geocode(f"{area}, {campaign.location}")
            if pt is not None:
                raw_named.append((area, pt))
        kept = filter_points_in_radius(center, raw_named, settings.leadgen_grid_radius_km)
        area_points = [(name, pt.lat, pt.lng) for name, pt in kept]
        grid_points = [
            (pt.lat, pt.lng)
            for pt in make_grid(center, settings.leadgen_grid_radius_km, settings.leadgen_grid_step_km)
        ]

    seed_specs = build_seeds(
        expansion,
        location=campaign.location,
        area_points=area_points,
        grid_points=grid_points,
        radius_m=max(2000, int(settings.leadgen_grid_step_km * 1000)),
        max_seeds=int(cfg["max_seeds"]),
    )

    cfg["expansion"] = expansion.model_dump()
    if center is not None:
        cfg["center"] = {"lat": center.lat, "lng": center.lng}
    campaign.config = cfg
    campaign.status = "discovering"

    seed_rows: list[SearchSeed] = []
    for spec in seed_specs:
        row = SearchSeed(
            campaign_id=campaign.id,
            kind=spec.kind,
            query=spec.query,
            sub_segment=spec.sub_segment,
            lat=spec.lat,
            lng=spec.lng,
            radius_m=spec.radius_m,
            priority=spec.priority,
            status="pending",
        )
        db.add(row)
        seed_rows.append(row)
    db.commit()

    seed_ids = [r.id for r in seed_rows]
    logger.info("campaign=%s expansion complete: %d seeds created (%d geocoded areas)", campaign_id, len(seed_ids), len(area_points))
    if enqueue_next and seed_ids:
        first_batch = seed_ids[: settings.leadgen_batch_size]
        enqueue(
            db,
            "campaign_discover_batch",
            {"campaign_id": campaign.id, "seed_ids": first_batch},
            campaign_id=campaign.id,
            dedupe_key=f"batch:{campaign.id}:{first_batch[0]}",
        )
    elif enqueue_next:
        cfg["discovery_done"] = True
        cfg["stop_reason"] = "no_seeds"
        campaign.config = cfg
        db.commit()
        _finalize_if_complete(db, campaign.id)
    return seed_ids


def _default_sources() -> dict[str, Source]:
    return {
        "places": PlacesSource(),
        "serp": SerperSource(),
    }


async def run_discover_batch(
    db: Session,
    campaign_id: int,
    seed_ids: list[int],
    *,
    sources: dict[str, Source] | None = None,
    enqueue_next: bool = True,
) -> list[int]:
    """Run one batch of seeds, normalize/dedupe hits, and enqueue enrich jobs."""
    campaign = db.get(LeadgenCampaign, campaign_id)
    if campaign is None or campaign.status == "cancelled" or (campaign.config or {}).get("cancelled"):
        return []
    cfg = _campaign_cfg(campaign)
    src_map = sources or _default_sources()

    new_company_ids: list[int] = []
    batch_new_count = 0

    seeds = list(
        db.scalars(
            select(SearchSeed)
            .where(SearchSeed.campaign_id == campaign_id, SearchSeed.id.in_(seed_ids))
            .order_by(SearchSeed.priority.asc(), SearchSeed.id.asc())
        ).all()
    )

    for seed in seeds:
        if seed.status == "done":
            continue  # idempotent skip
        source = src_map.get(seed.kind)
        if source is None:
            seed.status = "failed"
            seed.error = f"unknown_source:{seed.kind}"
            db.commit()
            continue

        seed_in = SeedInput(
            id=seed.id,
            kind=seed.kind,
            query=seed.query,
            sub_segment=seed.sub_segment,
            lat=seed.lat,
            lng=seed.lng,
            radius_m=seed.radius_m,
        )
        try:
            hits: list[RawHit] = await source.run(seed_in)
            cfg["api_calls_used"] = int(cfg.get("api_calls_used", 0)) + 1
            seed_new = 0
            for hit in hits:
                db.add(
                    RawHitRecord(
                        campaign_id=campaign.id,
                        seed_id=seed.id,
                        source=hit.source,
                        name=hit.name,
                        address=hit.address,
                        phone=hit.phone,
                        website=hit.website,
                        lat=hit.lat,
                        lng=hit.lng,
                        external_id=hit.external_id,
                        payload=hit.payload or None,
                    )
                )
                company, _is_new_global, is_new_link = upsert_hit(
                    db,
                    campaign_id=campaign.id,
                    seed_id=seed.id,
                    hit=hit,
                )
                if company is not None and is_new_link:
                    seed_new += 1
                    batch_new_count += 1
                    new_company_ids.append(company.id)
                    if enqueue_next:
                        enqueue(
                            db,
                            "company_enrich",
                            {"campaign_id": campaign.id, "company_id": company.id},
                            campaign_id=campaign.id,
                            dedupe_key=f"enrich:{campaign.id}:{company.id}",
                        )
            seed.status = "done"
            seed.result_count = len(hits)
            seed.new_company_count = seed_new
            seed.error = None
            db.commit()
        except Exception as exc:
            db.rollback()
            seed = db.get(SearchSeed, seed.id)
            if seed is not None:
                seed.status = "failed"
                seed.error = str(exc)[:500]
                db.commit()
            logger.warning("Seed %s failed: %s", seed.id if seed else "?", exc)

    unique_seen = _unique_campaign_companies(db, campaign_id)
    new_rate = (batch_new_count / unique_seen) if unique_seen > 0 else 0.0
    batch_rates = list(cfg.get("batch_rates") or [])
    batch_rates.append(round(new_rate, 4))
    cfg["batch_rates"] = batch_rates

    stop_reason = _check_cost_guards(db, campaign, cfg)
    if stop_reason is None and is_saturated(batch_rates):
        stop_reason = "saturated"

    remaining_seed_ids = list(
        db.scalars(
            select(SearchSeed.id)
            .where(SearchSeed.campaign_id == campaign_id, SearchSeed.status == "pending")
            .order_by(SearchSeed.priority.asc(), SearchSeed.id.asc())
        ).all()
    )

    if stop_reason is not None or not remaining_seed_ids:
        cfg["discovery_done"] = True
        cfg["stop_reason"] = stop_reason or "exhausted_seeds"
        campaign.config = cfg
        campaign.summary = compute_campaign_summary(db, campaign_id, stop_reason=cfg["stop_reason"])
        db.commit()
        _finalize_if_complete(db, campaign_id)
    else:
        campaign.config = cfg
        campaign.summary = compute_campaign_summary(db, campaign_id)
        db.commit()
        if enqueue_next:
            pending_enrich = pending_job_count(
                db, job_type="company_enrich", campaign_id=campaign_id
            )
            delay = timedelta(seconds=30) if pending_enrich > settings.leadgen_enrich_backpressure_limit else None
            next_batch = remaining_seed_ids[: settings.leadgen_batch_size]
            enqueue(
                db,
                "campaign_discover_batch",
                {"campaign_id": campaign_id, "seed_ids": next_batch},
                campaign_id=campaign_id,
                run_after=(datetime.now(timezone.utc) + delay) if delay else None,
                dedupe_key=f"batch:{campaign_id}:{next_batch[0]}",
            )

    return new_company_ids


async def run_company_enrich(db: Session, campaign_id: int, company_id: int) -> str | None:
    """Fetch company homepage (if any) and classify against campaign criteria."""
    campaign = db.get(LeadgenCampaign, campaign_id)
    company = db.get(Company, company_id)
    link = db.get(LeadgenCampaignCompany, (campaign_id, company_id))
    if campaign is None or company is None or link is None:
        return None
    if campaign.status == "cancelled" or (campaign.config or {}).get("cancelled"):
        return None
    if link.status != "pending":
        return link.status  # idempotent

    homepage_text = ""
    target_url = company.website or (f"https://{company.domain}" if company.domain else None)
    if target_url:
        fetched = await fetch_url(target_url, db=db)
        homepage_text = fetched.text

    classification, status = await classify_company(
        industry=campaign.industry,
        location=campaign.location,
        name=company.name,
        domain=company.domain,
        address=company.address,
        places_types=company.places_types if isinstance(company.places_types, list) else None,
        homepage_text=homepage_text,
        campaign_id=campaign.id,
        db=db,
    )

    link.status = status
    link.is_company = classification.is_company
    link.matches_industry = classification.matches_industry
    link.location_ok = classification.location_ok
    link.confidence = classification.confidence
    link.sub_segment = classification.sub_segment
    link.summary = classification.one_line_summary
    db.commit()

    if status == "accepted":
        enqueue(
            db,
            "contact_find",
            {"campaign_id": campaign_id, "company_id": company_id},
            campaign_id=campaign_id,
            dedupe_key=f"contact:{campaign_id}:{company_id}",
        )

    _finalize_if_complete(db, campaign_id)
    return status


async def run_campaign(
    db: Session,
    campaign_id: int,
    *,
    sources: dict[str, Source] | None = None,
    session_factory: Any | None = None,
    enrich_concurrency: int = 12,
    resume: bool = False,
) -> dict[str, Any]:
    """Run an entire campaign inline without a background worker (for CLI / tests).

    When ``session_factory`` is provided, enrichment runs concurrently with
    ``enrich_concurrency`` workers (each using its own DB session).
    When ``resume=True``, any already-pending companies are also enriched.
    """
    seed_ids = await run_campaign_expand(db, campaign_id, enqueue_next=False)
    batch_size = max(1, int(settings.leadgen_batch_size))

    async def _enrich_many(company_ids: list[int]) -> None:
        if not company_ids:
            return
        if session_factory is None or enrich_concurrency <= 1:
            for idx, cid in enumerate(company_ids, 1):
                await run_company_enrich(db, campaign_id, cid)
                if idx % 10 == 0 or idx == len(company_ids):
                    logger.info("campaign=%s enriched %d/%d companies", campaign_id, idx, len(company_ids))
            return

        # Release any open read transaction before long concurrent work so Postgres
        # does not close the outer connection with IdleInTransactionSessionTimeout.
        db.commit()

        sem = asyncio.Semaphore(max(1, enrich_concurrency))
        done = 0
        succeeded = 0
        failed = 0
        total = len(company_ids)

        async def _worker(cid: int) -> None:
            nonlocal done, succeeded, failed
            async with sem:
                with session_factory() as task_db:
                    try:
                        await run_company_enrich(task_db, campaign_id, cid)
                        succeeded += 1
                    except Exception as exc:
                        task_db.rollback()
                        failed += 1
                        logger.warning("campaign=%s enrich failed for company=%s: %s", campaign_id, cid, exc)
                done += 1
                if done % 10 == 0 or done == total:
                    logger.info(
                        "campaign=%s enrich progress %d/%d (ok=%d, failed=%d)",
                        campaign_id,
                        done,
                        total,
                        succeeded,
                        failed,
                    )

        await asyncio.gather(*(_worker(cid) for cid in company_ids))

    if resume:
        pending_ids = list(
            db.scalars(
                select(LeadgenCampaignCompany.company_id).where(
                    LeadgenCampaignCompany.campaign_id == campaign_id,
                    LeadgenCampaignCompany.status == "pending",
                )
            ).all()
        )
        if pending_ids:
            logger.info("campaign=%s resuming %d pending companies...", campaign_id, len(pending_ids))
            await _enrich_many(pending_ids)

    pending_seed_ids = list(
        db.scalars(
            select(SearchSeed.id)
            .where(SearchSeed.campaign_id == campaign_id, SearchSeed.status == "pending")
            .order_by(SearchSeed.priority.asc(), SearchSeed.id.asc())
        ).all()
    ) if resume else seed_ids

    for i in range(0, len(pending_seed_ids), batch_size):
        campaign = db.get(LeadgenCampaign, campaign_id)
        if campaign is None:
            break
        cfg = _campaign_cfg(campaign)
        if cfg.get("discovery_done"):
            break
        batch = pending_seed_ids[i : i + batch_size]
        logger.info("campaign=%s discovering batch seeds %d-%d of %d", campaign_id, i + 1, i + len(batch), len(pending_seed_ids))
        new_company_ids = await run_discover_batch(
            db, campaign_id, batch, sources=sources, enqueue_next=False
        )
        logger.info("campaign=%s enriching %d new companies (concurrency=%d)...", campaign_id, len(new_company_ids), enrich_concurrency if session_factory else 1)
        await _enrich_many(new_company_ids)

    campaign = db.get(LeadgenCampaign, campaign_id)
    if campaign is not None:
        cfg = _campaign_cfg(campaign)
        cfg["discovery_done"] = True
        campaign.config = cfg
        db.commit()
        _finalize_if_complete(db, campaign_id)
        return campaign.summary or compute_campaign_summary(db, campaign_id)
    return {}


async def cleanup_fetch_cache(db: Session, *, max_age_days: int | None = None) -> int:
    ttl = max_age_days if max_age_days is not None else settings.leadgen_fetch_cache_ttl_days
    cutoff = datetime.now(timezone.utc) - timedelta(days=ttl)
    res = db.execute(delete(FetchCache).where(FetchCache.fetched_at < cutoff))
    db.commit()
    return int(res.rowcount or 0)


# --- Registered job handlers ---


async def _handle_expand(db: Session, payload: dict[str, Any]) -> None:
    await run_campaign_expand(db, int(payload["campaign_id"]), enqueue_next=True)


async def _handle_discover_batch(db: Session, payload: dict[str, Any]) -> None:
    await run_discover_batch(
        db,
        int(payload["campaign_id"]),
        [int(x) for x in payload.get("seed_ids") or []],
        enqueue_next=True,
    )


async def _handle_company_enrich(db: Session, payload: dict[str, Any]) -> None:
    await run_company_enrich(db, int(payload["campaign_id"]), int(payload["company_id"]))


async def _handle_fetch_cache_cleanup(db: Session, payload: dict[str, Any]) -> None:
    await cleanup_fetch_cache(db, max_age_days=payload.get("max_age_days"))


def register_leadgen_handlers() -> None:
    register_handler("campaign_expand", _handle_expand)
    register_handler("campaign_discover_batch", _handle_discover_batch)
    register_handler("company_enrich", _handle_company_enrich)
    register_handler("fetch_cache_cleanup", _handle_fetch_cache_cleanup)


register_leadgen_handlers()
from app.modules.leadgen.contacts import pipeline as _contacts_pipeline  # noqa: F401, E402; register contact_find
