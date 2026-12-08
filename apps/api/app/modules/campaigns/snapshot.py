"""Campaign configuration snapshots for immutable execution context."""

from __future__ import annotations

from typing import Any

from app.core.config import Settings, settings
from app.db.models import Campaign, Company, Person, User


OBJECTIVE_LABELS = {
    "book_demo": "Book a demo",
    "generate_leads": "Generate leads",
    "reengage_prospects": "Re-engage prospects",
    "partnership": "Partnership",
    "other": "Other",
}


def campaign_config_snapshot(campaign: Campaign) -> dict[str, Any]:
    """Freeze campaign generation settings for an execution.

    Only campaign-owned configuration is included. Lead/research content must
    never be mixed into this snapshot.
    """
    return {
        "config_version": campaign.config_version,
        "name": campaign.name,
        "description": campaign.description,
        "objective": campaign.objective,
        "objective_label": OBJECTIVE_LABELS.get(campaign.objective or "", campaign.objective),
        "target_audience": campaign.target_audience,
        "product_service_context": campaign.product_service_context,
        "value_proposition": campaign.value_proposition,
        "system_prompt": campaign.system_prompt,
        "tone_style": campaign.tone_style,
        "personalization_instructions": campaign.personalization_instructions,
        "research_instructions": campaign.research_instructions,
        "restrictions": campaign.restrictions,
        "research_config": dict(campaign.research_config or {}),
        "email_length": campaign.email_length,
        "call_to_action": campaign.call_to_action,
        "email_sending_mode": campaign.email_sending_mode or "require_approval",
        "status": campaign.status,
    }


def effective_system_prompt(
    snapshot: dict[str, Any],
    *,
    cfg: Settings | None = None,
) -> str:
    """Resolve the system prompt from an execution snapshot with platform fallback."""
    custom = snapshot.get("system_prompt")
    if isinstance(custom, str) and custom.strip():
        return custom.strip()
    active = cfg or settings
    return (active.n8n_default_system_prompt or "").strip()


def campaign_config_for_n8n(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Structured campaign configuration object for the n8n webhook payload."""
    return {
        "config_version": snapshot.get("config_version"),
        "name": snapshot.get("name"),
        "description": snapshot.get("description"),
        "objective": snapshot.get("objective"),
        "objective_label": snapshot.get("objective_label"),
        "target_audience": snapshot.get("target_audience"),
        "product_service_context": snapshot.get("product_service_context"),
        "value_proposition": snapshot.get("value_proposition"),
        "system_prompt": snapshot.get("system_prompt"),
        "tone_style": snapshot.get("tone_style"),
        "tone": snapshot.get("tone_style"),
        "personalization_instructions": snapshot.get("personalization_instructions"),
        "research_instructions": snapshot.get("research_instructions"),
        "restrictions": snapshot.get("restrictions"),
        "research_config": snapshot.get("research_config") or {},
        "email_length": snapshot.get("email_length"),
        "call_to_action": snapshot.get("call_to_action"),
        "email_sending_mode": snapshot.get("email_sending_mode") or "require_approval",
        "status": snapshot.get("status"),
    }


def lead_payload(person: Person) -> dict[str, Any]:
    current_job = next((job for job in person.jobs if job.status == "current"), None)
    company: Company | None = current_job.company if current_job else None
    return {
        "lead_id": person.id,
        "person_id": person.id,
        "full_name": person.full_name,
        "email": person.email,
        "phone": person.phone,
        "job_title": (current_job.title if current_job else None) or person.headline,
        "headline": person.headline,
        "company": company.name if company else None,
        "company_domain": company.domain if company else None,
        "industry": company.industry if company else None,
        "website": f"https://{company.domain}" if company and company.domain else None,
        "location": person.location,
        "summary": person.summary,
        "source_count": len(person.sources),
    }


def sender_payload(user: User) -> dict[str, Any]:
    return {
        "user_id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "phone": user.phone,
        "role": user.role,
    }
