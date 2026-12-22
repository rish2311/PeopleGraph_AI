"""Email classification, pattern inference, MX lookup, and phone typing (Day 2 Task 7)."""

from __future__ import annotations

import logging
import re

logger = logging.getLogger(__name__)

GENERIC_PREFIXES = frozenset(
    {
        "info",
        "sales",
        "contact",
        "hr",
        "admin",
        "support",
        "hello",
        "enquiries",
        "enquiry",
        "inquiry",
        "careers",
        "jobs",
        "office",
        "marketing",
        "help",
        "team",
        "press",
        "media",
        "billing",
        "accounts",
        "mail",
        "care",
    }
)

FREEMAIL_DOMAINS = frozenset(
    {
        "gmail.com",
        "yahoo.com",
        "yahoo.in",
        "yahoo.co.in",
        "outlook.com",
        "hotmail.com",
        "live.com",
        "rediffmail.com",
        "icloud.com",
        "protonmail.com",
    }
)

_MX_CACHE: dict[str, bool] = {}


def is_generic_email(email: str) -> bool:
    if not email or "@" not in email:
        return False
    local = email.split("@", 1)[0].strip().lower()
    base = re.split(r"[._\-+]", local)[0]
    return local in GENERIC_PREFIXES or base in GENERIC_PREFIXES


def is_freemail_domain(email: str) -> bool:
    if not email or "@" not in email:
        return False
    domain = email.split("@", 1)[1].strip().lower()
    return domain in FREEMAIL_DOMAINS


def classify_found_email(email: str) -> tuple[str, bool]:
    """Return ``(email_type, is_personal_domain)`` for a verbatim extracted email."""
    em = email.strip().lower()
    if is_generic_email(em):
        return "generic", is_freemail_domain(em)
    return "found", is_freemail_domain(em)


def _split_name_parts(full_name: str) -> tuple[str, str]:
    cleaned = re.sub(r"[^a-z\s]", "", (full_name or "").lower()).strip()
    parts = [p for p in cleaned.split() if p]
    if not parts:
        return "", ""
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], parts[-1]


def detect_email_pattern(samples: list[tuple[str, str]], company_domain: str) -> str | None:
    """Detect corporate email pattern from ``(person_name, personal_email)`` samples.

    Returns one of: ``"first.last"``, ``"firstlast"``, ``"flast"``, ``"firstl"``, ``"first"``.
    Returns ``None`` if no valid personal sample exists on ``company_domain``.
    """
    dom = (company_domain or "").lower().strip()
    if not dom:
        return None
    for name, email in samples:
        em = (email or "").strip().lower()
        if "@" not in em or is_generic_email(em) or is_freemail_domain(em):
            continue
        local, em_dom = em.split("@", 1)
        if em_dom != dom:
            continue
        first, last = _split_name_parts(name)
        if not first:
            continue
        if last and local == f"{first}.{last}":
            return "first.last"
        if last and local == f"{first}{last}":
            return "firstlast"
        if last and local == f"{first[0]}{last}":
            return "flast"
        if last and local == f"{first}{last[0]}":
            return "firstl"
        if local == first:
            return "first"
    return None


def infer_email(name: str, company_domain: str, pattern: str | None) -> str | None:
    """Generate ONE candidate email from a detected pattern. Never call without a sample."""
    if not pattern or not company_domain:
        return None
    first, last = _split_name_parts(name)
    if not first:
        return None
    dom = company_domain.lower().strip()
    if pattern == "first.last" and last:
        return f"{first}.{last}@{dom}"
    if pattern == "firstlast" and last:
        return f"{first}{last}@{dom}"
    if pattern == "flast" and last:
        return f"{first[0]}{last}@{dom}"
    if pattern == "firstl" and last:
        return f"{first}{last[0]}@{dom}"
    if pattern == "first":
        return f"{first}@{dom}"
    return None


def check_mx(domain: str | None, *, timeout: float = 3.0) -> bool | None:
    """Cached DNS MX lookup only (no SMTP probing)."""
    if not domain:
        return None
    d = domain.strip().lower().removeprefix("www.")
    if d in _MX_CACHE:
        return _MX_CACHE[d]
    try:
        import dns.resolver  # type: ignore

        resolver = dns.resolver.Resolver()
        resolver.lifetime = timeout
        answers = resolver.resolve(d, "MX")
        ok = len(answers) > 0
    except ImportError:
        return None
    except Exception:
        ok = False
    _MX_CACHE[d] = ok
    return ok
