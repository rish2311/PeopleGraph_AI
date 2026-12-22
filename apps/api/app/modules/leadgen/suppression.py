"""Governance suppression list helpers."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Company, SuppressionEntry
from app.modules.leadgen.normalize import extract_domain, normalize_name, normalize_phone


def is_suppressed(db: Session, company: Company) -> bool:
    """Return True if the company matches any governance suppression entry."""
    rows = db.scalars(select(SuppressionEntry)).all()
    if not rows:
        return False

    domain = (company.domain or extract_domain(company.website) or "").lower()
    phone = company.phone or normalize_phone(company.phone) or ""
    norm_name = company.normalized_name or normalize_name(company.name)

    for entry in rows:
        val = (entry.value or "").strip().lower()
        if not val:
            continue
        if entry.kind == "domain" and domain and (domain == val or domain.endswith("." + val)):
            return True
        if entry.kind == "phone" and phone and phone == val:
            return True
        if entry.kind == "company_name" and norm_name and norm_name == normalize_name(val):
            return True
    return False


def load_suppression_entries(db: Session) -> list[SuppressionEntry]:
    """Load all suppression entries once for batch filtering (avoids N+1 queries)."""
    return list(db.scalars(select(SuppressionEntry)).all())


def is_contact_suppressed(
    db: Session,
    *,
    company: Company | None = None,
    email: str | None = None,
    phone: str | None = None,
    name: str | None = None,
    entries: list[SuppressionEntry] | None = None,
) -> bool:
    """Return True if a contact or its company matches any suppression entry."""
    rows = entries if entries is not None else db.scalars(select(SuppressionEntry)).all()
    if not rows:
        return False

    domain = ""
    comp_phone = ""
    comp_norm = ""
    if company is not None:
        domain = (company.domain or extract_domain(company.website) or "").lower()
        comp_phone = company.phone or normalize_phone(company.phone) or ""
        comp_norm = company.normalized_name or normalize_name(company.name)

    email_l = (email or "").strip().lower()
    email_domain = email_l.split("@", 1)[1] if "@" in email_l else ""
    phone_n = normalize_phone(phone) or (phone or "").strip()
    person_norm = normalize_name(name) if name else ""

    for entry in rows:
        val = (entry.value or "").strip().lower()
        if not val:
            continue
        if entry.kind == "domain":
            if domain and (domain == val or domain.endswith("." + val)):
                return True
            if email_domain and (email_domain == val or email_domain.endswith("." + val)):
                return True
        elif entry.kind == "email" and email_l and email_l == val:
            return True
        elif entry.kind == "phone":
            if comp_phone and comp_phone == val:
                return True
            if phone_n and phone_n == val:
                return True
        elif entry.kind == "company_name" and comp_norm and comp_norm == normalize_name(val):
            return True
        elif entry.kind == "person_name" and person_norm and person_norm == normalize_name(val):
            return True
    return False
