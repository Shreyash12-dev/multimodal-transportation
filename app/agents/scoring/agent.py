"""Scoring agent (Agent 5). Doc 2 §5 Agent 5, Backend Guide §9 Agent 5, §10.2 (inputs), §10.3 (aggregate.py).

run(ScoringInput) -> ScoringOutput {"scored": [ScoredJourney], "warnings", "night_mode"}

Context (gathered concurrently): holidays_events (is_holiday, event_flag, day type), headways (prev/next bus
gap), routes.bus_type, weather per city and hour (weather_client), live delay per trip from Redis
(live:{trip}, else 0) and the traffic ETA per road leg (traffic_client).

Model inputs (§10.2), each built through the contract's Pydantic input model:
  crowd   bus leg boarding stop: city, route, trip, stop, stop_sequence, stops_total, departure_time,
          prev/next bus gap, live_delay_min, bus_type, weather, is_holiday, event_flag.
          Metro / train legs: rule table by mode and hour band (O6), version crowd-v0.1.0-mode-rules, always
          crowd_is_estimate.
  delay   every transit leg: mode, route, trip, from/to stop, scheduled departure and minutes, the journey's
          slack_min (aggregate.slack_min), weather, is_holiday.
  eta     every auto / cab leg: vehicle, origin, destination, departure, distance_km, api_eta_min, weather,
          is_holiday.
  fare    every paid leg incl. the last mile: city, mode, distance_km, time, from/to stop (transit), wait_min
          (the first/last-mile pickup wait for auto/cab).
  safety  each boarding and alighting stop (entity_type stop, at that leg's time) and each walk / road leg
          (entity_type route with its polyline).
ONE batch call per model (identical items are sent once), all five concurrently. crowd and safety answers from
a real model are cached per segment and hour (crowd:{route}:{stop}:{hour}:{daytype}, safety:{entity}:{hour});
cache hits are left out of the batch. Stub answers are not cached (the local stub is faster than Redis, and a
cached stub answer would hide a model switched on later).

Never drops a journey: ModelClient falls back to the stub on any model error, and if a batch still cannot be
used (unexpected error, wrong length) every affected leg gets a conservative default and the matching
estimate warning. Night mode: the ui override, else after sunset in the city of the first departure.

Orchestrator fork (Backend Guide §8 steps 4-5): score_transit() runs beside the Last-mile agent and sends the
crowd and delay batches for the planner's transit legs (one call each). run() then gets them through
ScoringDeps.prefetch: an item identical to a prefetched one (same leg, time, weather, slack) takes that answer
and is not sent again; only items that changed after the last mile (a new auto variant's slack, for example)
go into run()'s own crowd / delay batches with fare, eta and safety.
"""

from __future__ import annotations

import asyncio
import hashlib
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Final

import orjson
from pydantic import BaseModel

from app.agents.last_mile.walking import endpoint_point, leg_line, walk_distance_m
from app.agents.scoring import aggregate
from app.clients.model_client import ModelClient, ModelResult, get_model_client
from app.clients.traffic_client import RoadEta, RoadQuery, TrafficBatch, fallback_eta_min, road_etas
from app.clients.weather_client import WeatherResult, default_result, hour_key, weather_for
from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.data.cache import Cache, crowd_key, get_cache, live_key, safety_key
from app.data.headways import HeadwayTable
from app.data.holidays import HolidayCalendar
from app.data.reference import ReferenceData, get_reference_data
from app.schemas.agents import ScoringInput, ScoringOutput
from app.schemas.common import TRANSIT_MODES
from app.schemas.journey import Journey, Leg, MileSegment
from app.schemas.models import CrowdInput, DelayInput, EtaInput, FareInput, SafetyInput
from app.schemas.scoring import ScoredJourney
from app.stubs._common import hour_band
from app.utils.sunset import night_mode_active
from app.utils.time import add_minutes, local_hour, minutes_between

log = get_logger(__name__)

