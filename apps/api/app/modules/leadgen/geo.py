"""Geocoding and geo-tiling helpers for leadgen discovery (Task 4)."""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

EARTH_RADIUS_KM = 6371.0088

_GEOCODE_CACHE: dict[str, tuple[float, float]] = {}


@dataclass(frozen=True)
class GeoPoint:
    lat: float
    lng: float


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in kilometers between two coordinates."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def haversine_meters(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    return haversine_km(lat1, lng1, lat2, lng2) * 1000.0


def make_grid(center: GeoPoint, radius_km: float, step_km: float) -> list[GeoPoint]:
    """Generate grid points covering a circle of ``radius_km`` around ``center``."""
    if radius_km <= 0 or step_km <= 0:
        return [center]

    deg_lat_per_km = 1.0 / 111.32
    cos_lat = max(math.cos(math.radians(center.lat)), 0.1)
    deg_lng_per_km = 1.0 / (111.32 * cos_lat)

    points: list[GeoPoint] = []
    steps = int(math.ceil(radius_km / step_km))
    for i in range(-steps, steps + 1):
        for j in range(-steps, steps + 1):
            d_north = i * step_km
            d_east = j * step_km
            lat = center.lat + d_north * deg_lat_per_km
            lng = center.lng + d_east * deg_lng_per_km
            if haversine_km(center.lat, center.lng, lat, lng) <= radius_km + 1e-6:
                points.append(GeoPoint(lat=round(lat, 6), lng=round(lng, 6)))
    return points


def filter_points_in_radius(
    center: GeoPoint,
    named_points: list[tuple[str, GeoPoint]],
    radius_km: float,
) -> list[tuple[str, GeoPoint]]:
    """Drop geocoded area points that land outside the campaign radius."""
    kept: list[tuple[str, GeoPoint]] = []
    for name, point in named_points:
        dist = haversine_km(center.lat, center.lng, point.lat, point.lng)
        if dist <= radius_km:
            kept.append((name, point))
        else:
            logger.info(
                "Dropping out-of-bbox area %r (%.1f km > %.1f km radius)",
                name,
                dist,
                radius_km,
            )
    return kept


async def geocode(location: str) -> GeoPoint | None:
    """Geocode a location via Google Places Text Search, falling back to Nominatim."""
    key = " ".join(location.lower().split())
    if not key:
        return None
    if key in _GEOCODE_CACHE:
        lat, lng = _GEOCODE_CACHE[key]
        return GeoPoint(lat=lat, lng=lng)

    point = await _geocode_places(location)
    if point is None:
        point = await _geocode_nominatim(location)
    if point is not None:
        _GEOCODE_CACHE[key] = (point.lat, point.lng)
    return point


async def _geocode_places(location: str) -> GeoPoint | None:
    api_key = settings.google_places_api_key.strip()
    if not api_key:
        return None
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                "https://places.googleapis.com/v1/places:searchText",
                headers={
                    "X-Goog-Api-Key": api_key,
                    "X-Goog-FieldMask": "places.location",
                },
                json={"textQuery": location, "pageSize": 1},
            )
            resp.raise_for_status()
            places = resp.json().get("places") or []
            if not places:
                return None
            loc = places[0].get("location") or {}
            lat = loc.get("latitude")
            lng = loc.get("longitude")
            if lat is None or lng is None:
                return None
            return GeoPoint(lat=float(lat), lng=float(lng))
    except Exception as exc:
        logger.warning("Places geocode failed for %r: %s", location, exc)
        return None


async def _geocode_nominatim(location: str) -> GeoPoint | None:
    try:
        async with httpx.AsyncClient(
            timeout=10.0,
            headers={"User-Agent": settings.leadgen_fetch_user_agent},
        ) as client:
            resp = await client.get(
                "https://nominatim.openstreetmap.org/search",
                params={"q": location, "format": "json", "limit": 1},
            )
            resp.raise_for_status()
            items = resp.json() or []
            if not items:
                return None
            return GeoPoint(lat=float(items[0]["lat"]), lng=float(items[0]["lon"]))
    except Exception as exc:
        logger.warning("Nominatim geocode failed for %r: %s", location, exc)
        return None
