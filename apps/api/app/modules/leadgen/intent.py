"""Free-text campaign prompt parser using Gemini (Day 3 Task 1)."""

from __future__ import annotations

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.modules.leadgen.llm import structured

MAX_PROMPT_CHARS = 500
DEFAULT_ROLE = "decision maker"

INTENT_PROMPT_TEMPLATE = """Parse the user's lead generation request into structured fields.

User request:
\"\"\"
{prompt}
\"\"\"

Rules:
- Extract ``industry`` (e.g. "Engineering colleges", "Manufacturing"), ``location`` (e.g. "Karnataka", "Bangalore"), ``role`` (e.g. "Admission department head", "Plant Head"), and optional ``target_count`` if the user mentions a number (e.g. "50 leads").
- If ``industry`` or ``location`` is missing or too vague to search, set ``clarification_needed`` to ONE short, friendly question asking for what's missing.
- If only ``role`` is missing, leave ``role`` as null and do NOT set ``clarification_needed``.
- Do not invent a location or industry that isn't implied by the prompt.
"""


class CampaignIntent(BaseModel):
    industry: str | None = None
    location: str | None = None
    role: str | None = None
    target_count: int | None = None
    clarification_needed: str | None = None


def normalize_and_validate_intent(intent: CampaignIntent, *, max_companies: int | None = None) -> tuple[CampaignIntent, str | None]:
    """Apply guardrails: require industry + location, default missing role, clamp target_count.

    Returns ``(normalized_intent, assumed_role_note)``.
    """
    cap = max_companies or settings.leadgen_max_companies
    industry = (intent.industry or "").strip() or None
    location = (intent.location or "").strip() or None
    role = (intent.role or "").strip() or None
    clarification = (intent.clarification_needed or "").strip() or None
    assumed_note: str | None = None

    if not industry and not location:
        clarification = clarification or "Which industry and location should I search for?"
    elif not industry:
        clarification = clarification or f"Which type of companies or industry should I search for in {location}?"
    elif not location:
        clarification = clarification or f"Which city, state, or region should I search for {industry}?"

    if not clarification and not role:
        role = DEFAULT_ROLE
        assumed_note = f'No target role specified — defaulted to "{DEFAULT_ROLE}".'

    target_count = intent.target_count
    if target_count is not None:
        target_count = max(1, min(int(target_count), cap))

    return (
        CampaignIntent(
            industry=industry,
            location=location,
            role=role,
            target_count=target_count,
            clarification_needed=clarification,
        ),
        assumed_note,
    )


async def parse_campaign_prompt(
    prompt: str,
    *,
    db: Session | None = None,
) -> tuple[CampaignIntent, str | None]:
    """Parse a free-text prompt (capped to 500 chars) into a validated ``CampaignIntent``."""
    trimmed = " ".join((prompt or "").split()).strip()
    if not trimmed:
        return (
            CampaignIntent(
                clarification_needed="Tell me what kind of companies and location you want to find (e.g. 'Engineering colleges in Karnataka')."
            ),
            None,
        )
    if len(trimmed) > MAX_PROMPT_CHARS:
        trimmed = trimmed[:MAX_PROMPT_CHARS]

    llm_prompt = INTENT_PROMPT_TEMPLATE.format(prompt=trimmed)
    raw = await structured(
        llm_prompt,
        CampaignIntent,
        tier="cheap",
        campaign_id=None,
        step="intent_parse",
        db=db,
    )
    return normalize_and_validate_intent(raw)
