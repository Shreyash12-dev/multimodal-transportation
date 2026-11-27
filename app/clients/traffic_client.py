"""Traffic ETA for auto and cab legs (api_eta_min of the eta model, Backend Guide §10.2).

    road_etas(queries, cache) -> TrafficBatch(results per query, warnings)

Providers (TRAFFIC_PROVIDER, key TRAFFIC_API_KEY):
- tomtom: GET https://api.tomtom.com/routing/1/calculateRoute/{lat,lon}:{lat,lon}/json?traffic=true
          -> routes[0].summary.travelTimeInSeconds
- here:   GET https://router.hereapi.com/v8/routes?transportMode=car&return=summary
          -> sum of routes[0].sections[].summary.duration
A future departure is sent as departAt / departureTime; a past or current one is routed with current traffic.

Cache: traffic:{from}:{to}:{slot} per corridor (ends rounded to 3 decimals, ~100 m) and 15-minute slot,
for 15 min.
Fallback (no key, provider none, timeout, HTTP error, bad body): distance / typical speed for the vehicle and
the hour band (the eta stub's FALLBACK_SPEED table, so both agree) and the warning traffic_unavailable
(Backend Guide §12). All corridors are queried concurrently within TRAFFIC_TIMEOUT_MS.
Privacy: coordinates are sent rounded to 4 decimals (~11 m) and never logged.
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Final, Literal

import httpx

from app.clients._tls import tls_context
from app.core.config import get_settings
from app.core.logging import get_logger
from app.data.cache import TRAFFIC_TTL_S, Cache, traffic_key
from app.stubs._common import hour_band
from app.stubs.eta_stub import FALLBACK_SPEED
from app.utils.time import floor_to_minutes, now_ist

log = get_logger(__name__)

TOMTOM_URL: Final = "https://api.tomtom.com/routing/1/calculateRoute"
HERE_URL: Final = "https://router.hereapi.com/v8/routes"
SLOT_MIN: Final = 15
COORD_DIGITS: Final = 4
Source = Literal["api", "cache", "fallback"]


@dataclass(frozen=True)
class RoadQuery:
    city: str
    vehicle: str  # auto / cab
    from_lat: float
    from_lon: float
    to_lat: float
    to_lon: float
    depart: datetime
    distance_km: float
    is_holiday: bool = False

    def key(self) -> str:
        return traffic_key(
            self.from_lat, self.from_lon, self.to_lat, self.to_lon, floor_to_minutes(self.depart, SLOT_MIN)
        )


@dataclass(frozen=True)
class RoadEta:
    api_eta_min: float
    source: Source


@dataclass
class TrafficBatch:
    results: list[RoadEta]
    warnings: list[str] = field(default_factory=list)


def fallback_eta_min(
    vehicle: str, city: str, distance_km: float, when: datetime, is_holiday: bool = False
) -> float:
    """Typical door-to-door road minutes without live traffic: distance / speed(vehicle, hour band)."""
    band = hour_band(city, when, is_holiday)
    speed = FALLBACK_SPEED.get(vehicle, FALLBACK_SPEED["auto"])[band]
    return round(max(0.0, distance_km) / speed * 60.0, 1)


def _fallback(q: RoadQuery) -> RoadEta:
    return RoadEta(fallback_eta_min(q.vehicle, q.city, q.distance_km, q.depart, q.is_holiday), "fallback")


def _c(x: float) -> str:
    return f"{round(x, COORD_DIGITS)}"


def _depart_param(q: RoadQuery) -> str | None:
    return q.depart.isoformat(timespec="seconds") if q.depart > now_ist() else None


async def _tomtom_route(client: httpx.AsyncClient, q: RoadQuery, key: str) -> tuple[float, float]:
    """(minutes with traffic, km) from TomTom calculateRoute."""
    path = f"{_c(q.from_lat)},{_c(q.from_lon)}:{_c(q.to_lat)},{_c(q.to_lon)}"
    params: dict[str, str] = {"key": key, "traffic": "true", "travelMode": "car", "routeType": "fastest"}
    if (depart := _depart_param(q)) is not None:
        params["departAt"] = depart
    resp = await client.get(f"{TOMTOM_URL}/{path}/json", params=params)
    resp.raise_for_status()
    body: dict[str, Any] = resp.json()
    summary = body["routes"][0]["summary"]
    return float(summary["travelTimeInSeconds"]) / 60.0, float(summary.get("lengthInMeters") or 0) / 1000.0


async def _here_route(client: httpx.AsyncClient, q: RoadQuery, key: str) -> tuple[float, float]:
    """(minutes with traffic, km) from HERE routes v8."""
    params: dict[str, str] = {
        "transportMode": "car",
        "origin": f"{_c(q.from_lat)},{_c(q.from_lon)}",
        "destination": f"{_c(q.to_lat)},{_c(q.to_lon)}",
        "return": "summary",
        "apikey": key,
    }
    if (depart := _depart_param(q)) is not None:
        params["departureTime"] = depart
    resp = await client.get(HERE_URL, params=params)
    resp.raise_for_status()
    sections = resp.json()["routes"][0]["sections"]
    minutes = sum(float(s["summary"]["duration"]) for s in sections) / 60.0
    km = sum(float(s["summary"].get("length") or 0) for s in sections) / 1000.0
    return minutes, km


async def _tomtom(client: httpx.AsyncClient, q: RoadQuery, key: str) -> float:
    return (await _tomtom_route(client, q, key))[0]


async def _here(client: httpx.AsyncClient, q: RoadQuery, key: str) -> float:
    return (await _here_route(client, q, key))[0]


async def corridor_route(client: httpx.AsyncClient, q: RoadQuery) -> tuple[float, float] | None:
    """(api_eta_min, distance_km) from the configured provider, or None (not configured / failed). Used by the
    worker's corridor poller (D9): it records only real provider answers, never the fallback table."""
    s = get_settings()
    if not provider_enabled():
        return None
    fetch = _tomtom_route if s.TRAFFIC_PROVIDER == "tomtom" else _here_route
    try:
        minutes, km = await fetch(client, q, s.TRAFFIC_API_KEY)
    except Exception as exc:  # HTTP, JSON, shape: no row for this corridor
        log.warning(
            "corridor_poll_failed", extra={"provider": s.TRAFFIC_PROVIDER, "error": type(exc).__name__}
        )
        return None
    return (round(minutes, 1), round(km, 2)) if minutes > 0 else None


