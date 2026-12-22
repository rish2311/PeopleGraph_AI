"""Saturation detection for iterative discovery batches (Task 9)."""

from __future__ import annotations

from app.core.config import settings


def is_saturated(
    batch_rates: list[float],
    *,
    threshold: float | None = None,
    consecutive: int | None = None,
) -> bool:
    """Return True when the last ``consecutive`` batches yielded < ``threshold`` new rate."""
    thresh = threshold if threshold is not None else settings.leadgen_saturation_threshold
    need = consecutive if consecutive is not None else settings.leadgen_saturation_batches
    if len(batch_rates) < need:
        return False
    return all(rate < thresh for rate in batch_rates[-need:])
