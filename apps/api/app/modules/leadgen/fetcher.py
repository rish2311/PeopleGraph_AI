"""Safe HTTP fetcher with DB cache, SSRF guard, robots.txt, and rate limiting (Task 7)."""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.ssrf import UnsafeURLError, validate_url
from app.db.models import FetchCache
from app.modules.leadgen.queue import acquire_rate_limit

logger = logging.getLogger(__name__)

MAX_TEXT_CHARS = 24_000
MAX_REDIRECTS = 5
_FETCH_SEMAPHORE: asyncio.Semaphore | None = None
_FETCH_SEMAPHORE_LIMIT: int | None = None
_ROBOTS_CACHE: dict[str, RobotFileParser | None] = {}


@dataclass(frozen=True)
class FetchResult:
    url: str
    final_url: str | None
    status: int | None
    content_type: str | None
    text: str
    error: str | None = None
    from_cache: bool = False


class _TextExtractor(HTMLParser):
    _SKIP = frozenset({"script", "style", "noscript", "svg"})

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in self._SKIP:
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in self._SKIP and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            text = data.strip()
            if text:
                self.parts.append(text)


def extract_text_from_html(html: str, *, max_chars: int = MAX_TEXT_CHARS) -> str:
    """Extract readable text using trafilatura -> selectolax -> stdlib HTMLParser."""
    if not html:
        return ""
    text = ""
    try:
        import trafilatura  # type: ignore

        extracted = trafilatura.extract(html, include_comments=False, include_tables=True)
        if extracted:
            text = extracted
    except ImportError:
        pass
    except Exception:
        pass

    if not text:
        try:
            from selectolax.parser import HTMLParser as SelectolaxParser  # type: ignore

            tree = SelectolaxParser(html)
            for tag in tree.css("script,style,noscript,svg"):
                tag.decompose()
            if tree.body:
                text = tree.body.text(separator=" ", strip=True)
        except ImportError:
            pass
        except Exception:
            pass

    if not text:
        parser = _TextExtractor()
        try:
            parser.feed(html)
            text = " ".join(parser.parts)
        except Exception:
            text = re.sub(r"<[^>]+>", " ", html)

    text = re.sub(r"\s+", " ", text).strip()
    return text[:max_chars]


def _get_semaphore() -> asyncio.Semaphore:
    global _FETCH_SEMAPHORE, _FETCH_SEMAPHORE_LIMIT
    limit = max(1, int(settings.leadgen_fetch_concurrency))
    if _FETCH_SEMAPHORE is None or _FETCH_SEMAPHORE_LIMIT != limit:
        _FETCH_SEMAPHORE = asyncio.Semaphore(limit)
        _FETCH_SEMAPHORE_LIMIT = limit
    return _FETCH_SEMAPHORE


def _is_fresh(fetched_at: datetime | None, ttl_days: int) -> bool:
    if fetched_at is None:
        return False
    now = datetime.now(timezone.utc)
    ts = fetched_at if fetched_at.tzinfo else fetched_at.replace(tzinfo=timezone.utc)
    return (now - ts) < timedelta(days=ttl_days)


def _save_cache(db: Session | None, result: FetchResult) -> None:
    if db is None:
        return
    try:
        existing = db.get(FetchCache, result.url)
        now = datetime.now(timezone.utc)
        if existing is None:
            db.add(
                FetchCache(
                    url=result.url,
                    final_url=result.final_url,
                    status=result.status,
                    content_type=result.content_type,
                    text_content=result.text[:MAX_TEXT_CHARS] if result.text else "",
                    fetched_at=now,
                    error=result.error,
                )
            )
        else:
            existing.final_url = result.final_url
            existing.status = result.status
            existing.content_type = result.content_type
            existing.text_content = result.text[:MAX_TEXT_CHARS] if result.text else ""
            existing.fetched_at = now
            existing.error = result.error
        db.commit()
    except Exception as exc:  # pragma: no cover
        db.rollback()
        logger.warning("Failed to save fetch_cache for %s: %s", result.url, exc)