MODELS: Final = ("crowd", "delay", "eta", "fare", "safety")
CACHED_MODELS: Final = frozenset({"crowd", "safety"})
ROAD_MODES: Final = frozenset({"auto", "cab"})
DEFAULT_GAP_MIN: Final = 15.0  # prev/next bus gap when the headways table has nothing for the route
DEFAULT_BUS_TYPE: Final = "standard"
RAIL_CROWD_VERSION: Final = "crowd-v0.1.0-mode-rules"
LOW_MAX: Final = 0.45  # crowd_score thresholds, the same as the crowd stub (load 45 % / 80 %)
MEDIUM_MAX: Final = 0.80

# O6: metro / train crowd by mode x hour band -> (crowd_score, seat_chance). Mumbai suburban trains override.
RAIL_CROWD: Final[dict[str, dict[str, tuple[float, float]]]] = {
    "metro": {"peak": (0.65, 0.25), "shoulder": (0.50, 0.45), "offpeak": (0.30, 0.75), "night": (0.15, 0.90)},
    "train": {"peak": (0.85, 0.08), "shoulder": (0.65, 0.25), "offpeak": (0.45, 0.50), "night": (0.25, 0.80)},
}
RAIL_CROWD_CITY: Final[dict[tuple[str, str], dict[str, tuple[float, float]]]] = {
    ("mumbai", "train"): {
        "peak": (0.97, 0.02),
        "shoulder": (0.85, 0.08),
        "offpeak": (0.60, 0.30),
        "night": (0.30, 0.70),
    },
}

# Last net when a batch cannot be used at all (ModelClient already falls back to the stub).
DEFAULT_WARNING: Final = {
    "crowd": "crowd_is_estimate",
    "delay": "delay_is_estimate",
    "eta": "traffic_unavailable",
    "fare": "fare_is_estimate",
    "safety": "safety_is_estimate",
}
DEFAULT_DELAY: Final = (3.0, 10.0, 0.5)  # p50, p90, p_on_time
DEFAULT_CROWD: Final = ("Medium", 0.5, 0.5)  # level, score, seat_chance
DEFAULT_SAFETY: Final = 0.5
ETA_P90_RATIO: Final = 1.4


def default_version(model: str) -> str:
    return f"{model}-v0-default"


def crowd_level(score: float) -> str:
    return "Low" if score < LOW_MAX else "Medium" if score < MEDIUM_MAX else "High"


def rail_crowd(city: str, mode: str, when: datetime, is_holiday: bool) -> tuple[str, float, float]:
    """O6 rule for metro / train legs: (crowd_level, crowd_score, seat_chance)."""
    table = RAIL_CROWD_CITY.get((city, mode), RAIL_CROWD.get(mode, RAIL_CROWD["metro"]))
    score, seat = table[hour_band(city, when, is_holiday)]
    return crowd_level(score), score, seat


def generic_fare(mode: str, distance_km: float) -> float:
    """Conservative fare when even the fare stub failed (never 0 for a paid leg)."""
    if mode in ROAD_MODES:
        return float(round(30.0 + 20.0 * max(0.0, distance_km - 1.5)))
    return float(round(10.0 + 2.0 * max(0.0, distance_km - 5.0)))


def line_entity(points: Sequence[tuple[float, float]]) -> str:
    """Stable cache entity for a walk / road segment: hash of its path rounded to 4 decimals."""
    raw = ";".join(f"{lat:.4f},{lon:.4f}" for lat, lon in points)
    return "line:" + hashlib.sha1(raw.encode(), usedforsecurity=False).hexdigest()[:16]


# ---------------------------------------------------------------- batches
@dataclass
class ModelBatch:
    """Items for one model. Identical items are sent once; cache keys only for crowd / safety."""

    model: str
    items: list[dict[str, Any]] = field(default_factory=list)
    cache_keys: dict[int, str] = field(default_factory=dict)
    answers: list[dict[str, Any] | None] = field(default_factory=list)
    from_stub: list[bool] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    _index: dict[bytes, int] = field(default_factory=dict)

    def add(self, item: BaseModel, cache_key: str | None = None) -> int:
        data = item.model_dump(mode="json")
        key = orjson.dumps(data, option=orjson.OPT_SORT_KEYS)
        if key not in self._index:
            self._index[key] = len(self.items)
            self.items.append(data)
            if cache_key is not None:
                self.cache_keys[len(self.items) - 1] = cache_key
        return self._index[key]

    def item_keys(self) -> list[bytes]:
        """Key of each item, by position."""
        keys: list[bytes] = [b""] * len(self.items)
        for key, k in self._index.items():
            keys[k] = key
        return keys

    def answer(self, k: int | None) -> dict[str, Any] | None:
        if k is None or k >= len(self.answers):
            return None
        return self.answers[k]


