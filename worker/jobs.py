"""arq jobs (Backend Guide §9 Agent 9, §10.5, §11 step 7, §13; Doc 1 §6 D6, D8, D9).

Every job takes the arq ctx. Dependencies come from ctx when present (tests put fakes there), else the
process-wide clients: ctx["cache"], ctx["http"], ctx["push"], ctx["models"], ctx["session_factory"],
ctx["db_connect"], ctx["now"] (a function), ctx["raw_dir"], ctx["corridors_file"].

warm_weather_job       hourly   weather:{city}:{hour} for today and tomorrow, all cities (Open-Meteo)
weather_archive_job    00:20    D6: yesterday's 24 hours per city -> raw/weather/weather_<city>_<date>.csv
traffic_poll_job       15 min   D9: each corridor of worker/corridors.json -> one row (timestamp,
                                corridor_id, api_eta_min, distance_km) in raw/traffic/, one file per city-day.
                                Only real provider answers are written: no key -> skipped (logged).
live_bus_poll_job      1 min    D8: GTFS-Realtime per operator (GTFS_RT_FEEDS) -> vehicle rows (timestamp,
                                vehicle_id, route_id, trip_id, lat, lon) in raw/live_bus/; trip delays ->
                                Redis live:{trip_id} (LIVE_DELAY_TTL_S). No feed configured -> skipped.
monitoring_sweep_job   2 min    Agent 9: live delays on active bookings -> alerts (committed) -> FCM pushes
nightly_export_job     02:10    crowd_feedback + anonymised route_choices of yesterday
                                (scripts/export_feedback.py) -> raw files -> rclone copy (skipped if absent)
cache_warmup_job       04:30    §11 step 7: crowd per (bus route, stop, hour) and safety per (stop, hour)
                                for today, 500 items per batch, cached until the end of each hour. Only for
                                a model that is not on its stub (scoring never reads cached stub answers).
retention_job          03:00    plan_results past expiry (24 h), plan_requests older than 90 days
purge_voice_media_job  hourly   voice uploads and TTS replies older than 24 h
Files are written with a header when new and appended after; raw files are never rewritten.
"""

from __future__ import annotations

import asyncio
import csv
import json
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Final

import httpx

from app.agents.monitoring import agent as monitoring
from app.clients import gtfs_rt
from app.clients.model_client import ModelClient, get_model_client
from app.clients.push_client import PushClient, get_push_client
from app.clients.traffic_client import RoadQuery, corridor_route, provider_enabled
from app.clients.weather_client import _fetch_day, warm_weather, weather_for
from app.core.config import get_settings
from app.core.logging import get_logger
from app.data.cache import Cache, crowd_key, get_cache, live_key, safety_key
from app.data.media import purge_voice_media
from app.data.reference import get_reference_data
from app.data.retention import run_retention
from app.schemas.models import CrowdInput, SafetyInput
from app.utils.geo import CITY_CENTER
from app.utils.time import IST, now_ist

log = get_logger(__name__)

ROOT: Final = Path(__file__).resolve().parents[1]
TRAFFIC_COLUMNS: Final = ("timestamp", "corridor_id", "api_eta_min", "distance_km")
LIVE_BUS_COLUMNS: Final = ("timestamp", "vehicle_id", "route_id", "trip_id", "lat", "lon")
WEATHER_COLUMNS: Final = ("time", "precipitation_mm", "temperature_2m_c", "city", "lat", "lon")
WARM_BATCH: Final = 500
WARM_HOURS: Final = range(5, 24)
TRAFFIC_CONCURRENCY: Final = 4


# ---------------------------------------------------------------- ctx helpers
def _now(ctx: Mapping[str, Any]) -> datetime:
    fn: Callable[[], datetime] = ctx.get("now", now_ist)
    return fn()


def _cache(ctx: Mapping[str, Any]) -> Cache:
    cache: Cache = ctx.get("cache") or get_cache()
    return cache


def _raw_dir(ctx: Mapping[str, Any]) -> Path:
    raw = Path(ctx.get("raw_dir") or get_settings().RAW_DATA_DIR)
    return raw if raw.is_absolute() else ROOT / raw


def _session_factory(ctx: Mapping[str, Any]) -> Any:
    if "session_factory" in ctx:
        return ctx["session_factory"]
    from app.data.db import session_scope

    return session_scope


