"""Idempotent bulk import of discovered leadgen contacts into an outreach campaign."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    Campaign,
    CampaignContact,
    CampaignMember,
    Company,
    Employment,
    Lead,
    LeadgenCampaign,
    Person,
    SourceObservation,
    User,
)
from app.modules.leadgen.normalize import normalize_name
from app.modules.leadgen.suppression import is_contact_suppressed, load_suppression_entries


class ImportDiscoveredError(RuntimeError):
    def __init__(self, message: str, *, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def import_discovered_into_campaign(
    db: Session,
    user: User,
    *,
    outreach_campaign_id: int,
    discovery_campaign_id: int,
    lead_ids: list[int] | None = None,
    only_approved: bool = False,
    require_email: bool = True,
) -> dict[str, int]:
    """Import selected discovery leads into ``Person`` -> ``Lead`` -> ``CampaignMember``."""
    outreach = db.get(Campaign, outreach_campaign_id)
    if outreach is None or outreach.user_id != user.id:
        raise ImportDiscoveredError("Outreach campaign not found.", status_code=404)

    discovery = db.get(LeadgenCampaign, discovery_campaign_id)
    if discovery is None:
        raise ImportDiscoveredError("Discovery campaign not found.", status_code=404)
    if discovery.created_by is not None and discovery.created_by != user.id:
        raise ImportDiscoveredError("You do not have access to this discovery campaign.", status_code=403)

    stmt = (
        select(CampaignContact, Company)
        .join(Company, Company.id == CampaignContact.company_id)
        .where(
            CampaignContact.campaign_id == discovery_campaign_id,
            CampaignContact.status == "selected",
            CampaignContact.review_status != "rejected",
        )
    )
    if lead_ids:
        stmt = stmt.where(CampaignContact.id.in_(lead_ids))
    elif only_approved:
        stmt = stmt.where(CampaignContact.review_status == "approved")

    rows = db.execute(stmt).all()
    suppressions = load_suppression_entries(db)

    imported = 0
    skipped_no_email = 0
    skipped_duplicate = 0
    skipped_suppressed = 0

    for contact, company in rows:
        email = (contact.email or "").strip().lower() or None
        if suppressions and is_contact_suppressed(
            db,
            company=company,
            email=email,
            phone=contact.phone,
            name=contact.name,
            entries=suppressions,
        ):
            skipped_suppressed += 1
            continue

        if require_email and not email:
            skipped_no_email += 1
            continue

        person: Person | None = None
        if contact.person_id is not None:
            person = db.get(Person, contact.person_id)

        if person is None and email:
            person = db.scalar(select(Person).where(Person.email == email))

        display_name = (contact.name or f"{company.name} Contact").strip()
        norm_name = normalize_name(display_name) or display_name.lower()

        if person is None:
            person = db.scalar(
                select(Person)
                .join(Employment, Employment.person_id == Person.id)
                .where(
                    Employment.company_id == company.id,
                    Person.normalized_name == norm_name,
                )
            )

        if person is None:
            person = Person(
                full_name=display_name[:255],
                normalized_name=norm_name[:255],
                headline=(contact.title or ("Company contact" if contact.contact_type == "company" else None)),
                location=company.city or discovery.location,
                email=email,
                phone=contact.phone,
                summary=contact.evidence_snippet[:500] if contact.evidence_snippet else None,
            )
            db.add(person)
            db.flush()
        else:
            if email and not person.email:
                person.email = email
            if contact.phone and not person.phone:
                person.phone = contact.phone
            if contact.title and not person.headline:
                person.headline = contact.title[:255]

        # Link discovery contact back to global Person
        if contact.person_id != person.id:
            contact.person_id = person.id

        # Upsert Employment link to global Company
        existing_emp = db.scalar(
            select(Employment).where(
                Employment.person_id == person.id,
                Employment.company_id == company.id,
            )
        )
        if existing_emp is None:
            db.add(
                Employment(
                    person_id=person.id,
                    company_id=company.id,
                    title=(contact.title or "Contact")[:255],
                    status="current",
                )
            )

        # Preserve source provenance
        if contact.source_url:
            existing_src = db.scalar(
                select(SourceObservation).where(
                    SourceObservation.person_id == person.id,
                    SourceObservation.source_reference == contact.source_url[:1024],
                )
            )
            if existing_src is None:
                db.add(
                    SourceObservation(
                        person_id=person.id,
                        source_type=(contact.source_kind or "website")[:50],
                        source_reference=contact.source_url[:1024],
                    )
                )

        # Upsert user Lead
        existing_lead = db.scalar(
            select(Lead).where(Lead.user_id == user.id, Lead.person_id == person.id)
        )
        if existing_lead is None:
            db.add(Lead(user_id=user.id, person_id=person.id))

        # Upsert CampaignMember
        existing_member = db.scalar(
            select(CampaignMember).where(
                CampaignMember.campaign_id == outreach.id,
                CampaignMember.person_id == person.id,
            )
        )
        if existing_member is not None:
            skipped_duplicate += 1
            continue

        db.add(CampaignMember(campaign_id=outreach.id, person_id=person.id))
        db.flush()
        imported += 1

    db.commit()
    return {
        "imported": imported,
        "skipped_no_email": skipped_no_email,
        "skipped_duplicate": skipped_duplicate,
        "skipped_suppressed": skipped_suppressed,
    }