@dataclass
class ScoringDeps:
    models: ModelClient | None = None
    reference: ReferenceData | None = None
    cache: Cache | None = None
    weather: Any = (
        None  # async (pairs, cache) -> {hour_key: WeatherResult}; default weather_client.weather_for
    )
    traffic: Any = None  # async (queries, cache) -> TrafficBatch; default traffic_client.road_etas
    request_id: str | None = None
    use_cache: bool = True  # False: no Redis at all (tests, fixed demo data)
    prefetch: TransitPrefetch | None = None  # crowd / delay answers from score_transit (orchestrator fork)

    def resolved(self) -> tuple[ModelClient, ReferenceData, Cache | None]:
        return (
            self.models or get_model_client(),
            self.reference or get_reference_data(),
            (self.cache if self.cache is not None else get_cache()) if self.use_cache else None,
        )


@dataclass
class TransitPrefetch:
    """crowd / delay answers keyed by the exact item sent (orjson, sorted keys), plus the batch warnings."""

    answers: dict[str, dict[bytes, tuple[dict[str, Any], bool]]] = field(default_factory=dict)
    warnings: dict[str, list[str]] = field(default_factory=dict)

    def get(self, model: str, key: bytes) -> tuple[dict[str, Any], bool] | None:
        return self.answers.get(model, {}).get(key)


@dataclass
class Context:
    calendar: HolidayCalendar
    headways: HeadwayTable
    bus_types: dict[str, str | None]
    weather: dict[tuple[str, str], WeatherResult]
    live: dict[str, float]
    api_eta: dict[tuple[int, int], float]  # (journey, leg) -> traffic minutes

    def weather_at(self, city: str, when: datetime) -> dict[str, float]:
        return self.weather.get(hour_key(city, when), default_result()).weather


# ---------------------------------------------------------------- journey helpers
def mile_wait(segment: MileSegment | None, p90: bool = False) -> float:
    if segment is None or segment.mode not in ROAD_MODES:
        return 0.0
    if p90 and segment.wait_p90_min is not None:
        return float(segment.wait_p90_min)
    return float(segment.wait_p50_min)


def last_mile_of(journey: Journey) -> MileSegment | None:
    return journey.last_mile if len(journey.legs) > 1 else None


def pickup_wait(journey: Journey, leg_index: int) -> float:
    """Pickup wait of an auto/cab leg that is the journey's first or last mile (0 otherwise)."""
    if leg_index == 0:
        return mile_wait(journey.first_mile)
    if leg_index == len(journey.legs) - 1:
        return mile_wait(last_mile_of(journey))
    return 0.0


def scheduled_arrival(journey: Journey) -> datetime:
    """Last leg's arrival plus the last-mile pickup wait (the slack rule, §10.3)."""
    return add_minutes(journey.legs[-1].arrive, mile_wait(last_mile_of(journey)))


def waits(journey: Journey) -> tuple[float, float]:
    gaps = aggregate.scheduled_gaps_min([(leg.depart, leg.arrive) for leg in journey.legs])
    first, last = journey.first_mile, last_mile_of(journey)
    return (
        gaps + mile_wait(first) + mile_wait(last),
        gaps + mile_wait(first, p90=True) + mile_wait(last, p90=True),
    )


# ---------------------------------------------------------------- context
async def _guard(what: str, coro: Any, empty: Any) -> Any:
    try:
        return await coro
    except Exception as exc:  # context data is optional: empty, never fail
        log.warning("scoring_context_failed", extra={"what": what, "error": type(exc).__name__})
        return empty


async def _value(value: Any) -> Any:
    return value


