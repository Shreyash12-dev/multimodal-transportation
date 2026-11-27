"""(+) Geocoder fallback for /v1/places/suggest: any OSM Nominatim-compatible /search endpoint.

Used only when the gazetteer and the user's saved places have nothing. It follows the Nominatim usage policy
(https://operations.osmfoundation.org/policies/nominatim/):
  - at most 1 request per second across all API processes (a Redis lock; an in-process lock if Redis is down).
    A call that would exceed the rate is skipped, not queued: suggest returns what it has instead of waiting;
  - an identifying User-Agent (GEOCODER_USER_AGENT; generic, no personal data);
  - results cached 24 h under geocode:{lang}:{query}, including empty results;
  - queries shorter than 3 characters are never sent (no keystroke-level autocomplete against the public API);
  - search bounded to the three city boxes, and results outside them are dropped.
For production traffic point GEOCODER_URL at a self-hosted Nominatim (same API) or a commercial provider.
Data © OpenStreetMap contributors (ODbL), recorded in ml/TravelAI/01_data/LICENCES.md.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any, Final

import httpx

from app.core.config import get_settings
from app.core.logging import get_logger
from app.data.cache import Cache, normalise_query
from app.utils.geo import CITY_BBOX, city_containing

log = get_logger(__name__)

MIN_QUERY_CHARS: Final = 3
LOCK_KEY: Final = "geocode_lock"
MAX_RESULTS: Final = 5

# Union of the city boxes: left, top, right, bottom.
_VIEWBOX: Final = ",".join(
    str(v)
    for v in (
        min(b[0] for b in CITY_BBOX.values()),
        max(b[3] for b in CITY_BBOX.values()),
        max(b[2] for b in CITY_BBOX.values()),
        min(b[1] for b in CITY_BBOX.values()),
    )
)

_KIND_BY_TYPE: Final[dict[str, str]] = {
    "university": "college",
    "college": "college",
    "school": "college",
    "station": "station",
    "bus_station": "station",
    "halt": "station",
    "subway_entrance": "station",
    "stop": "station",
    "hospital": "hospital",
    "place_of_worship": "landmark",
    "attraction": "landmark",
    "museum": "landmark",
    "monument": "landmark",
    "mall": "landmark",
    "suburb": "area",
    "neighbourhood": "area",
    "quarter": "area",
    "village": "area",
    "city": "area",
    "town": "area",
}

_local_lock = asyncio.Lock()
_last_call = 0.0


def cache_query(query: str, lang: str) -> str:
    """Normalised query for the geocode:{...} key; the language is part of it (names come back localised)."""
    return f"{lang}:{normalise_query(query)}"


def kind_for(item: dict[str, Any]) -> str:
    return _KIND_BY_TYPE.get(
        str(item.get("type") or ""), _KIND_BY_TYPE.get(str(item.get("addresstype") or ""), "place")
    )


def parse_results(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Nominatim jsonv2 rows -> PlaceSuggestion dicts, keeping only points inside the three cities."""
    out: list[dict[str, Any]] = []
    seen: set[tuple[float, float]] = set()
    for item in items:
        try:
            lat, lon = float(item["lat"]), float(item["lon"])
        except (KeyError, TypeError, ValueError):
            continue
        city = city_containing(lat, lon)
        if city is None:
            continue
        key = (round(lat, 4), round(lon, 4))
        if key in seen:
            continue
        seen.add(key)
        name = item.get("name") or str(item.get("display_name") or "").split(",")[0].strip()
        if not name:
            continue
        out.append(
            {"name": name, "lat": round(lat, 6), "lon": round(lon, 6), "kind": kind_for(item), "city": city}
        )
    return out[:MAX_RESULTS]


async def _acquire_slot(cache: Cache) -> bool:
    """One request per GEOCODER_MIN_INTERVAL_S. Redis SET NX PX across processes; local fallback."""
    global _last_call
    interval = get_settings().GEOCODER_MIN_INTERVAL_S
    got = await cache.try_lock(LOCK_KEY, int(interval * 1000))
    if got is not None:
        return got
    async with _local_lock:
        now = time.monotonic()
        if now - _last_call < interval:
            return False
        _last_call = now
        return True


async def search(
    query: str, *, lang: str, cache: Cache, client: httpx.AsyncClient | None = None
) -> list[dict[str, Any]]:
    """Suggestions from the geocoder (cached). Never raises: errors, throttling and short queries give []."""
    s = get_settings()
    q = normalise_query(query)
    if not s.GEOCODER_ENABLED or len(q.replace(" ", "")) < MIN_QUERY_CHARS:
        return []
    ckey = cache_query(q, lang)
    cached = await cache.get_geocode(ckey)
    if isinstance(cached, list):
        return cached
    if not await _acquire_slot(cache):
        log.info("geocoder_throttled")
        return []
    params = {
        "q": query.strip(),
        "format": "jsonv2",
        "limit": str(MAX_RESULTS * 2),
        "countrycodes": "in",
        "viewbox": _VIEWBOX,
        "bounded": "1",
        "accept-language": lang,
    }
    headers = {"User-Agent": s.GEOCODER_USER_AGENT}
    url = s.GEOCODER_URL.rstrip("/") + "/search"
    try:
        if client is None:
            async with httpx.AsyncClient(timeout=s.GEOCODER_TIMEOUT_MS / 1000) as c:
                r = await c.get(url, params=params, headers=headers)
        else:
            r = await client.get(url, params=params, headers=headers, timeout=s.GEOCODER_TIMEOUT_MS / 1000)
        r.raise_for_status()
        data = r.json()
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("geocoder_failed", extra={"error": repr(exc)[:200]})
        return []
    results = parse_results(data if isinstance(data, list) else [])
    await cache.set_geocode(ckey, results)
    return results


def reset_throttle() -> None:
    global _last_call
    _last_call = 0.0
