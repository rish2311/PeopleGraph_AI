"""Industry-agnostic query expansion and seed generation (Task 3)."""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.sanitize import sanitize_untrusted_text
from app.modules.leadgen.llm import structured

EXPANSION_PROMPT_TEMPLATE = """You are planning a B2B company discovery search.
Given:
- Industry: {industry}
- Location: {location}
- Target decision-maker role (for future outreach): {role}

Generate realistic, high-recall discovery terms with NO fluff:
1. sub_segments: 15 to 40 distinct types of companies/organizations inside this industry.
2. synonyms: 8 to 20 words these companies use to describe themselves (e.g. supplier, firm, plant, institute, clinic, vendor).
3. areas: 10 to 25 REAL neighbourhoods, industrial estates, hubs, or business clusters inside {location} where this industry concentrates. Do NOT invent fake places.
4. directories_and_associations: 5 to 15 relevant industry associations, chambers, or public directories (for future review).
5. role_synonyms: 5 to 15 job titles equivalent to the target decision-maker role (for future outreach).

Return valid JSON matching the requested schema.
"""


class Expansion(BaseModel):
    sub_segments: list[str] = Field(default_factory=list)
    synonyms: list[str] = Field(default_factory=list)
    areas: list[str] = Field(default_factory=list)
    directories_and_associations: list[str] = Field(default_factory=list)
    role_synonyms: list[str] = Field(default_factory=list)


@dataclass(frozen=True)
class SeedSpec:
    kind: str  # "serp", "serp_maps", "places"
    query: str
    sub_segment: str | None = None
    lat: float | None = None
    lng: float | None = None
    radius_m: int | None = None
    priority: int = 100


async def expand_campaign(
    industry: str,
    location: str,
    role: str = "",
    *,
    campaign_id: int | None = None,
    db: Session | None = None,
) -> Expansion:
    """Run one 'smart' Gemini call to expand a campaign into sub-segments and areas."""
    prompt = EXPANSION_PROMPT_TEMPLATE.format(
        industry=sanitize_untrusted_text(industry, max_chars=200),
        location=sanitize_untrusted_text(location, max_chars=200),
        role=sanitize_untrusted_text(role or "Founder / Managing Director", max_chars=200),
    )
    expansion = await structured(
        prompt,
        Expansion,
        tier="smart",
        campaign_id=campaign_id,
        step="expand",
        db=db,
    )
    # Deduplicate and strip blanks while preserving order.
    expansion.sub_segments = _dedupe_clean(expansion.sub_segments)
    expansion.synonyms = _dedupe_clean(expansion.synonyms)
    expansion.areas = _dedupe_clean(expansion.areas)
    expansion.directories_and_associations = _dedupe_clean(expansion.directories_and_associations)
    expansion.role_synonyms = _dedupe_clean(expansion.role_synonyms)
    return expansion


def _dedupe_clean(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for raw in items:
        val = " ".join(str(raw).split()).strip()
        key = val.lower()
        if not val or key in seen:
            continue
        seen.add(key)
        out.append(val)
    return out


def build_seeds(
    expansion: Expansion,
    *,
    location: str,
    area_points: list[tuple[str, float, float]] | None = None,
    grid_points: list[tuple[float, float]] | None = None,
    radius_m: int = 5000,
    max_seeds: int | None = None,
) -> list[SeedSpec]:
    """Build deterministic SERP and Places seeds from an Expansion.

    Area-focused seeds receive lower ``priority`` numbers so they run first.
    """
    cap = max_seeds if max_seeds is not None else settings.leadgen_max_seeds
    sub_segments = expansion.sub_segments or [location]
    synonyms = expansion.synonyms or ["companies"]
    areas = expansion.areas or []

    seeds: list[SeedSpec] = []
    seen_queries: set[tuple[str, str, float | None, float | None]] = set()

    def _add(spec: SeedSpec) -> None:
        key = (
            spec.kind,
            spec.query.lower(),
            round(spec.lat, 3) if spec.lat is not None else None,
            round(spec.lng, 3) if spec.lng is not None else None,
        )
        if key in seen_queries:
            return
        seen_queries.add(key)
        seeds.append(spec)

    # 1. Every sub-segment city-wide SERP query (high priority)
    for seg in sub_segments:
        _add(SeedSpec(kind="serp", query=f"{seg} companies in {location}", sub_segment=seg, priority=10))

    # 2. Sub-segment x synonym x area SERP queries
    for i, seg in enumerate(sub_segments):
        syn = synonyms[i % len(synonyms)]
        for area in areas:
            _add(
                SeedSpec(
                    kind="serp",
                    query=f"{seg} {syn} in {area}",
                    sub_segment=seg,
                    priority=20,
                )
            )
            if len(seeds) >= cap:
                break
        if len(seeds) >= cap:
            break

    # 3. Places seeds for geocoded priority areas first, then grid tiles
    for area_name, lat, lng in area_points or []:
        for seg in sub_segments[:10]:
            _add(
                SeedSpec(
                    kind="places",
                    query=f"{seg} in {area_name}",
                    sub_segment=seg,
                    lat=lat,
                    lng=lng,
                    radius_m=radius_m,
                    priority=15,
                )
            )
            if len(seeds) >= cap:
                break
        if len(seeds) >= cap:
            break

    for lat, lng in grid_points or []:
        for seg in sub_segments[:5]:
            _add(
                SeedSpec(
                    kind="places",
                    query=seg,
                    sub_segment=seg,
                    lat=lat,
                    lng=lng,
                    radius_m=radius_m,
                    priority=50,
                )
            )
            if len(seeds) >= cap:
                break
        if len(seeds) >= cap:
            break

    seeds.sort(key=lambda s: s.priority)
    return seeds[:cap]