def _fallback_eta(q: RoadQuery) -> RoadEta:
    return RoadEta(fallback_eta_min(q.vehicle, q.city, q.distance_km, q.depart, q.is_holiday), "fallback")


async def gather_context(
    journeys: list[Journey],
    reference: ReferenceData,
    cache: Cache | None,
    weather_fn: Any,
    traffic_fn: Any,
    road: bool = True,
) -> tuple[Context, list[str]]:
    """Context for the model inputs. road=False skips the traffic ETAs (transit-only scoring)."""
    calendar: HolidayCalendar = await _guard("holidays", reference.calendar(), HolidayCalendar())
    bus_legs = [leg for j in journeys for leg in j.legs if leg.mode == "bus"]
    bus_routes = sorted({leg.route_id for leg in bus_legs if leg.route_id})
    trips = sorted({leg.trip_id for leg in bus_legs if leg.trip_id})
    pairs = [(j.city, leg.depart) for j in journeys for leg in j.legs if leg.mode != "walk"]

    road_refs: list[tuple[int, int]] = []
    queries: list[RoadQuery] = []
    for ji, j in enumerate(journeys):
        for li, leg in enumerate(j.legs):
            a, b = endpoint_point(leg.from_), endpoint_point(leg.to)
            if not road or leg.mode not in ROAD_MODES or a is None or b is None:
                continue
            road_refs.append((ji, li))
            is_holiday = calendar.is_holiday(leg.depart, j.city)
            queries.append(
                RoadQuery(
                    j.city, leg.mode, a[0], a[1], b[0], b[1], leg.depart, leg.distance_m / 1000, is_holiday
                )
            )

    async def live() -> list[Any]:
        return await cache.get_many([live_key(t) for t in trips]) if cache is not None and trips else []

    headways, bus_types, weather, live_raw, traffic = await asyncio.gather(
        _guard("headways", reference.headways(bus_routes), HeadwayTable([])),
        _guard("bus_types", reference.bus_types(bus_routes), {}),
        _guard("weather", weather_fn(pairs, cache), {}) if pairs else _value({}),
        _guard("live", live(), []),
        _guard("traffic", traffic_fn(queries, cache), None) if queries else _value(TrafficBatch([])),
    )
    if not isinstance(traffic, TrafficBatch) or len(traffic.results) != len(queries):
        traffic = TrafficBatch([_fallback_eta(q) for q in queries], ["traffic_unavailable"])
    live_delay = {
        t: float(v.get("delay_min") or 0.0)
        for t, v in zip(trips, live_raw, strict=False)
        if isinstance(v, dict)
    }
    ctx = Context(
        calendar=calendar,
        headways=headways,
        bus_types=bus_types,
        weather=weather,
        live=live_delay,
        api_eta={ref: r.api_eta_min for ref, r in zip(road_refs, traffic.results, strict=True)},
    )
    return ctx, list(traffic.warnings)


# ---------------------------------------------------------------- item builders
def _try(model: str, build: Any) -> BaseModel | None:
    try:
        item: BaseModel = build()
    except Exception as exc:  # a leg the contract cannot express (missing stop id ...): default for that leg
        log.warning("model_input_skipped", extra={"model": model, "error": type(exc).__name__})
        return None
    return item


def crowd_item(ctx: Context, j: Journey, leg: Leg) -> tuple[BaseModel | None, str | None]:
    dtype = ctx.calendar.day_type(leg.depart, j.city)
    gaps = ctx.headways.gaps(leg.route_id or "", leg.from_.stop_id or "", leg.depart, dtype)
    stops_total = leg.stops_total or max(2, len(leg.intermediate_stops or []) + 2)
    item = _try(
        "crowd",
        lambda: CrowdInput(
            city=j.city,
            route_id=leg.route_id,
            trip_id=leg.trip_id,
            stop_id=leg.from_.stop_id,
            stop_sequence=leg.stop_sequence if leg.stop_sequence is not None else 0,
            stops_total=stops_total,
            departure_time=leg.depart,
            prev_bus_gap_min=gaps.prev_gap_min if gaps.prev_gap_min is not None else DEFAULT_GAP_MIN,
            next_bus_gap_min=gaps.next_gap_min if gaps.next_gap_min is not None else DEFAULT_GAP_MIN,
            live_delay_min=ctx.live.get(leg.trip_id or "", 0.0),
            bus_type=ctx.bus_types.get(leg.route_id or "") or DEFAULT_BUS_TYPE,
            weather=ctx.weather_at(j.city, leg.depart),
            is_holiday=ctx.calendar.is_holiday(leg.depart, j.city),
            event_flag=ctx.calendar.event_flag(leg.depart, j.city),
        ),
    )
    key = None
    if leg.route_id and leg.from_.stop_id:
        key = crowd_key(leg.route_id, leg.from_.stop_id, local_hour(leg.depart), dtype)
    return item, key


