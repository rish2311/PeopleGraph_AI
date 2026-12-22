#!/usr/bin/env python3
"""Run a Day 1 leadgen discovery campaign directly without a background worker.

Usage:
    python scripts/leadgen_run.py --industry "Manufacturing" --location "Bangalore" --role "Plant Head"
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)

ORIG_CWD = Path.cwd()
API_DIR = Path(__file__).resolve().parents[1] / "apps" / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))
os.chdir(API_DIR)  # Ensure pydantic-settings loads apps/api/.env

from app.db.session import SessionLocal  # noqa: E402
from app.modules.leadgen.pipeline import run_campaign  # noqa: E402
from app.modules.leadgen.schemas import LeadgenCampaignCreate  # noqa: E402
from app.modules.leadgen.service import create_leadgen_campaign, export_campaign_csv  # noqa: E402


async def _main() -> int:
    parser = argparse.ArgumentParser(description="Run leadgen company discovery inline.")
    parser.add_argument("--industry", default="")
    parser.add_argument("--location", default="")
    parser.add_argument("--role", default="")
    parser.add_argument("--max-seeds", type=int, default=None)
    parser.add_argument("--max-companies", type=int, default=None)
    parser.add_argument("--concurrency", type=int, default=12, help="Concurrent enrich workers (default: 12)")
    parser.add_argument("--resume-campaign-id", type=int, default=None, help="Resume an existing campaign ID")
    parser.add_argument("--export-only", action="store_true", help="Export existing results for --resume-campaign-id without running LLM/fetch")
    parser.add_argument("--export", default="", help="Optional path to write CSV export")
    args = parser.parse_args()

    with SessionLocal() as db:
        if args.resume_campaign_id is not None:
            campaign_id = args.resume_campaign_id
            if args.export_only:
                from app.modules.leadgen.pipeline import compute_campaign_summary

                summary = compute_campaign_summary(db, campaign_id)
            else:
                print(f"Resuming leadgen campaign #{campaign_id} (concurrency={args.concurrency})")
                summary = await run_campaign(
                    db,
                    campaign_id,
                    session_factory=SessionLocal,
                    enrich_concurrency=args.concurrency,
                    resume=True,
                )
        else:
            if not args.industry or not args.location:
                parser.error("--industry and --location are required unless --resume-campaign-id is set")
            campaign = create_leadgen_campaign(
                db,
                None,
                LeadgenCampaignCreate(
                    industry=args.industry,
                    location=args.location,
                    role=args.role,
                    max_seeds=args.max_seeds,
                    max_companies=args.max_companies,
                ),
                enqueue_job=False,
            )
            campaign_id = campaign.id
            print(f"Created leadgen campaign #{campaign_id}: {campaign.industry} / {campaign.location}")
            summary = await run_campaign(
                db,
                campaign_id,
                session_factory=SessionLocal,
                enrich_concurrency=args.concurrency,
            )
        print(json.dumps(summary, indent=2))
        if args.export:
            csv_data = export_campaign_csv(db, campaign_id)
            out_path = Path(args.export)
            if not out_path.is_absolute():
                out_path = ORIG_CWD / out_path
            out_path.write_text(csv_data, encoding="utf-8")
            print(f"Wrote CSV export to {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_main()))