async def _is_allowed_by_robots(url: str, client: httpx.AsyncClient, *, resolve_dns: bool) -> bool:
    parsed = urlparse(url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    if origin in _ROBOTS_CACHE:
        rp = _ROBOTS_CACHE[origin]
        return True if rp is None else rp.can_fetch(settings.leadgen_fetch_user_agent, url)

    robots_url = f"{origin}/robots.txt"
    rp: RobotFileParser | None = None
    try:
        validate_url(robots_url, resolve_dns=resolve_dns)
        resp = await client.get(robots_url, timeout=5.0)
        if resp.status_code == 200 and resp.text:
            rp = RobotFileParser()
            rp.parse(resp.text.splitlines())
    except Exception:
        rp = None

    _ROBOTS_CACHE[origin] = rp
    return True if rp is None else rp.can_fetch(settings.leadgen_fetch_user_agent, url)


async def fetch_url(
    url: str,
    *,
    db: Session | None = None,
    resolve_dns: bool = True,
    bypass_cache: bool = False,
) -> FetchResult:
    """Fetch a company homepage safely with caching, robots.txt, and SSRF checks."""
    url = (url or "").strip()
    if not url:
        return FetchResult(url=url, final_url=None, status=None, content_type=None, text="", error="empty_url")

    if db is not None and not bypass_cache:
        cached = db.get(FetchCache, url)
        if cached is not None and _is_fresh(cached.fetched_at, settings.leadgen_fetch_cache_ttl_days):
            return FetchResult(
                url=cached.url,
                final_url=cached.final_url,
                status=cached.status,
                content_type=cached.content_type,
                text=cached.text_content or "",
                error=cached.error,
                from_cache=True,
            )

    try:
        current_url = validate_url(url, resolve_dns=resolve_dns)
    except UnsafeURLError as exc:
        res = FetchResult(url=url, final_url=None, status=None, content_type=None, text="", error=f"ssrf_blocked: {exc}"[:255])
        _save_cache(db, res)
        return res

    domain = (urlparse(current_url).hostname or "").lower()
    if db is not None and domain:
        wait_s = acquire_rate_limit(db, f"domain:{domain}", min_interval_seconds=1.0)
        if wait_s > 0:
            await asyncio.sleep(min(wait_s, 5.0))

    headers = {"User-Agent": settings.leadgen_fetch_user_agent, "Accept": "text/html,application/xhtml+xml"}
    sem = _get_semaphore()

    async with sem:
        async with httpx.AsyncClient(
            timeout=settings.leadgen_fetch_timeout_seconds,
            follow_redirects=False,
            headers=headers,
        ) as client:
            allowed = await _is_allowed_by_robots(current_url, client, resolve_dns=resolve_dns)
            if not allowed:
                res = FetchResult(
                    url=url,
                    final_url=current_url,
                    status=None,
                    content_type=None,
                    text="",
                    error="robots_blocked",
                )
                _save_cache(db, res)
                return res

            try:
                for _ in range(MAX_REDIRECTS + 1):
                    validate_url(current_url, resolve_dns=resolve_dns)
                    async with client.stream("GET", current_url) as resp:
                        if resp.status_code in {301, 302, 303, 307, 308}:
                            location = resp.headers.get("location")
                            if not location:
                                res = FetchResult(url=url, final_url=current_url, status=resp.status_code, content_type=None, text="", error="redirect_missing_location")
                                _save_cache(db, res)
                                return res
                            current_url = urljoin(current_url, location)
                            continue

                        content_type = (resp.headers.get("content-type") or "").split(";")[0].strip().lower()
                        if content_type and content_type not in {"text/html", "application/xhtml+xml"}:
                            res = FetchResult(
                                url=url,
                                final_url=str(resp.url),
                                status=resp.status_code,
                                content_type=content_type,
                                text="",
                                error="unsupported_content_type",
                            )
                            _save_cache(db, res)
                            return res

                        chunks: list[bytes] = []
                        total = 0
                        async for chunk in resp.aiter_bytes():
                            total += len(chunk)
                            if total > settings.leadgen_fetch_max_bytes:
                                chunks.append(chunk[: settings.leadgen_fetch_max_bytes - (total - len(chunk))])
                                break
                            chunks.append(chunk)

                        html = b"".join(chunks).decode(resp.encoding or "utf-8", errors="replace")
                        text = extract_text_from_html(html, max_chars=MAX_TEXT_CHARS)
                        if resp.status_code == 200 and len(text) < 300:
                            logger.info("Low text yield (%d chars, likely JS-rendered): %s", len(text), current_url)

                        res = FetchResult(
                            url=url,
                            final_url=str(resp.url),
                            status=resp.status_code,
                            content_type=content_type or "text/html",
                            text=text,
                            error=None if resp.status_code < 400 else f"http_{resp.status_code}",
                        )
                        _save_cache(db, res)
                        return res

                res = FetchResult(url=url, final_url=current_url, status=None, content_type=None, text="", error="too_many_redirects")
            except UnsafeURLError as exc:
                res = FetchResult(url=url, final_url=current_url, status=None, content_type=None, text="", error=f"ssrf_blocked: {exc}"[:255])
            except Exception as exc:
                res = FetchResult(url=url, final_url=current_url, status=None, content_type=None, text="", error=f"fetch_error: {type(exc).__name__}"[:255])

    _save_cache(db, res)
    return res


async def fetch_raw_html(
    url: str,
    *,
    db: Session | None = None,
    resolve_dns: bool = True,
) -> tuple[str, str | None, str | None]:
    """Fetch raw HTML (no extraction) with SSRF, robots.txt, and rate-limit checks.

    Returns ``(html, final_url, error)``.
    """
    url = (url or "").strip()
    if not url:
        return "", None, "empty_url"
    try:
        current_url = validate_url(url, resolve_dns=resolve_dns)
    except UnsafeURLError as exc:
        return "", None, f"ssrf_blocked: {exc}"[:255]

    domain = (urlparse(current_url).hostname or "").lower()
    if db is not None and domain:
        wait_s = acquire_rate_limit(db, f"domain:{domain}", min_interval_seconds=1.0)
        if wait_s > 0:
            await asyncio.sleep(min(wait_s, 5.0))

    headers = {"User-Agent": settings.leadgen_fetch_user_agent, "Accept": "text/html,application/xhtml+xml"}
    sem = _get_semaphore()
    async with sem:
        async with httpx.AsyncClient(
            timeout=settings.leadgen_fetch_timeout_seconds,
            follow_redirects=False,
            headers=headers,
        ) as client:
            if not await _is_allowed_by_robots(current_url, client, resolve_dns=resolve_dns):
                return "", current_url, "robots_blocked"
            try:
                for _ in range(MAX_REDIRECTS + 1):
                    validate_url(current_url, resolve_dns=resolve_dns)
                    async with client.stream("GET", current_url) as resp:
                        if resp.status_code in {301, 302, 303, 307, 308}:
                            location = resp.headers.get("location")
                            if not location:
                                return "", current_url, "redirect_missing_location"
                            current_url = urljoin(current_url, location)
                            continue
                        content_type = (resp.headers.get("content-type") or "").split(";")[0].strip().lower()
                        if content_type and content_type not in {"text/html", "application/xhtml+xml", "application/xml", "text/xml", "text/plain"}:
                            return "", str(resp.url), "unsupported_content_type"
                        chunks: list[bytes] = []
                        total = 0
                        async for chunk in resp.aiter_bytes():
                            total += len(chunk)
                            if total > settings.leadgen_fetch_max_bytes:
                                chunks.append(chunk[: settings.leadgen_fetch_max_bytes - (total - len(chunk))])
                                break
                            chunks.append(chunk)
                        html = b"".join(chunks).decode(resp.encoding or "utf-8", errors="replace")
                        return html, str(resp.url), None if resp.status_code < 400 else f"http_{resp.status_code}"
                return "", current_url, "too_many_redirects"
            except UnsafeURLError as exc:
                return "", current_url, f"ssrf_blocked: {exc}"[:255]
            except Exception as exc:
                return "", current_url, f"fetch_error: {type(exc).__name__}"[:255]