async def _query(client: httpx.AsyncClient, q: RoadQuery) -> RoadEta:
    s = get_settings()
    fetch = _tomtom if s.TRAFFIC_PROVIDER == "tomtom" else _here
    try:
        minutes = await fetch(client, q, s.TRAFFIC_API_KEY)
    except Exception as exc:  # HTTP, JSON, shape: fallback, never fail
        log.warning(
            "traffic_unavailable", extra={"provider": s.TRAFFIC_PROVIDER, "error": type(exc).__name__}
        )
        return _fallback(q)
    if minutes <= 0:
        return _fallback(q)
    return RoadEta(round(minutes, 1), "api")


def provider_enabled() -> bool:
    s = get_settings()
    return s.TRAFFIC_PROVIDER != "none" and bool(s.TRAFFIC_API_KEY)


async def road_etas(
    queries: Sequence[RoadQuery], cache: Cache | None = None, client: httpx.AsyncClient | None = None
) -> TrafficBatch:
    """api_eta_min for every query (same order). Never raises."""
    if not queries:
        return TrafficBatch([])
    s = get_settings()
    if not provider_enabled():
        return TrafficBatch([_fallback(q) for q in queries], ["traffic_unavailable"])

    keys = [q.key() for q in queries]
    cached = await cache.get_many(keys) if cache else [None] * len(keys)
    results: dict[str, RoadEta] = {}
    for key, hit in zip(keys, cached, strict=True):
        if isinstance(hit, dict) and float(hit.get("api_eta_min") or 0) > 0:
            results[key] = RoadEta(float(hit["api_eta_min"]), "cache")
    todo = {k: q for k, q in zip(keys, queries, strict=True) if k not in results}

    if todo:
        timeout = s.TRAFFIC_TIMEOUT_MS / 1000

        async def run(c: httpx.AsyncClient) -> list[RoadEta]:
            tasks = [asyncio.ensure_future(_query(c, q)) for q in todo.values()]
            done, pending = await asyncio.wait(tasks, timeout=timeout)
            for t in pending:
                t.cancel()
            return [
                t.result() if t in done else _fallback(q) for t, q in zip(tasks, todo.values(), strict=True)
            ]

        if client is None:
            async with httpx.AsyncClient(timeout=timeout, verify=tls_context()) as own:
                fetched = await run(own)
        else:
            fetched = await run(client)
        fresh: dict[str, Any] = {}
        for key, eta in zip(todo, fetched, strict=True):
            results[key] = eta
            if eta.source == "api":
                fresh[key] = {"api_eta_min": eta.api_eta_min}
        if cache is not None and fresh:
            await cache.set_many(fresh, TRAFFIC_TTL_S)

    out = [results[k] for k in keys]
    warnings = ["traffic_unavailable"] if any(r.source == "fallback" for r in out) else []
    return TrafficBatch(out, warnings)
