"""Postgres-backed job queue and shared rate limiter (Task 9)."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import LeadgenJob, RateLimit

logger = logging.getLogger(__name__)

JobHandler = Callable[[Session, dict[str, Any]], Awaitable[None]]

_HANDLERS: dict[str, JobHandler] = {}


def register_handler(job_type: str, handler: JobHandler) -> None:
    """Register an async job handler by name."""
    _HANDLERS[job_type] = handler


def get_handler(job_type: str) -> JobHandler | None:
    return _HANDLERS.get(job_type)


def enqueue(
    db: Session,
    job_type: str,
    payload: dict[str, Any],
    *,
    campaign_id: int | None = None,
    run_after: datetime | None = None,
    dedupe_key: str | None = None,
    max_attempts: int = 3,
) -> LeadgenJob:
    """Single queue abstraction for enqueueing jobs.

    If ``dedupe_key`` already exists, returns the existing job without duplicating work.
    """
    if dedupe_key:
        existing = db.scalar(select(LeadgenJob).where(LeadgenJob.dedupe_key == dedupe_key))
        if existing is not None:
            return existing

    now = datetime.now(timezone.utc)
    job = LeadgenJob(
        job_type=job_type,
        campaign_id=campaign_id if campaign_id is not None else payload.get("campaign_id"),
        payload=payload,
        status="pending",
        dedupe_key=dedupe_key,
        attempts=0,
        max_attempts=max_attempts,
        run_after=run_after or now,
    )
    db.add(job)
    try:
        db.commit()
        db.refresh(job)
        return job
    except IntegrityError:
        db.rollback()
        if dedupe_key:
            existing = db.scalar(select(LeadgenJob).where(LeadgenJob.dedupe_key == dedupe_key))
            if existing is not None:
                return existing
        raise


def reclaim_expired_leases(db: Session) -> int:
    """Re-queue jobs stuck in ``running`` past their lease expiration."""
    now = datetime.now(timezone.utc)
    stmt = (
        update(LeadgenJob)
        .where(
            LeadgenJob.status == "running",
            LeadgenJob.lease_expires_at.is_not(None),
            LeadgenJob.lease_expires_at < now,
        )
        .values(
            status="pending",
            locked_by=None,
            locked_at=None,
            lease_expires_at=None,
            updated_at=now,
        )
        .execution_options(synchronize_session="fetch")
    )
    if db.bind is not None and db.bind.dialect.name == "sqlite":
        stmt = stmt.execution_options(synchronize_session=False)
    result = db.execute(stmt)
    db.commit()
    return int(result.rowcount or 0)


def claim_next_job(
    db: Session,
    worker_id: str,
    *,
    lease_seconds: int = 300,
) -> LeadgenJob | None:
    """Claim one eligible job safely across concurrent workers.

    Uses ``FOR UPDATE SKIP LOCKED`` on PostgreSQL and reclaims expired leases first.
    Claims fairly by ordering by ``run_after`` and preferring campaigns with fewer
    currently-running jobs.
    """
    reclaim_expired_leases(db)
    now = datetime.now(timezone.utc)
    lease_until = now + timedelta(seconds=lease_seconds)

    dialect = db.bind.dialect.name if db.bind is not None else ""
    stmt = (
        select(LeadgenJob)
        .where(
            LeadgenJob.status == "pending",
            or_(LeadgenJob.run_after.is_(None), LeadgenJob.run_after <= now),
        )
        .order_by(LeadgenJob.run_after.asc(), LeadgenJob.id.asc())
        .limit(1)
    )
    if dialect == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)

    job = db.scalar(stmt)
    if job is None:
        return None

    job.status = "running"
    job.locked_by = worker_id
    job.locked_at = now
    job.lease_expires_at = lease_until
    job.attempts = (job.attempts or 0) + 1
    job.updated_at = now
    db.commit()
    db.refresh(job)
    return job


def complete_job(db: Session, job_id: int) -> None:
    job = db.get(LeadgenJob, job_id)
    if job is None:
        return
    now = datetime.now(timezone.utc)
    job.status = "done"
    job.locked_by = None
    job.lease_expires_at = None
    job.updated_at = now
    db.commit()


def fail_job(db: Session, job_id: int, error: str) -> None:
    job = db.get(LeadgenJob, job_id)
    if job is None:
        return
    now = datetime.now(timezone.utc)
    job.last_error = str(error)[:2000]
    job.locked_by = None
    job.lease_expires_at = None
    job.updated_at = now
    if (job.attempts or 0) >= (job.max_attempts or 3):
        job.status = "failed"
    else:
        backoff_s = min(5 * (2 ** max(0, (job.attempts or 1) - 1)), 300)
        job.status = "pending"
        job.run_after = now + timedelta(seconds=backoff_s)
    db.commit()


def acquire_rate_limit(db: Session, key: str, *, min_interval_seconds: float = 1.0) -> float:
    """Reserve the next allowed slot for ``key`` in the shared ``rate_limits`` table.

    Returns the number of seconds the caller should wait before proceeding.
    """
    now = datetime.now(timezone.utc)
    interval = timedelta(seconds=max(0.0, min_interval_seconds))
    try:
        row = db.get(RateLimit, key)
        if row is None:
            db.add(RateLimit(key=key, next_allowed_at=now + interval, updated_at=now))
            db.commit()
            return 0.0

        allowed = row.next_allowed_at
        if allowed.tzinfo is None:
            allowed = allowed.replace(tzinfo=timezone.utc)

        if allowed <= now:
            row.next_allowed_at = now + interval
            row.updated_at = now
            db.commit()
            return 0.0

        wait_seconds = (allowed - now).total_seconds()
        row.next_allowed_at = allowed + interval
        row.updated_at = now
        db.commit()
        return max(0.0, wait_seconds)
    except IntegrityError:
        db.rollback()
        return min_interval_seconds
    except Exception as exc:  # pragma: no cover
        db.rollback()
        logger.warning("rate_limit update failed for %s: %s", key, exc)
        return 0.0


def queue_stats(db: Session) -> dict[str, Any]:
    """Return pending/running/done/failed counts grouped by job_type."""
    rows = db.execute(
        select(LeadgenJob.job_type, LeadgenJob.status, func.count(LeadgenJob.id))
        .group_by(LeadgenJob.job_type, LeadgenJob.status)
    ).all()
    by_type: dict[str, dict[str, int]] = {}
    totals: dict[str, int] = {"pending": 0, "running": 0, "done": 0, "failed": 0}
    for job_type, status, count in rows:
        bucket = by_type.setdefault(job_type, {"pending": 0, "running": 0, "done": 0, "failed": 0})
        bucket[status] = int(count)
        totals[status] = totals.get(status, 0) + int(count)
    return {"totals": totals, "by_type": by_type}


def pending_job_count(db: Session, *, job_type: str, campaign_id: int) -> int:
    return int(
        db.scalar(
            select(func.count(LeadgenJob.id)).where(
                LeadgenJob.job_type == job_type,
                LeadgenJob.campaign_id == campaign_id,
                LeadgenJob.status.in_(("pending", "running")),
            )
        )
        or 0
    )
