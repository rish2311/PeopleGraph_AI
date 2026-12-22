"""Serper web search and maps connectors (Task 5)."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from app.core.config import settings
from app.modules.leadgen.sources.base import RawHit, SeedInput

logger = logging.getLogger(__name__)

SERPER_SEARCH_URL = "https://google.serper.dev/search"
SERPER_MAPS_URL = "https://google.serper.dev/maps"


class SerperSource:
    name = "serp"

    def __init__(
        self,
        api_key: str | None = None,
        *,
        gl: str = "in",
        max_pages: int = 3,
        include_maps: bool = True,
    ) -> None:
        self.api_key = (api_key if api_key is not None else settings.serper_api_key).strip()
        self.gl = gl
        self.max_pages = max(1, min(max_pages, 3))
        self.include_maps = include_maps

    async def run(self, seed: SeedInput) -> list[RawHit]:
        if not self.api_key:
            logger.warning("SERPER_API_KEY missing; skipping Serper seed %r", seed.query)
            return []

        headers = {"X-API-KEY": self.api_key, "Content-Type": "application/json"}
        hits: list[RawHit] = []

        async with httpx.AsyncClient(timeout=15.0) as client:
            for page in range(1, self.max_pages + 1):
                data = await self._post_with_retry(
                    client,
                    SERPER_SEARCH_URL,
                    headers,
                    {"q": seed.query, "gl": self.gl, "num": 10, "page": page},
                )
                if not data:
                    break
                organic = data.get("organic") or []
                for item in organic:
                    hits.append(
                        RawHit(
                            source="serp",
                            name=item.get("title"),
                            address=None,
                            phone=None,
                            website=item.get("link"),
                            external_id=item.get("link"),
                            payload={
                                "snippet": item.get("snippet"),
                                "position": item.get("position"),
                                "link": item.get("link"),
                            },
                        )
                    )
                if len(organic) < 5:
                    break

            if self.include_maps:
                maps_data = await self._post_with_retry(
                    client,
                    SERPER_MAPS_URL,
                    headers,
                    {"q": seed.query, "gl": self.gl},
                )
                for place in (maps_data or {}).get("places") or []:
                    hits.append(
                        RawHit(
                            source="serp_maps",
                            name=place.get("title"),
                            address=place.get("address"),
                            phone=place.get("phoneNumber"),
                            website=place.get("website"),
                            lat=place.get("latitude"),
                            lng=place.get("longitude"),
                            external_id=place.get("placeId") or place.get("cid"),
                            payload={
                                "category": place.get("category"),
                                "rating": place.get("rating"),
                                "types": place.get("types") or [],
                            },
                        )
                    )

        return hits

    async def _post_with_retry(
        self,
        client: httpx.AsyncClient,
        url: str,
        headers: dict[str, str],
        body: dict[str, Any],
    ) -> dict[str, Any] | None:
        for attempt in range(4):
            try:
                resp = await client.post(url, headers=headers, json=body)
                if resp.status_code == 429 or 500 <= resp.status_code < 600:
                    await asyncio.sleep(min(2.0 ** attempt, 12.0))
                    continue
                resp.raise_for_status()
                return resp.json()
            except httpx.HTTPError as exc:
                if attempt == 3:
                    logger.warning("Serper request failed (%s): %s", url, exc)
                    return None
                await asyncio.sleep(min(2.0 ** attempt, 12.0))
        return None