def delay_item(ctx: Context, j: Journey, leg: Leg, slack: float) -> BaseModel | None:
    return _try(
        "delay",
        lambda: DelayInput(
            city=j.city,
            mode=leg.mode,
            route_id=leg.route_id,
            trip_id=leg.trip_id,
            from_stop_id=leg.from_.stop_id,
            to_stop_id=leg.to.stop_id,
            scheduled_departure=leg.depart,
            scheduled_travel_min=round(minutes_between(leg.depart, leg.arrive), 1),
            slack_min=round(slack, 1),
            weather=ctx.weather_at(j.city, leg.depart),
            is_holiday=ctx.calendar.is_holiday(leg.depart, j.city),
        ),
    )


def eta_item(ctx: Context, j: Journey, leg: Leg, api_eta: float) -> BaseModel | None:
    a, b = endpoint_point(leg.from_), endpoint_point(leg.to)
    if a is None or b is None:
        return None
    return _try(
        "eta",
        lambda: EtaInput(
            city=j.city,
            vehicle=leg.mode,
            origin={"lat": a[0], "lon": a[1]},
            destination={"lat": b[0], "lon": b[1]},
            departure_time=leg.depart,
            distance_km=round(leg.distance_m / 1000, 3),
            api_eta_min=round(api_eta, 1),
            weather=ctx.weather_at(j.city, leg.depart),
            is_holiday=ctx.calendar.is_holiday(leg.depart, j.city),
        ),
    )


def fare_item(j: Journey, li: int, leg: Leg) -> BaseModel | None:
    transit = leg.mode in TRANSIT_MODES
    return _try(
        "fare",
        lambda: FareInput(
            city=j.city,
            mode=leg.mode,
            distance_km=round(leg.distance_m / 1000, 3),
            time=leg.depart,
            from_stop_id=leg.from_.stop_id if transit else None,
            to_stop_id=leg.to.stop_id if transit else None,
            wait_min=None if transit else round(pickup_wait(j, li), 1),
        ),
    )


def safety_item(
    city: str, when: datetime, stop_id: str | None = None, line: list[tuple[float, float]] | None = None
) -> tuple[BaseModel | None, str]:
    if stop_id is not None:
        entity = stop_id
        item = _try(
            "safety",
            lambda: SafetyInput(city=city, entity_type="stop", entity_id=stop_id, polyline=None, time=when),
        )
    else:
        pts = line or []
        entity = line_entity(pts)
        item = _try(
            "safety",
            lambda: SafetyInput(
                city=city,
                entity_type="route",
                entity_id=None,
                polyline=[{"lat": round(a, 5), "lon": round(b, 5)} for a, b in pts],
                time=when,
            ),
        )
    return item, safety_key(entity, local_hour(when))


