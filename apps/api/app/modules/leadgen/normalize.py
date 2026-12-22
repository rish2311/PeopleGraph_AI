"""Company normalization, deduplication, and merging (Task 6)."""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Company, CompanySource, LeadgenCampaignCompany
from app.modules.leadgen.geo import haversine_meters
from app.modules.leadgen.sources.base import RawHit

_LEGAL_SUFFIX_RE = re.compile(
    r"\b(pvt\.?\s*ltd\.?|private\s+limited|limited|ltd\.?|llp|inc\.?|incorporated|"
    r"corp\.?|corporation|co\.?|company|industries|enterprises|group|india)\b",
    re.IGNORECASE,
)
_NON_ALNUM_RE = re.compile(r"[^a-z0-9\s]")
_MULTISPACE_RE = re.compile(r"\s+")
_PINCODE_RE = re.compile(r"\b(\d{6})\b")

# Common multi-part public suffixes for stdlib fallback when tldextract isn't installed.
_TWO_PART_TLDS = frozenset(
    {
        "co.in",
        "net.in",
        "org.in",
        "ac.in",
        "edu.in",
        "gov.in",
        "co.uk",
        "org.uk",
        "ac.uk",
        "com.au",
        "co.jp",
    }
)


def get_domain_blocklist() -> frozenset[str]:
    return frozenset(
        d.strip().lower().lstrip(".")
        for d in settings.leadgen_domain_blocklist.split(",")
        if d.strip()
    )


def extract_domain(url_or_host: str | None) -> str | None:
    """Extract lowercase registered domain (strip ``www.``). Returns None if invalid."""
    if not url_or_host or not isinstance(url_or_host, str):
        return None
    raw = url_or_host.strip()
    if not raw:
        return None
    if "://" not in raw:
        raw = "https://" + raw
    parsed = urlparse(raw)
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host or "." not in host:
        return None
    if host.startswith("www."):
        host = host[4:]

    try:
        import tldextract  # type: ignore

        ext = tldextract.extract(host)
        if ext.domain and ext.suffix:
            return f"{ext.domain}.{ext.suffix}".lower()
    except ImportError:
        pass

    parts = host.split(".")
    if len(parts) >= 3 and ".".join(parts[-2:]) in _TWO_PART_TLDS:
        return ".".join(parts[-3:])
    if len(parts) >= 2:
        return ".".join(parts[-2:])
    return host


def is_blocklisted_domain(domain: str | None) -> bool:
    if not domain:
        return False
    d = domain.lower().strip().lstrip(".")
    blocklist = get_domain_blocklist()
    return d in blocklist or any(d.endswith("." + blocked) for blocked in blocklist)


def normalize_phone(phone: str | None, *, default_region: str = "IN") -> str | None:
    """Normalize phone number to E.164 format (default region IN)."""
    if not phone or not isinstance(phone, str):
        return None
    raw = phone.strip()
    if not raw:
        return None
    try:
        import phonenumbers  # type: ignore

        parsed = phonenumbers.parse(raw, default_region)
        if phonenumbers.is_valid_number(parsed) or phonenumbers.is_possible_number(parsed):
            return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
    except ImportError:
        pass
    except Exception:
        return None

    digits = re.sub(r"\D", "", raw)
    if len(digits) == 10 and default_region == "IN":
        return f"+91{digits}"
    if len(digits) == 11 and digits.startswith("0") and default_region == "IN":
        return f"+91{digits[1:]}"
    if len(digits) == 12 and digits.startswith("91") and default_region == "IN":
        return f"+{digits}"
    if len(digits) >= 8 and raw.startswith("+"):
        return f"+{digits}"
    return None


def normalize_name(name: str | None) -> str:
    """Lowercase, strip legal suffixes/punctuation, collapse whitespace."""
    if not name:
        return ""
    s = name.lower()
    # Collapse dotted acronyms like "A.B.C." -> "abc"
    s = re.sub(r"\b(?:[a-z]\.){2,}[a-z]?\.?", lambda m: m.group(0).replace(".", ""), s)
    s = _NON_ALNUM_RE.sub(" ", s)
    s = _LEGAL_SUFFIX_RE.sub(" ", s)
    s = _MULTISPACE_RE.sub(" ", s).strip()
    return s


def extract_pincode(address: str | None) -> str | None:
    if not address:
        return None
    match = _PINCODE_RE.search(address)
    return match.group(1) if match else None


def token_set_ratio(a: str, b: str) -> float:
    """Return 0-100 token-set similarity (uses rapidfuzz when installed)."""
    if not a or not b:
        return 0.0
    try:
        from rapidfuzz import fuzz  # type: ignore

        return float(fuzz.token_set_ratio(a, b))
    except ImportError:
        pass

    ta = set(a.split())
    tb = set(b.split())
    inter = " ".join(sorted(ta & tb))
    diff_a = " ".join(sorted(ta - tb))
    diff_b = " ".join(sorted(tb - ta))
    combined_a = f"{inter} {diff_a}".strip()
    combined_b = f"{inter} {diff_b}".strip()
    s1 = SequenceMatcher(None, inter, combined_a).ratio() if inter else 0.0
    s2 = SequenceMatcher(None, inter, combined_b).ratio() if inter else 0.0
    s3 = SequenceMatcher(None, combined_a, combined_b).ratio()
    return max(s1, s2, s3) * 100.0


