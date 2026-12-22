"""Structured LLM calls via Google Gemini (independent of legacy Ollama code)."""

from __future__ import annotations

import asyncio
import logging
from typing import Literal, TypeVar

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import LlmUsage

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)
Tier = Literal["cheap", "smart"]

_SEMAPHORE: asyncio.Semaphore | None = None
_SEMAPHORE_LIMIT: int | None = None


class LLMError(RuntimeError):
    """Raised when Gemini structured generation fails after retries."""


class LLMConfigError(LLMError):
    """Raised when GEMINI_API_KEY or google-genai SDK is missing."""


def _get_semaphore() -> asyncio.Semaphore:
    global _SEMAPHORE, _SEMAPHORE_LIMIT
    limit = max(1, int(settings.leadgen_llm_concurrency))
    if _SEMAPHORE is None or _SEMAPHORE_LIMIT != limit:
        _SEMAPHORE = asyncio.Semaphore(limit)
        _SEMAPHORE_LIMIT = limit
    return _SEMAPHORE


def model_for_tier(tier: Tier) -> str:
    if tier == "cheap":
        return settings.leadgen_llm_model_cheap
    if tier == "smart":
        return settings.leadgen_llm_model_smart
    raise ValueError(f"Unsupported LLM tier: {tier!r}")


def _record_usage(
    db: Session | None,
    *,
    campaign_id: int | None,
    step: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
) -> None:
    if db is None:
        return
    try:
        db.add(
            LlmUsage(
                campaign_id=campaign_id,
                step=step,
                model=model,
                input_tokens=max(0, int(input_tokens or 0)),
                output_tokens=max(0, int(output_tokens or 0)),
            )
        )
        db.commit()
    except Exception as exc:  # pragma: no cover - telemetry must not crash callers
        db.rollback()
        logger.warning("Failed to persist llm_usage: %s", exc)


def _is_retryable_status(exc: Exception) -> bool:
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if isinstance(code, int) and (code == 429 or 500 <= code < 600):
        return True
    msg = str(exc).lower()
    return "429" in msg or "rate limit" in msg or "resource_exhausted" in msg or "503" in msg or "500" in msg


async def structured(
    prompt: str,
    schema: type[T],
    *,
    tier: Tier = "cheap",
    campaign_id: int | None = None,
    step: str = "generic",
    db: Session | None = None,
    max_json_retries: int = 2,
) -> T:
    """Call Gemini and validate the response against a Pydantic ``schema``.

    - Enforces a global ``asyncio.Semaphore(LEADGEN_LLM_CONCURRENCY)``.
    - Retries up to ``max_json_retries`` times on invalid JSON/schema output.
    - Applies exponential backoff on 429/5xx errors.
    - Persists token counts to ``llm_usage`` when ``db`` is provided.
    """
    api_key = settings.gemini_api_key.strip()
    if not api_key:
        raise LLMConfigError("GEMINI_API_KEY is not configured.")

    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise LLMConfigError(
            "google-genai package is not installed. Run: pip install google-genai"
        ) from exc

    model = model_for_tier(tier)
    client = genai.Client(api_key=api_key)
    sem = _get_semaphore()

    last_error: Exception | None = None
    json_failures = 0
    backoff_attempt = 0

    while True:
        async with sem:
            try:
                response = await client.aio.models.generate_content(
                    model=model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=schema,
                        temperature=0,
                    ),
                )
            except Exception as exc:
                if _is_retryable_status(exc) and backoff_attempt < 4:
                    delay = min(2.0 ** backoff_attempt, 16.0)
                    backoff_attempt += 1
                    logger.warning(
                        "Gemini transient error (step=%s, model=%s, attempt=%d): %s; sleeping %.1fs",
                        step,
                        model,
                        backoff_attempt,
                        type(exc).__name__,
                        delay,
                    )
                    await asyncio.sleep(delay)
                    continue
                raise LLMError(f"Gemini call failed (step={step}, model={model}): {exc}") from exc

        usage = getattr(response, "usage_metadata", None)
        input_tokens = getattr(usage, "prompt_token_count", 0) or 0
        output_tokens = getattr(usage, "candidates_token_count", 0) or 0
        _record_usage(
            db,
            campaign_id=campaign_id,
            step=step,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )

        raw_text = getattr(response, "text", None) or ""
        parsed = getattr(response, "parsed", None)
        try:
            if isinstance(parsed, schema):
                return parsed
            return schema.model_validate_json(raw_text)
        except (ValidationError, ValueError) as exc:
            last_error = exc
            json_failures += 1
            if json_failures > max_json_retries:
                raise LLMError(
                    f"Gemini returned invalid structured JSON after {max_json_retries} retries "
                    f"(step={step}): {exc}"
                ) from exc
            logger.warning(
                "Invalid JSON from Gemini (step=%s, retry=%d/%d): %s",
                step,
                json_failures,
                max_json_retries,
                exc,
            )
