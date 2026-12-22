#!/usr/bin/env python3
"""Run a Postgres-backed leadgen job worker process (safe to run N instances concurrently).

Usage:
    python scripts/leadgen_worker.py --poll-interval 1.0
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import socket
import sys
import uuid
from pathlib import Path

API_DIR = Path(__file__).resolve().parents[1] / "apps" / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))
os.chdir(API_DIR)  # Ensure pydantic-settings loads apps/api/.env

from app.db.session import SessionLocal  # noqa: E402
from app.modules.leadgen import pipeline as _pipeline  # noqa: F401, E402; register handlers
from app.modules.leadgen.queue import claim_next_job, complete_job, fail_job, get_handler  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("leadgen_worker")


async def run_worker(*, poll_interval: float = 1.0, max_jobs: int | None = None) -> None:
    worker_id = f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:8]}"
    logger.info("Starting leadgen worker %s", worker_id)
    processed = 0

    while max_jobs is None or processed < max_jobs:
        with SessionLocal() as db:
            job = claim_next_job(db, worker_id)
            if job is None:
                await asyncio.sleep(poll_interval)
                continue

            handler = get_handler(job.job_type)
            if handler is None:
                fail_job(db, job.id, f"No handler registered for job_type={job.job_type}")
                processed += 1
                continue

            logger.info(
                "Claimed job_id=%s job_type=%s campaign_id=%s attempt=%s",
                job.id,
                job.job_type,
                job.campaign_id,
                job.attempts,
            )
            try:
                await handler(db, dict(job.payload or {}))
                complete_job(db, job.id)
                logger.info("Completed job_id=%s", job.id)
            except Exception as exc:
                db.rollback()
                fail_job(db, job.id, str(exc))
                logger.exception("Failed job_id=%s: %s", job.id, exc)
            processed += 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Run leadgen Postgres job worker.")
    parser.add_argument("--poll-interval", type=float, default=1.0)
    parser.add_argument("--max-jobs", type=int, default=None)
    args = parser.parse_args()
    asyncio.run(run_worker(poll_interval=args.poll_interval, max_jobs=args.max_jobs))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
