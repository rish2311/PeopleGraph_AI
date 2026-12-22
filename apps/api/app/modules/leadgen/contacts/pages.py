"""Candidate website page selection for contact discovery (Day 2 Task 2)."""

from __future__ import annotations

import logging
import re
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

from sqlalchemy.orm import Session

from app.modules.leadgen.fetcher import FetchResult, fetch_raw_html, fetch_url

logger = logging.getLogger(__name__)

PROBE_PATHS: tuple[str, ...] = (
    "/about",
    "/about-us",
    "/team",
    "/our-team",
    "/leadership",
    "/management",
    "/people",
    "/contact",
    "/contact-us",
    "/careers",
    "/board",
    "/directors",
    "/who-we-are",
    "/company",
)

_HIGH_VALUE_KEYWORDS: dict[str, int] = {
    "team": 10,
    "leadership": 10,
    "management": 9,
    "directors": 9,
    "board": 8,
    "people": 8,
    "founder": 8,
    "founders": 8,
    "executive": 8,
    "our-team": 10,
    "contact": 7,
    "contact-us": 7,
    "about": 6,
    "about-us": 6,
    "who-we-are": 6,
    "company": 5,
    "careers": 5,
    "jobs": 4,
    "press": 4,
    "news": 3,
}

_SKIP_EXTENSIONS = (
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".svg",
    ".webp",
    ".pdf",
    ".zip",
    ".css",
    ".js",
    ".ico",
    ".xml",
)


class _LinkExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._href: str | None = None
        self._text: list[str] = []
        self.links: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "a":
            href = dict(attrs).get("href")
            if href:
                self._href = href
                self._text = []

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._text.append(data.strip())

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._href is not None:
            self.links.append((self._href, " ".join(self._text).strip()))
            self._href = None
            self._text = []


def _same_host(url: str, host: str) -> bool:
    h = (urlparse(url).hostname or "").lower().removeprefix("www.")
    target = host.lower().removeprefix("www.")
    return bool(h) and h == target


def score_candidate_url(url: str, anchor_text: str = "") -> int:
    """Score a URL for likelihood of containing leadership/team/contact info."""
    parsed = urlparse(url)
    path = parsed.path.lower()
    if any(path.endswith(ext) for ext in _SKIP_EXTENSIONS):
        return -100
    haystack = f"{path} {anchor_text.lower()}"
    score = 0
    for kw, weight in _HIGH_VALUE_KEYWORDS.items():
        if kw in haystack:
            score += weight
    # Prefer shorter, cleaner top-level paths
    depth = len([seg for seg in path.split("/") if seg])
    score -= max(0, depth - 2) * 2
    return score


def extract_links_from_html(base_url: str, html: str) -> list[tuple[str, str]]:
    """Return deduplicated same-domain ``(url, anchor_text)`` pairs from HTML."""
    host = urlparse(base_url).hostname or ""
    parser = _LinkExtractor()
    try:
        parser.feed(html or "")
    except Exception:
        return []
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for href, text in parser.links:
        if href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        abs_url = urljoin(base_url, href).split("#", 1)[0].rstrip("/")
        if not abs_url.startswith(("http://", "https://")):
            continue
        if not _same_host(abs_url, host):
            continue
        if abs_url in seen:
            continue
        seen.add(abs_url)
        out.append((abs_url, text))
    return out


def extract_urls_from_sitemap(xml_text: str, host: str) -> list[str]:
    locs = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", xml_text or "", flags=re.IGNORECASE)
    return [u.rstrip("/") for u in locs if u.startswith(("http://", "https://")) and _same_host(u, host)]


def rank_candidate_urls(
    base_url: str,
    discovered_links: list[tuple[str, str]],
    *,
    limit: int = 6,
) -> list[str]:
    """Score discovered + probe URLs and return top ``limit`` unique URLs."""
    parsed = urlparse(base_url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    scored: dict[str, int] = {}

    for url, text in discovered_links:
        s = score_candidate_url(url, text)
        if s > 0:
            scored[url] = max(scored.get(url, -100), s)

    for path in PROBE_PATHS:
        url = f"{origin}{path}"
        s = score_candidate_url(url, path)
        if s > 0:
            scored[url] = max(scored.get(url, -100), s)

    ranked = sorted(scored.items(), key=lambda kv: (-kv[1], len(kv[0]), kv[0]))
    return [url for url, _score in ranked[:limit]]


async def select_and_fetch_pages(
    domain_or_url: str,
    *,
    db: Session | None = None,
    limit: int = 6,
    resolve_dns: bool = True,
) -> tuple[list[FetchResult], bool]:
    """Gather top candidate contact/team URLs for a domain and fetch them via cache.

    Returns ``(fetched_results, is_js_heavy)``.
    Never fetches ``linkedin.com``.
    """
    raw = (domain_or_url or "").strip()
    if not raw:
        return [], False
    base_url = raw if raw.startswith(("http://", "https://")) else f"https://{raw}"
    host = (urlparse(base_url).hostname or "").lower()
    if "linkedin.com" in host:
        logger.warning("Refusing to fetch linkedin.com domain: %s", host)
        return [], False

    # 1. Fetch homepage raw HTML to discover nav/footer links
    home_html, final_home, _err = await fetch_raw_html(base_url, db=db, resolve_dns=resolve_dns)
    effective_base = final_home or base_url
    links = extract_links_from_html(effective_base, home_html) if home_html else []

    # 2. Check sitemap.xml lightly for additional team/about/contact URLs
    origin = f"{urlparse(effective_base).scheme}://{urlparse(effective_base).netloc}"
    sitemap_html, _, _ = await fetch_raw_html(f"{origin}/sitemap.xml", db=db, resolve_dns=resolve_dns)
    if sitemap_html:
        for u in extract_urls_from_sitemap(sitemap_html, host):
            links.append((u, ""))

    candidates = rank_candidate_urls(effective_base, links, limit=limit)
    results: list[FetchResult] = []
    js_heavy = False

    # Include homepage itself if it yielded meaningful text
    home_res = await fetch_url(effective_base, db=db, resolve_dns=resolve_dns)
    if home_res.status == 200 and home_res.text:
        results.append(home_res)
    if home_res.status == 200 and len(home_res.text or "") < 300:
        js_heavy = True
        logger.info("js_heavy_domain detected: %s (%d chars)", host, len(home_res.text or ""))

    for url in candidates:
        if url.rstrip("/") == effective_base.rstrip("/"):
            continue
        res = await fetch_url(url, db=db, resolve_dns=resolve_dns)
        if res.status == 200 and res.text:
            results.append(res)
            if len(res.text) < 300:
                js_heavy = True
                logger.info("js_heavy_domain page: %s (%d chars)", url, len(res.text))

    return results, js_heavy
