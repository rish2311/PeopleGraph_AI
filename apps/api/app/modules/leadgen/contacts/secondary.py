"""Secondary contact sources: news mentions, careers pages, directory URLs (Day 2 Task 5)."""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import CompanySource
from app.modules.leadgen.contacts.extract import PageExtraction, extract_contacts_from_page
from app.modules.leadgen.fetcher import fetch_url

logger = logging.getLogger(__name__)


async def discover_secondary_contacts(
    *,
    db: Session,
    campaign_id: int,
    company_id: int,
    company_name: str,
    news_results: list[dict[str, Any]] | None = None,
    max_pages: int = 3,
) -> list[tuple[str, str, PageExtraction]]:
    """Fetch public news/directory URLs (never linkedin.com) and extract verified contacts.

    Returns list of ``(source_kind, url, PageExtraction)``.
    """
    urls_to_check: list[tuple[str, str]] = []

    for item in (news_results or [])[:3]:
        link = (item.get("link") or "").strip()
        host = (urlparse(link).hostname or "").lower()
        if not link or "linkedin.com" in host:
            continue
        urls_to_check.append(("news", link))

    # Reuse any directory URLs saved during Day 1 for this company
    dir_rows = db.scalars(
        select(CompanySource).where(
            CompanySource.campaign_id == campaign_id,
            CompanySource.company_id == company_id,
            CompanySource.source == "directory_candidate",
        )
    ).all()
    for row in dir_rows[:2]:
        if row.url and "linkedin.com" not in row.url.lower():
            urls_to_check.append(("directory", row.url))

    results: list[tuple[str, str, PageExtraction]] = []
    seen: set[str] = set()
    for source_kind, url in urls_to_check:
        if url in seen or len(results) >= max_pages:
            continue
        seen.add(url)
        fetched = await fetch_url(url, db=db)
        if fetched.status != 200 or not fetched.text:
            continue
        extraction = await extract_contacts_from_page(
            company_name=company_name,
            url=url,
            page_text=fetched.text,
            campaign_id=campaign_id,
            db=db,
        )
        if extraction.people or extraction.company_emails or extraction.company_phones:
            results.append((source_kind, url, extraction))

    return results
