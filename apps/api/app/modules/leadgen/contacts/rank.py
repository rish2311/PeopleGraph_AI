"""Title normalization, role matching, seniority tie-break, and confidence (Day 2 Task 6)."""

from __future__ import annotations

import re

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.sanitize import sanitize_untrusted_text
from app.modules.leadgen.llm import structured

_ABBREV_MAP: dict[str, str] = {
    "gm": "general manager",
    "vp": "vice president",
    "svp": "senior vice president",
    "evp": "executive vice president",
    "avp": "assistant vice president",
    "ops": "operations",
    "mgr": "manager",
    "hod": "head of department",
    "md": "managing director",
    "ceo": "chief executive officer",
    "coo": "chief operating officer",
    "cfo": "chief financial officer",
    "cto": "chief technology officer",
    "hr": "human resources",
    "mfg": "manufacturing",
    "engr": "engineering",
    "dir": "director",
}

DEFAULT_SOURCE_RELIABILITY: dict[str, float] = {
    "website": 0.9,
    "serp_linkedin": 0.6,
    "directory": 0.55,
    "news": 0.5,
    "job_post": 0.5,
}

DEFAULT_SENIORITY_WEIGHTS: dict[str, float] = {
    "chief": 1.0,
    "founder": 1.0,
    "owner": 1.0,
    "managing director": 1.0,
    "director": 0.95,
    "vice president": 0.92,
    "president": 0.92,
    "general manager": 0.9,
    "head": 0.88,
    "plant head": 0.9,
    "principal": 0.95,
    "dean": 0.9,
    "manager": 0.72,
    "lead": 0.55,
    "engineer": 0.4,
    "executive": 0.4,
    "intern": 0.1,
    "junior": 0.2,
}


class RoleScoreItem(BaseModel):
    name: str
    title: str | None = None
    score: float = Field(ge=0.0, le=1.0)
    reason: str = ""


class RoleScoreBatch(BaseModel):
    items: list[RoleScoreItem] = Field(default_factory=list)


def normalize_title(title: str | None) -> str:
    """Lowercase, strip punctuation, and expand common abbreviations."""
    if not title:
        return ""
    s = re.sub(r"[^a-z0-9\s]", " ", title.lower())
    tokens = []
    for tok in s.split():
        tokens.append(_ABBREV_MAP.get(tok, tok))
    return " ".join(tokens).strip()


def seniority_weight(normalized_title: str, weights: dict[str, float] | None = None) -> float:
    table = weights or DEFAULT_SENIORITY_WEIGHTS
    best = 0.5
    for phrase, w in table.items():
        if phrase in normalized_title:
            best = max(best, w)
    return best


def exact_or_synonym_score(
    normalized_title: str,
    target_role: str,
    role_synonyms: list[str] | None = None,
) -> float | None:
    """Return 0.9-1.0 for exact/synonym matches, else None (defer to LLM)."""
    if not normalized_title:
        return None
    norm_target = normalize_title(target_role)
    if norm_target and (norm_target == normalized_title or norm_target in normalized_title):
        return 0.98 if norm_target == normalized_title else 0.92
    for syn in role_synonyms or []:
        norm_syn = normalize_title(syn)
        if norm_syn and (norm_syn == normalized_title or norm_syn in normalized_title):
            return 0.95 if norm_syn == normalized_title else 0.90
    return None


def compute_confidence(
    *,
    source_kind: str,
    role_score: float,
    has_valid_evidence: bool,
    appears_current: bool = True,
    source_reliability_map: dict[str, float] | None = None,
) -> float:
    """Single tunable formula combining source reliability, role match, evidence, recency."""
    rel_map = source_reliability_map or DEFAULT_SOURCE_RELIABILITY
    rel = rel_map.get(source_kind, 0.5)
    ev_factor = 1.0 if has_valid_evidence else 0.5
    recency_factor = 1.0 if appears_current else 0.6
    score = rel * (0.45 + 0.55 * max(0.0, min(1.0, role_score))) * ev_factor * recency_factor
    return round(max(0.0, min(1.0, score)), 3)


async def score_titles_batch(
    candidates: list[tuple[str, str | None]],
    *,
    target_role: str,
    role_synonyms: list[str] | None = None,
    campaign_id: int | None = None,
    db: Session | None = None,
) -> dict[tuple[str, str], float]:
    """Score candidates against target_role using exact/synonym match, then one batched LLM call."""
    scores: dict[tuple[str, str], float] = {}
    need_llm: list[tuple[str, str]] = []

    for name, title in candidates:
        norm_t = normalize_title(title)
        key = (name.lower().strip(), (title or "").lower().strip())
        direct = exact_or_synonym_score(norm_t, target_role, role_synonyms)
        if direct is not None:
            scores[key] = direct
        else:
            need_llm.append((name, title or ""))

    if need_llm:
        lines = "\n".join(f"- {sanitize_untrusted_text(n, max_chars=80)} | {sanitize_untrusted_text(t, max_chars=120)}" for n, t in need_llm[:30])
        syns_text = ", ".join(role_synonyms or []) or "none"
        prompt = (
            f"Target decision-maker role: {sanitize_untrusted_text(target_role, max_chars=120)}\n"
            f"Role synonyms: {sanitize_untrusted_text(syns_text, max_chars=300)}\n\n"
            "Score each candidate from 0.0 to 1.0 on how well their title matches the target "
            "decision-maker role (prefer senior decision makers over junior roles).\n"
            f"Candidates:\n{lines}\n"
        )
        try:
            batch = await structured(
                prompt,
                RoleScoreBatch,
                tier="cheap",
                campaign_id=campaign_id,
                step="contact_rank",
                db=db,
            )
            for item in batch.items:
                k = (item.name.lower().strip(), (item.title or "").lower().strip())
                scores[k] = round(max(0.0, min(1.0, item.score)), 3)
        except Exception:
            for name, title in need_llm:
                k = (name.lower().strip(), (title or "").lower().strip())
                scores.setdefault(k, 0.3)

    return scores