# ---------------------------------------------------------------- model calls and cache
async def resolve_batches(
    batches: dict[str, ModelBatch],
    models: ModelClient,
    cache: Cache | None,
    settings: Settings,
    request_id: str | None,
    prefetch: TransitPrefetch | None = None,
) -> None:
    """Fill batch.answers: prefetched answers (orchestrator fork), cache hits (crowd / safety, real model
    only), then ONE call per model for the rest."""
    sends: dict[str, list[int]] = {}
    for name, batch in batches.items():
        batch.answers = [None] * len(batch.items)
        batch.from_stub = [False] * len(batch.items)
        todo = list(range(len(batch.items)))
        if prefetch is not None and name in prefetch.answers:
            used = False
            for k, item_key in enumerate(batch.item_keys()):
                hit = prefetch.get(name, item_key)
                if hit is not None:
                    batch.answers[k], batch.from_stub[k] = hit
                    todo.remove(k)
                    used = True
            if used:
                batch.warnings.extend(prefetch.warnings.get(name, []))
        if name in CACHED_MODELS and cache is not None and todo and not settings.use_stub(name):  # type: ignore[arg-type]
            keys = [batch.cache_keys.get(k) for k in todo]
            hits = await cache.get_many([k or "" for k in keys])
            for k, key, hit in zip(list(todo), keys, hits, strict=True):
                if key and isinstance(hit, dict) and hit.get("model_version"):
                    batch.answers[k] = hit
                    todo.remove(k)
        if todo:
            sends[name] = todo

    async def call(name: str, idx: list[int]) -> tuple[str, list[int], ModelResult | None]:
        try:
            return name, idx, await models.predict(name, [batches[name].items[k] for k in idx], request_id)  # type: ignore[arg-type]
        except Exception as exc:  # ModelClient never raises for model errors; this guards programming errors
            log.warning("model_call_failed", extra={"model": name, "error": type(exc).__name__})
            return name, idx, None

    for name, idx, result in await asyncio.gather(*(call(n, i) for n, i in sends.items())):
        batch = batches[name]
        if result is None or len(result.items) != len(idx):
            batch.warnings.append(DEFAULT_WARNING[name])
            continue
        batch.warnings.extend(result.warnings)
        fresh: dict[str, Any] = {}
        for k, out in zip(idx, result.items, strict=True):
            batch.answers[k] = out
            batch.from_stub[k] = result.used_stub
            if name in CACHED_MODELS and not result.used_stub and k in batch.cache_keys:
                fresh[batch.cache_keys[k]] = out
        if cache is not None and fresh:
            from app.data.cache import TTL

            await cache.set_many(fresh, TTL[name])


# ---------------------------------------------------------------- agent
@dataclass
class _JourneyRefs:
    crowd: dict[int, int] = field(default_factory=dict)  # leg index -> batch index
    delay: dict[int, int] = field(default_factory=dict)
    eta: dict[int, int] = field(default_factory=dict)
    fare: dict[int, int] = field(default_factory=dict)
    rail: dict[int, tuple[str, float, float]] = field(default_factory=dict)
    safety: list[int] = field(default_factory=list)


TRANSIT_MODELS: Final = ("crowd", "delay")


async def score_transit(inp: ScoringInput, deps: ScoringDeps | None = None) -> TransitPrefetch:
    """Fork branch (B): crowd and delay for every bus / metro / train leg of the planner's journeys, ONE batch
    per model. The answers reach run() through ScoringDeps.prefetch."""
    d = deps or ScoringDeps()
    models, reference, cache = d.resolved()
    settings = get_settings()
    journeys = [j for j in inp.journeys if any(leg.mode in TRANSIT_MODES for leg in j.legs)]
    if not journeys:
        return TransitPrefetch()
    ctx, _ = await gather_context(
        journeys, reference, cache, d.weather or weather_for, d.traffic or road_etas, road=False
    )
    batches = {m: ModelBatch(m) for m in MODELS}
    for ji, j in enumerate(journeys):
        _build_items(ctx, ji, j, batches, inp.constraints.arrive_by, settings)
    transit = {m: batches[m] for m in TRANSIT_MODELS}
    await resolve_batches(transit, models, cache, settings, d.request_id)
    out = TransitPrefetch()
    for name, batch in transit.items():
        out.answers[name] = {
            key: (ans, stub)
            for key, ans, stub in zip(batch.item_keys(), batch.answers, batch.from_stub, strict=True)
            if ans is not None
        }
        out.warnings[name] = list(batch.warnings)
    return out


