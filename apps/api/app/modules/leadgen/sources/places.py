"""Google Places (New) Text Search connector (Task 5).

Note for legal review: Google Places terms restrict storing certain content beyond
``place_id``. We persist only the minimal operational fields required for deduplication
and classification, and record provenance.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from app.core.config import settings
from app.modules.leadgen.sources.base import RawHit, SeedInput

logger = logging.getLogger(__name__)

PLACES_TEXT_SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"
FIELD_MASK = ",".join(
    [
        "places.id",
        "places.displayName",
        "places.formattedAddress",
        "places.websiteUri",
        "places.nationalPhoneNumber",
        "places.location",
        "places.types",
        "nextPageToken",
    ]
)

_PLACES_SEMAPHORE = asyncio.Semaphore(10)


class PlacesSource:
    name = "places"

    def __init__(self, api_key: str | None = None, *, max_pages: int = 3) -> None:
        self.api_key = (api_key if api_key is not None else settings.google_places_api_key).strip()
        self.max_pages = max(1, min(max_pages, 3))

    async def run(self, seed: SeedInput) -> list[RawHit]:
        if not self.api_key:
            logger.warning("GOOGLE_PLACES_API_KEY missing; skipping Places seed %r", seed.query)
            return []

        headers = {
            "X-Goog-Api-Key": self.api_key,
            "X-Goog-FieldMask": FIELD_MASK,
            "Content-Type": "application/json",
        }
        hits: list[RawHit] = []
        page_token: str | None = None

        async with httpx.AsyncClient(timeout=15.0) as client:
            for page in range(self.max_pages):
                body: dict[str, Any] = {
                    "textQuery": seed.query,
                    "pageSize": 20,
                }
                if seed.lat is not None and seed.lng is not None:
                    body["locationBias"] = {
                        "circle": {
                            "center": {"latitude": seed.lat, "longitude": seed.lng},
                            "radius": float(seed.radius_m or 5000),
                        }
                    }
                if page_token:
                    body["pageToken"] = page_token

                data = await self._post_with_retry(client, headers, body)
                if not data:
                    break
                for place in data.get("places") or []:
                    hits.append(self._to_hit(place))
                page_token = data.get("nextPageToken")
                if not page_token:
                    break
                if page + 1 < self.max_pages:
                    await asyncio.sleep(0.2)

        return hits

    async def _post_with_retry(
        self,
        client: httpx.AsyncClient,
        headers: dict[str, str],
        body: dict[str, Any],
    ) -> dict[str, Any] | None:
        async with _PLACES_SEMAPHORE:
            for attempt in range(4):
                try:
                    resp = await client.post(PLACES_TEXT_SEARCH_URL, headers=headers, json=body)
                    if resp.status_code == 429 or 500 <= resp.status_code < 600:
                        await asyncio.sleep(min(2.0 ** attempt, 12.0))
                        continue
                    resp.raise_for_status()
                    return resp.json()
                except httpx.HTTPError as exc:
                    if attempt == 3:
                        logger.warning("Places request failed after retries: %s", exc)
                        return None
                    await asyncio.sleep(min(2.0 ** attempt, 12.0))
        return None

    @staticmethod
    def _to_hit(place: dict[str, Any]) -> RawHit:
        display_name = place.get("displayName") or {}
        location = place.get("location") or {}
        return RawHit(
            source="places",
            name=display_name.get("text") if isinstance(display_name, dict) else None,
            address=place.get("formattedAddress"),
            phone=place.get("nationalPhoneNumber"),
            website=place.get("websiteUri"),
            lat=location.get("latitude"),
            lng=location.get("longitude"),
            external_id=place.get("id"),
            payload={
                "types": place.get("types") or [],
                "place_id": place.get("id"),
            },
        )
