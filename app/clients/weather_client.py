"""Weather for the model inputs (crowd, delay, eta, lastmile): Open-Meteo hourly forecast per city.

    weather_for(pairs, cache) -> {(city, local hour): WeatherResult}

- One HTTP call per (city, local date): GET WEATHER_URL?latitude&longitude&hourly=temperature_2m,precipitation
  &timezone=Asia/Kolkata&start_date=D&end_date=D. Open-Meteo serves about 3 months back and 16 days ahead.
  All 24 hours of that day go to Redis at once (weather:{city}:{YYYY-MM-DDTHH}, 1 h, Backend Guide §5).
- Any failure (disabled, HTTP error, bad body, date out of range) returns the default: dry, 27 °C, and is not
  cached. After a failure the API is skipped for FAILURE_COOLDOWN_S so an offline service costs one attempt,
  not one per request. A request waits at most WEATHER_TIMEOUT_MS: a slower fetch (a cold TLS connection
  takes 1-2 s) gets the default now but keeps running in the background and fills the cache for the next
  request. The worker refreshes all cities every 30 minutes (warm_weather), so requests normally hit Redis.
- Licence: Open-Meteo data is CC BY 4.0 (attribution "Weather data by Open-Meteo.com"); the free API is for
  non-commercial use. A commercial deployment sets WEATHER_API_KEY (and the customer-api host in WEATHER_URL).
- Privacy: only the city centre is sent, never a user's location.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Final, Literal

import httpx

from app.clients._tls import tls_context
from app.core.config import get_settings
from app.core.logging import get_logger
from app.data.cache import TTL, Cache, weather_key
from app.utils.geo import CITY_CENTER
from app.utils.time import IST

log = get_logger(__name__)

DEFAULT_WEATHER: Final[dict[str, float]] = {"rain_mm": 0.0, "temp_c": 27.0}
FAILURE_COOLDOWN_S: Final = 60.0
BACKGROUND_TIMEOUT_S: Final = 10.0  # a fetch the request stopped waiting for still gets this long
Source = Literal["cache", "api", "default"]

_down_until = 0.0
_inflight: dict[tuple[int, str, date], asyncio.Task[dict[str, dict[str, float]] | None]] = {}


@dataclass(frozen=True)
class WeatherResult:
    weather: dict[str, float]  # {"rain_mm", "temp_c"}, the model contract's Weather object
    source: Source

    @property
    def is_default(self) -> bool:
        return self.source == "default"


def reset_cooldown() -> None:
    """Tests: forget an earlier failure."""
    global _down_until
    _down_until = 0.0
    _inflight.clear()


def hour_key(city: str, when: datetime) -> tuple[str, str]:
    return city, when.astimezone(IST).strftime("%Y-%m-%dT%H")


def default_result() -> WeatherResult:
    return WeatherResult(dict(DEFAULT_WEATHER), "default")


def parse_hourly(body: dict[str, Any]) -> dict[str, dict[str, float]]:
    """Open-Meteo body -> {"YYYY-MM-DDTHH": {"rain_mm", "temp_c"}}. Hours with missing values are skipped."""
    hourly = body.get("hourly") or {}
    times = hourly.get("time") or []
    temps = hourly.get("temperature_2m") or []
    rain = hourly.get("precipitation") or []
    out: dict[str, dict[str, float]] = {}
    for i, stamp in enumerate(times):
        if i >= len(temps) or i >= len(rain) or temps[i] is None or rain[i] is None:
            continue
        out[str(stamp)[:13]] = {
            "rain_mm": round(max(0.0, float(rain[i])), 1),
            "temp_c": round(float(temps[i]), 1),
        }
    return out


async def _fetch_day(city: str, day: date, client: httpx.AsyncClient | None) -> dict[str, dict[str, float]]:
    s = get_settings()
    lat, lon = CITY_CENTER[city]
    params: dict[str, str | float] = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "temperature_2m,precipitation",
        "timezone": "Asia/Kolkata",
        "start_date": day.isoformat(),
        "end_date": day.isoformat(),
    }
    if s.WEATHER_API_KEY:
        params["apikey"] = s.WEATHER_API_KEY
    timeout = BACKGROUND_TIMEOUT_S  # the request waits WEATHER_TIMEOUT_MS at most (see _day)
    if client is None:
        async with httpx.AsyncClient(timeout=timeout, verify=tls_context()) as own:
            resp = await own.get(s.WEATHER_URL, params=params)
    else:
        resp = await client.get(s.WEATHER_URL, params=params, timeout=timeout)
    resp.raise_for_status()
    hours = parse_hourly(resp.json())
    if not hours:
        raise ValueError("no hourly values")
    return hours


async def _load_day(
    city: str, day: date, cache: Cache | None, client: httpx.AsyncClient | None
) -> dict[str, dict[str, float]] | None:
    """Fetch one city-day and cache all its hours. Failures set the cool-down."""
    global _down_until
    try:
        hours = await asyncio.wait_for(_fetch_day(city, day, client), timeout=BACKGROUND_TIMEOUT_S)
    except Exception as exc:  # HTTP, JSON, out-of-range date, unreachable: default, never fail
        _down_until = time.monotonic() + FAILURE_COOLDOWN_S
        log.warning(
            "weather_unavailable", extra={"city": city, "error": f"{type(exc).__name__}: {exc}"[:200]}
        )
        return None
    if cache is not None:
        await cache.set_many({f"weather:{city}:{h}": v for h, v in hours.items()}, TTL["weather"])
    return hours


def _enabled(city: str) -> bool:
    return get_settings().WEATHER_ENABLED and time.monotonic() >= _down_until and city in CITY_CENTER


async def _day(
    city: str, day: date, cache: Cache | None, client: httpx.AsyncClient | None
) -> dict[str, dict[str, float]] | None:
    """Wait up to WEATHER_TIMEOUT_MS; a slower fetch finishes in the background (one per city-day)."""
    if not _enabled(city):
        return None
    key = (id(asyncio.get_running_loop()), city, day)
    task = _inflight.get(key)
    if task is None:
        task = asyncio.create_task(_load_day(city, day, cache, client))
        _inflight[key] = task
        task.add_done_callback(lambda _t: _inflight.pop(key, None))
    try:
        return await asyncio.wait_for(asyncio.shield(task), timeout=get_settings().WEATHER_TIMEOUT_MS / 1000)
    except TimeoutError:
        log.info("weather_slow", extra={"city": city})
        return None


async def warm_weather(cities: Iterable[str], days: Iterable[date], cache: Cache | None) -> int:
    """Worker job body: fetch and cache every (city, day) without the request timeout. Returns days cached."""
    if not get_settings().WEATHER_ENABLED:
        return 0
    async with httpx.AsyncClient(timeout=BACKGROUND_TIMEOUT_S, verify=tls_context()) as client:
        results = await asyncio.gather(*(_load_day(c, d, cache, client) for c in cities for d in days))
    return sum(1 for r in results if r)


async def weather_for(
    pairs: Iterable[tuple[str, datetime]],
    cache: Cache | None = None,
    client: httpx.AsyncClient | None = None,
) -> dict[tuple[str, str], WeatherResult]:
    """Weather for each (city, time), keyed by hour_key(city, time). One API call per missing (city, day)."""
    wanted: dict[tuple[str, str], tuple[str, datetime]] = {}
    for city, when in pairs:
        wanted.setdefault(hour_key(city, when), (city, when))
    if not wanted:
        return {}
    keys = list(wanted)
    cached = (
        await cache.get_many([weather_key(c, w) for c, w in wanted.values()]) if cache else [None] * len(keys)
    )
    out: dict[tuple[str, str], WeatherResult] = {}
    missing: dict[tuple[str, date], list[tuple[str, str]]] = {}
    for key, hit in zip(keys, cached, strict=True):
        if isinstance(hit, dict) and "rain_mm" in hit and "temp_c" in hit:
            out[key] = WeatherResult(
                {"rain_mm": float(hit["rain_mm"]), "temp_c": float(hit["temp_c"])}, "cache"
            )
        else:
            city, when = wanted[key]
            missing.setdefault((city, when.astimezone(IST).date()), []).append(key)
    if missing:
        days = list(missing)
        fetched = await asyncio.gather(*(_day(city, day, cache, client) for city, day in days))
        for (city, day), hours in zip(days, fetched, strict=True):
            for key in missing[(city, day)]:
                value = (hours or {}).get(key[1])
                out[key] = WeatherResult(value, "api") if value else default_result()
    return out


async def get_weather(
    city: str, when: datetime, cache: Cache | None = None, client: httpx.AsyncClient | None = None
) -> WeatherResult:
    return (await weather_for([(city, when)], cache, client))[hour_key(city, when)]