async def run(inp: ScoringInput, deps: ScoringDeps | None = None) -> ScoringOutput:
    d = deps or ScoringDeps()
    models, reference, cache = d.resolved()
    settings = get_settings()
    journeys = list(inp.journeys)
    if not journeys:
        return ScoringOutput(scored=[], night_mode=bool(inp.night_mode))

    ctx, warnings = await gather_context(
        journeys, reference, cache, d.weather or weather_for, d.traffic or road_etas
    )
    arrive_by = inp.constraints.arrive_by
    batches = {m: ModelBatch(m) for m in MODELS}
    refs = [_build_items(ctx, ji, j, batches, arrive_by, settings) for ji, j in enumerate(journeys)]

    await resolve_batches(batches, models, cache, settings, d.request_id, d.prefetch)
    for batch in batches.values():
        warnings.extend(batch.warnings)
    if any(r.rail for r in refs):
        warnings.append("crowd_is_estimate")

    scored = []
    for j, r in zip(journeys, refs, strict=True):
        metrics, versions, extra = _score_journey(ctx, j, r, batches, arrive_by, settings)
        warnings.extend(extra)
        scored.append(
            ScoredJourney.model_validate(
                {"journey_id": j.journey_id, "metrics": metrics, "model_versions": versions}
            )
        )

    first = min(journeys, key=lambda j: j.legs[0].depart)
    night = night_mode_active(first.city, first.legs[0].depart, inp.night_mode)
    return ScoringOutput(scored=scored, warnings=list(dict.fromkeys(warnings)), night_mode=night)


def _build_items(
    ctx: Context,
    ji: int,
    j: Journey,
    batches: dict[str, ModelBatch],
    arrive_by: datetime | None,
    settings: Settings,
) -> _JourneyRefs:
    refs = _JourneyRefs()
    slack = aggregate.slack_min(arrive_by, scheduled_arrival(j), settings.DEFAULT_SLACK_MIN)
    for li, leg in enumerate(j.legs):
        if leg.mode in TRANSIT_MODES:
            if leg.mode == "bus":
                item, key = crowd_item(ctx, j, leg)
                if item is not None:
                    refs.crowd[li] = batches["crowd"].add(item, key)
            else:
                refs.rail[li] = rail_crowd(
                    j.city, leg.mode, leg.depart, ctx.calendar.is_holiday(leg.depart, j.city)
                )
            if (item := delay_item(ctx, j, leg, slack)) is not None:
                refs.delay[li] = batches["delay"].add(item)
            for stop, when in ((leg.from_.stop_id, leg.depart), (leg.to.stop_id, leg.arrive)):
                if stop:
                    s_item, s_key = safety_item(j.city, when, stop_id=stop)
                    if s_item is not None:
                        refs.safety.append(batches["safety"].add(s_item, s_key))
        if leg.mode in ROAD_MODES:
            api_eta = ctx.api_eta.get((ji, li))
            if (item := eta_item(ctx, j, leg, api_eta if api_eta is not None else 0.0)) is not None:
                refs.eta[li] = batches["eta"].add(item)
        if leg.mode != "walk" and (item := fare_item(j, li, leg)) is not None:
            refs.fare[li] = batches["fare"].add(item)
        if leg.mode == "walk" or leg.mode in ROAD_MODES:
            line = leg_line(leg)
            if len(line) >= 2:
                s_item, s_key = safety_item(j.city, leg.depart, line=line)
                if s_item is not None:
                    refs.safety.append(batches["safety"].add(s_item, s_key))
    return refs


