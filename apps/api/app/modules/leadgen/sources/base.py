"""Base types and protocol for leadgen discovery sources (Task 5)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class RawHit:
    source: str
    name: str | None = None
    address: str | None = None
    phone: str | None = None
    website: str | None = None
    lat: float | None = None
    lng: float | None = None
    external_id: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SeedInput:
    id: int | None
    kind: str
    query: str
    sub_segment: str | None = None
    lat: float | None = None
    lng: float | None = None
    radius_m: int | None = None


class Source(Protocol):
    name: str

    async def run(self, seed: SeedInput) -> list[RawHit]: ...