def _same_locality(
    pincode_a: str | None,
    lat_a: float | None,
    lng_a: float | None,
    pincode_b: str | None,
    lat_b: float | None,
    lng_b: float | None,
) -> bool:
    if pincode_a and pincode_b and pincode_a == pincode_b:
        return True
    if lat_a is not None and lng_a is not None and lat_b is not None and lng_b is not None:
        return haversine_meters(lat_a, lng_a, lat_b, lng_b) <= 500.0
    return False


def find_matching_company(
    db: Session,
    *,
    domain: str | None,
    phone: str | None,
    norm_name: str,
    pincode: str | None,
    lat: float | None,
    lng: float | None,
) -> Company | None:
    """Dedupe order: domain -> phone -> token_set_ratio >= 92 AND same pincode or <= 500 m."""
    if domain:
        match = db.scalar(select(Company).where(Company.domain == domain))
        if match is not None:
            return match

    if phone:
        match = db.scalar(select(Company).where(Company.phone == phone))
        if match is not None:
            return match

    if norm_name and (pincode or (lat is not None and lng is not None)):
        candidates = db.scalars(
            select(Company).where(
                (Company.pincode == pincode) if pincode else Company.lat.is_not(None)
            ).limit(200)
        ).all()
        for candidate in candidates:
            if not _same_locality(pincode, lat, lng, candidate.pincode, candidate.lat, candidate.lng):
                continue
            if token_set_ratio(norm_name, candidate.normalized_name) >= 92.0:
                return candidate

    return None


def upsert_hit(
    db: Session,
    *,
    campaign_id: int,
    seed_id: int | None,
    hit: RawHit,
) -> tuple[Company | None, bool, bool]:
    """Normalize, dedupe, and upsert a ``RawHit`` into global ``companies``.

    Returns ``(company, is_new_global_company, is_new_campaign_link)``.
    If the hit's website is a blocklisted aggregator/directory URL, it is saved as a
    ``company_sources`` row with ``source='directory_candidate'`` and never treated as
    the company's domain.
    """
    raw_domain = extract_domain(hit.website)
    if is_blocklisted_domain(raw_domain):
        db.add(
            CompanySource(
                company_id=None,
                campaign_id=campaign_id,
                source="directory_candidate",
                url=hit.website,
                seed_id=seed_id,
            )
        )
        return None, False, False

    name = (hit.name or "").strip()
    if not name and not raw_domain:
        return None, False, False

    norm_name = normalize_name(name or raw_domain)
    phone = normalize_phone(hit.phone)
    pincode = extract_pincode(hit.address)
    places_types = hit.payload.get("types") if isinstance(hit.payload, dict) else None
    places_id = hit.external_id if hit.source == "places" else None

    existing = find_matching_company(
        db,
        domain=raw_domain,
        phone=phone,
        norm_name=norm_name,
        pincode=pincode,
        lat=hit.lat,
        lng=hit.lng,
    )

    is_new_company = existing is None
    if existing is None:
        company = Company(
            name=(name or raw_domain or "Unknown")[:255],
            normalized_name=(norm_name or (raw_domain or "unknown"))[:255],
            domain=raw_domain,
            phone=phone,
            address=hit.address,
            pincode=pincode,
            lat=hit.lat,
            lng=hit.lng,
            website=hit.website,
            places_id=places_id,
            places_types=places_types or None,
        )
        db.add(company)
        db.flush()
    else:
        company = existing
        # Merge richest non-empty fields
        if name and len(name) > len(company.name or ""):
            company.name = name[:255]
            company.normalized_name = (norm_name or company.normalized_name)[:255]
        if raw_domain and not company.domain:
            company.domain = raw_domain
        if phone and not company.phone:
            company.phone = phone
        if hit.address and (not company.address or len(hit.address) > len(company.address)):
            company.address = hit.address
        if pincode and not company.pincode:
            company.pincode = pincode
        if hit.lat is not None and company.lat is None:
            company.lat = hit.lat
        if hit.lng is not None and company.lng is None:
            company.lng = hit.lng
        if hit.website and not company.website:
            company.website = hit.website
        if places_id and not company.places_id:
            company.places_id = places_id
        if places_types and not company.places_types:
            company.places_types = places_types

    # Always append provenance
    db.add(
        CompanySource(
            company_id=company.id,
            campaign_id=campaign_id,
            source=hit.source,
            url=hit.website or (f"places:{places_id}" if places_id else None),
            seed_id=seed_id,
        )
    )

    link = db.get(LeadgenCampaignCompany, (campaign_id, company.id))
    is_new_link = link is None
    if link is None:
        db.add(
            LeadgenCampaignCompany(
                campaign_id=campaign_id,
                company_id=company.id,
                status="pending",
            )
        )
    db.flush()
    return company, is_new_company, is_new_link