def _score_journey(
    ctx: Context,
    j: Journey,
    refs: _JourneyRefs,
    batches: dict[str, ModelBatch],
    arrive_by: datetime | None,
    settings: Settings,
) -> tuple[Any, dict[str, str], list[str]]:
    warnings: list[str] = []
    versions: dict[str, str] = {}
    legs: list[aggregate.LegScore] = []
    worst: tuple[float, str] | None = None

    def version(model: str, out: dict[str, Any] | None) -> None:
        if out is not None and out.get("model_version"):
            versions[model] = str(out["model_version"])
        else:
            versions.setdefault(model, default_version(model))

    for li, leg in enumerate(j.legs):
        scheduled = max(0.0, minutes_between(leg.depart, leg.arrive))
        fare_out = batches["fare"].answer(refs.fare.get(li))
        if leg.mode != "walk":
            version("fare", fare_out)
            if fare_out is None:
                warnings.append(DEFAULT_WARNING["fare"])
        fare_inr = float(fare_out["fare_inr"]) if fare_out else generic_fare(leg.mode, leg.distance_m / 1000)
        fare_estimate = bool(fare_out["is_estimate"]) if fare_out else leg.mode != "walk"

        if leg.mode == "walk":
            distance = walk_distance_m(leg)
            minutes = aggregate.walk_minutes(distance, settings.WALK_SPEED_M_PER_MIN)
            legs.append(
                aggregate.LegScore(
                    "walk", minutes, minutes, distance_m=distance, accessibility=leg.accessibility
                )
            )
            continue

        if leg.mode in ROAD_MODES:
            out = batches["eta"].answer(refs.eta.get(li))
            version("eta", out)
            if out is not None:
                p50, p90 = float(out["eta_p50_min"]), float(out["eta_p90_min"])
            else:
                warnings.append(DEFAULT_WARNING["eta"])
                api_eta = fallback_eta_min(leg.mode, j.city, leg.distance_m / 1000, leg.depart)
                p50, p90 = api_eta, api_eta * ETA_P90_RATIO
            legs.append(
                aggregate.LegScore(
                    leg.mode,
                    p50,
                    max(p50, p90),
                    distance_m=leg.distance_m,
                    fare_inr=fare_inr,
                    fare_is_estimate=fare_estimate,
                    accessibility=leg.accessibility,
                )
            )
            continue

        # transit
        delay = batches["delay"].answer(refs.delay.get(li))
        version("delay", delay)
        if delay is not None:
            d50, d90, p_on = (
                float(delay["delay_p50_min"]),
                float(delay["delay_p90_min"]),
                float(delay["p_on_time"]),
            )
        else:
            warnings.append(DEFAULT_WARNING["delay"])
            d50, d90, p_on = DEFAULT_DELAY
        if li in refs.rail:
            level, score, seat = refs.rail[li]
            crowd_version = RAIL_CROWD_VERSION
        else:
            out = batches["crowd"].answer(refs.crowd.get(li))
            if out is not None:
                level, score, seat = (
                    str(out["crowd_level"]),
                    float(out["load_pct"]) / 100.0,
                    float(out["seat_chance"]),
                )
                crowd_version = str(out.get("model_version") or default_version("crowd"))
            else:
                warnings.append(DEFAULT_WARNING["crowd"])
                level, score, seat = DEFAULT_CROWD
                crowd_version = default_version("crowd")
        if worst is None or score > worst[0]:
            worst = (score, crowd_version)
        legs.append(
            aggregate.LegScore(
                leg.mode,
                scheduled + max(0.0, d50),
                scheduled + max(0.0, d90, d50),
                distance_m=leg.distance_m,
                fare_inr=fare_inr,
                fare_is_estimate=fare_estimate,
                p_on_time=p_on,
                crowd_level=level,
                crowd_score=score,
                seat_chance=seat,
                accessibility=leg.accessibility,
            )
        )
    if worst is not None:
        versions["crowd"] = worst[1]

    safety_scores = []
    for k in refs.safety:
        out = batches["safety"].answer(k)
        version("safety", out)
        if out is None:
            warnings.append(DEFAULT_WARNING["safety"])
            safety_scores.append(aggregate.SafetyScore(DEFAULT_SAFETY))
        else:
            safety_scores.append(
                aggregate.SafetyScore(float(out["safety_score"]), dict(out.get("factors") or {}))
            )

    w50, w90 = waits(j)
    metrics = aggregate.aggregate(
        aggregate.JourneyParts(
            legs=legs,
            waits_p50=w50,
            waits_p90=w90,
            safety=safety_scores,
            available_min=minutes_between(j.legs[0].depart, arrive_by) if arrive_by is not None else None,
            default_slack_min=settings.DEFAULT_SLACK_MIN,
        )
    )
    return metrics, versions, warnings
