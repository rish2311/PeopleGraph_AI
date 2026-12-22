"""Company-level fallback contact when no named person passes threshold (Day 2 Task 8)."""

from __future__ import annotations

from dataclasses import dataclass

from app.db.models import Company
from app.modules.leadgen.contacts.emails import check_mx
from app.modules.leadgen.normalize import normalize_phone


@dataclass(frozen=True)
class FallbackContact:
    contact_type: str  # "company"
    name: None
    title: str
    email: str | None
    email_type: str | None
    email_mx_ok: bool | None
    phone: str | None
    phone_type: str | None
    source_kind: str
    source_url: str
    evidence_snippet: str
    confidence: float


def build_company_fallback(
    company: Company,
    *,
    company_emails: list[str] | None = None,
    company_phones: list[str] | None = None,
    source_url: str | None = None,
) -> FallbackContact | None:
    """Create a clearly labelled company-level contact from best known phone/generic email."""
    best_email = next((e.strip().lower() for e in (company_emails or []) if e and "@" in e), None)
    raw_phone = company.phone or next((p for p in (company_phones or []) if p), None)
    best_phone = normalize_phone(raw_phone) or (raw_phone.strip() if raw_phone else None)

    if not best_email and not best_phone:
        return None

    url = source_url or company.website or (f"https://{company.domain}" if company.domain else "places:fallback")
    email_domain = best_email.split("@", 1)[1] if best_email and "@" in best_email else company.domain
    mx_ok = check_mx(email_domain) if best_email else None

    parts = []
    if best_phone:
        parts.append(f"phone={best_phone}")
    if best_email:
        parts.append(f"email={best_email}")

    return FallbackContact(
        contact_type="company",
        name=None,
        title="company contact only",
        email=best_email,
        email_type="generic" if best_email else None,
        email_mx_ok=mx_ok,
        phone=best_phone,
        phone_type="company" if best_phone else None,
        source_kind="website" if (company_emails or company_phones) else "directory",
        source_url=url,
        evidence_snippet=f"Company contact fallback ({', '.join(parts)})",
        confidence=0.45,
    )