def append_csv(path: Path, columns: Sequence[str], rows: Iterable[Mapping[str, Any]]) -> int:
    """Append rows (header written when the file is new). Returns the number of rows written."""
    rows = list(rows)
    if not rows:
        return 0
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with path.open("a", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(columns), extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerows(rows)
    return len(rows)


# ---------------------------------------------------------------- weather (D6)
async def warm_weather_job(ctx: dict[str, Any]) -> int:
    """Refresh weather:{city}:{hour} for today and tomorrow (Open-Meteo, one call per city-day)."""
    today = _now(ctx).date()
    return await warm_weather(tuple(CITY_CENTER), (today, today + timedelta(days=1)), _cache(ctx))


async def weather_archive_job(ctx: dict[str, Any]) -> dict[str, int]:
    """D6 daily file: yesterday's 24 hourly values per city (never overwritten)."""
    day = _now(ctx).date() - timedelta(days=1)
    out: dict[str, int] = {}
    for city, (lat, lon) in CITY_CENTER.items():
        path = _raw_dir(ctx) / "weather" / f"weather_{city}_{day.isoformat()}.csv"
        if path.exists():
            out[city] = 0
            continue
        try:
            hours = await _fetch_day(city, day, ctx.get("http"))
        except Exception as exc:  # one city failing does not stop the others
            log.warning("weather_archive_failed", extra={"city": city, "error": type(exc).__name__})
            out[city] = -1
            continue
        rows = [
            {
                "time": f"{stamp}:00:00+05:30",
                "precipitation_mm": v["rain_mm"],
                "temperature_2m_c": v["temp_c"],
                "city": city,
                "lat": lat,
                "lon": lon,
            }
            for stamp, v in sorted(hours.items())
        ]
        out[city] = append_csv(path, WEATHER_COLUMNS, rows)
    return out


# ---------------------------------------------------------------- traffic corridors (D9)
def load_corridors(path: str | Path | None = None) -> dict[str, list[dict[str, Any]]]:
    p = Path(path or get_settings().TRAFFIC_CORRIDORS_FILE)
    p = p if p.is_absolute() else ROOT / p
    data: dict[str, list[dict[str, Any]]] = json.loads(p.read_text(encoding="utf-8"))["cities"]
    return data


async def traffic_poll_job(ctx: dict[str, Any]) -> dict[str, Any]:
    if not provider_enabled():
        log.info("traffic_poll_skipped", extra={"reason": "no TRAFFIC_PROVIDER / TRAFFIC_API_KEY"})
        return {"skipped": "no traffic provider key"}
    now = _now(ctx).replace(second=0, microsecond=0)
    corridors = load_corridors(ctx.get("corridors_file"))
    sem = asyncio.Semaphore(TRAFFIC_CONCURRENCY)
    http: httpx.AsyncClient | None = ctx.get("http")
    own = http is None
    client = http or httpx.AsyncClient(timeout=10)

    async def one(city: str, c: dict[str, Any]) -> dict[str, Any] | None:
        (a_lat, a_lon), (b_lat, b_lon) = c["from"], c["to"]
        q = RoadQuery(city, "cab", a_lat, a_lon, b_lat, b_lon, now, 0.0, False)
        async with sem:
            got = await corridor_route(client, q)
        if got is None:
            return None
        return {
            "timestamp": now.isoformat(timespec="seconds"),
            "corridor_id": c["id"],
            "api_eta_min": got[0],
            "distance_km": got[1],
        }

    try:
        written: dict[str, int] = {}
        for city, items in corridors.items():
            rows = [r for r in await asyncio.gather(*(one(city, c) for c in items)) if r is not None]
            path = _raw_dir(ctx) / "traffic" / f"traffic_{city}_{now.date().isoformat()}.csv"
            written[city] = append_csv(path, TRAFFIC_COLUMNS, rows)
        return written
    finally:
        if own:
            await client.aclose()


# ---------------------------------------------------------------- live buses (D8)
async def live_bus_poll_job(ctx: dict[str, Any]) -> dict[str, Any]:
    feeds = ctx.get("gtfs_rt_feeds")
    if feeds is None:
        feeds = gtfs_rt.parse_config(get_settings().GTFS_RT_FEEDS)
    if not feeds:
        return {"skipped": "no GTFS_RT_FEEDS"}
    http: httpx.AsyncClient | None = ctx.get("http")
    own = http is None
    client = http or httpx.AsyncClient(timeout=10)
    cache = _cache(ctx)
    now = _now(ctx)
    out: dict[str, Any] = {}
    try:
        for feed in feeds:
            stats = {"vehicles": 0, "delays": 0}
            try:
                if feed.vehicle_positions_url:
                    data = await gtfs_rt.fetch(client, feed.vehicle_positions_url, feed.headers)
                    rows = [
                        {
                            "timestamp": v.timestamp.isoformat(timespec="seconds"),
                            "vehicle_id": v.vehicle_id,
                            "route_id": v.route_id or "",
                            "trip_id": v.trip_id or "",
                            "lat": v.lat,
                            "lon": v.lon,
                        }
                        for v in gtfs_rt.parse_vehicle_positions(data, feed.prefix)
                    ]
                    path = _raw_dir(ctx) / "live_bus" / f"live_bus_{feed.operator.lower()}_{now.date()}.csv"
                    stats["vehicles"] = append_csv(path, LIVE_BUS_COLUMNS, rows)
                if feed.trip_updates_url:
                    data = await gtfs_rt.fetch(client, feed.trip_updates_url, feed.headers)
                    delays = gtfs_rt.parse_trip_updates(data, feed.prefix)
                    values = {
                        live_key(d.trip_id): {
                            "delay_min": d.delay_min,
                            "updated_at": now.isoformat(timespec="seconds"),
                        }
                        for d in delays
                    }
                    if values:
                        await cache.set_many(values, get_settings().LIVE_DELAY_TTL_S)
                    stats["delays"] = len(values)
            except Exception as exc:  # one operator failing does not stop the others
                log.warning(
                    "live_bus_poll_failed", extra={"operator": feed.operator, "error": type(exc).__name__}
                )
                stats["error"] = type(exc).__name__  # type: ignore[assignment]
            out[feed.operator] = stats
        return out
    finally:
        if own:
            await client.aclose()


# ---------------------------------------------------------------- monitoring (Agent 9)
async def monitoring_sweep_job(ctx: dict[str, Any]) -> dict[str, int]:
    async with _session_factory(ctx)() as session:
        result = await monitoring.sweep(session, _cache(ctx), _now(ctx))
    # committed (session scope closed): now the pushes
    push: PushClient = ctx.get("push") or get_push_client()
    sent = await monitoring.deliver(result.notifications, push) if result.notifications else 0
    return {"alerts": len(result.output.alerts), "pushed": sent}


# ---------------------------------------------------------------- nightly export (§10.5)
async def nightly_export_job(ctx: dict[str, Any]) -> dict[str, Any]:
    from scripts import export_feedback as ef

    day = _now(ctx).date() - timedelta(days=1)
    raw = _raw_dir(ctx)
    connect = ctx.get("db_connect")
    if connect is None:
        from app.data.db import get_engine

        def connect() -> Any:
            return get_engine().connect()

    async with connect() as conn:
        result = await ef.export_day(conn, day, raw / "crowd_feedback", raw / "app_usage")
    remote = get_settings().RCLONE_REMOTE
    uploads = {}
    for name, drive_dir in (("crowd_feedback", ef.DRIVE_DIR), ("route_choices", ef.CHOICES_DRIVE_DIR)):
        uploader = ctx.get("rclone_copy", ef.rclone_copy)
        uploads[name] = await asyncio.to_thread(uploader, Path(result[name]["path"]), remote, drive_dir)
    result["upload"] = uploads
    log.info("nightly_export", extra={"day": day.isoformat(), "uploads": uploads})
    return result


# ---------------------------------------------------------------- cache warm-up (§11 step 7)
WARM_SQL: Final = """
SELECT h.route_id, h.stop_id, h.hour, h.median_gap_min, s.city, r.bus_type
FROM headways h
JOIN routes r ON r.route_id = h.route_id AND r.mode = 'bus'
JOIN stops s ON s.stop_id = h.stop_id
WHERE h.day_type = :day_type AND h.hour >= :first_hour
ORDER BY h.route_id, h.stop_id, h.hour
"""


def _until_end_of_hour(day: date, hour: int, now: datetime) -> int:
    end = datetime(day.year, day.month, day.day, hour, tzinfo=IST) + timedelta(hours=1)
    return max(60, int((end - now).total_seconds()))


async def warm_rows(ctx: Mapping[str, Any], day_type: str) -> list[dict[str, Any]]:
    if "warm_rows" in ctx:
        rows: list[dict[str, Any]] = ctx["warm_rows"]
        return rows
    from sqlalchemy import text

    async with _session_factory(ctx)() as session:
        result = await session.execute(text(WARM_SQL), {"day_type": day_type, "first_hour": WARM_HOURS.start})
        return [dict(m) for m in result.mappings()]


async def cache_warmup_job(ctx: dict[str, Any]) -> dict[str, Any]:
    settings = get_settings()
    now = _now(ctx)
    day = now.date()
    models: ModelClient = ctx.get("models") or get_model_client()
    cache = _cache(ctx)
    todo = [m for m in ("crowd", "safety") if not settings.use_stub(m)]  # type: ignore[arg-type]
    out: dict[str, Any] = {
        m: "skipped: stub (scoring does not cache stub answers)" for m in ("crowd", "safety")
    }
    if not todo:
        return out
    calendar = await (ctx.get("reference") or get_reference_data()).calendar()
    midday = datetime(day.year, day.month, day.day, 12, tzinfo=IST)
    rows = await warm_rows(ctx, calendar.day_type(midday, "pune"))
    rows = [r for r in rows if r["hour"] in WARM_HOURS and r["hour"] > now.hour]
    weather = await (ctx.get("weather") or weather_for)(
        [(r["city"], datetime(day.year, day.month, day.day, r["hour"], 30, tzinfo=IST)) for r in rows], cache
    )

    def when(r: Mapping[str, Any]) -> datetime:
        return datetime(day.year, day.month, day.day, int(r["hour"]), 30, tzinfo=IST)

    def weather_at(r: Mapping[str, Any]) -> dict[str, float]:
        from app.clients.weather_client import default_result, hour_key

        return weather.get(hour_key(r["city"], when(r)), default_result()).weather

    batches: dict[str, list[tuple[str, int, dict[str, Any]]]] = {"crowd": [], "safety": []}
    seen_stops: set[tuple[str, int]] = set()
    for r in rows:
        t = when(r)
        dtype = calendar.day_type(t, r["city"])
        if "crowd" in todo:
            item = CrowdInput(
                city=r["city"],
                route_id=r["route_id"],
                trip_id=f"{r['route_id']}_warm",  # route-level warm-up: the cache key has no trip
                stop_id=r["stop_id"],
                stop_sequence=0,
                stops_total=1,
                departure_time=t,
                prev_bus_gap_min=float(r["median_gap_min"] or 15.0),
                next_bus_gap_min=float(r["median_gap_min"] or 15.0),
                live_delay_min=0.0,
                bus_type=r.get("bus_type") or "standard",
                weather=weather_at(r),
                is_holiday=calendar.is_holiday(t, r["city"]),
                event_flag=calendar.event_flag(t, r["city"]),
            )
            key = crowd_key(r["route_id"], r["stop_id"], int(r["hour"]), dtype)
            batches["crowd"].append((key, int(r["hour"]), item.model_dump(mode="json")))
        if "safety" in todo and (r["stop_id"], r["hour"]) not in seen_stops:
            seen_stops.add((r["stop_id"], r["hour"]))
            s_item = SafetyInput(
                city=r["city"], entity_type="stop", entity_id=r["stop_id"], polyline=None, time=t
            )
            batches["safety"].append(
                (safety_key(r["stop_id"], int(r["hour"])), int(r["hour"]), s_item.model_dump(mode="json"))
            )
    for model in todo:
        entries = batches[model]
        cached = 0
        for start in range(0, len(entries), WARM_BATCH):
            chunk = entries[start : start + WARM_BATCH]
            result = await models.predict(model, [e[2] for e in chunk], "warmup")  # type: ignore[arg-type]
            if result.used_stub:  # the real model was down: do not cache stub answers
                continue
            by_hour: dict[int, dict[str, Any]] = {}
            for (key, hour, _), answer in zip(chunk, result.items, strict=True):
                by_hour.setdefault(hour, {})[key] = answer
            for hour, values in by_hour.items():
                await cache.set_many(values, _until_end_of_hour(day, hour, now))
                cached += len(values)
        out[model] = {"items": len(entries), "cached": cached}
    return out


# ---------------------------------------------------------------- retention (§13)
async def retention_job(ctx: dict[str, Any]) -> dict[str, int]:
    fn = ctx.get("run_retention", run_retention)
    counts: dict[str, int] = await fn()
    return counts


async def purge_voice_media_job(ctx: dict[str, Any]) -> int:
    """Delete voice uploads and spoken replies older than MEDIA_URL_TTL_S (24 h)."""
    return await asyncio.to_thread(purge_voice_media)
