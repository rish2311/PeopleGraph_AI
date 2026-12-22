"""Sanitize untrusted web/search text before sending it into LLM prompts."""

from __future__ import annotations

import re

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_MULTISPACE_RE = re.compile(r"[ \t]+")
_MULTINEWLINE_RE = re.compile(r"\n{3,}")
_INJECTION_TAG_RE = re.compile(r"</?\s*(system|assistant|user|instructions?|prompt)\b[^>]*>", re.IGNORECASE)


def sanitize_untrusted_text(text: str | None, *, max_chars: int = 8000) -> str:
    """Clean untrusted homepage or search text to reduce prompt-injection risk."""
    if not text:
        return ""
    cleaned = str(text)
    cleaned = _CONTROL_CHARS_RE.sub(" ", cleaned)
    cleaned = _INJECTION_TAG_RE.sub(" ", cleaned)
    cleaned = cleaned.replace("```", "'''")
    cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = _MULTISPACE_RE.sub(" ", cleaned)
    cleaned = _MULTINEWLINE_RE.sub("\n\n", cleaned)
    cleaned = cleaned.strip()
    if len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars]
    return cleaned
