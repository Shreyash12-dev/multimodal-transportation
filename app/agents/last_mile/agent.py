"""Last-mile agent (Agent 4). Doc 2 §5 Agent 4, Backend Guide §9 Agent 4, §10.2 (lastmile, fare).

run(LastMileInput) -> LastMileOutput {"journeys": [Journey + first_mile, last_mile, variants], "warnings"}

1. Walking: every walk leg is measured (OTP street distance, else straight line x detour; walking.py) and
   gets step_free / footpath_quality from osm_features near its path (accessibility.py). Metro legs are
   step-free (stations); other legs unknown.
2. Auto variants: when a first or last walk of a transit journey exceeds max_walk_m (the user's limit, else
   AUTO_VARIANT_WALK_M), a copy of the journey takes an auto for that walk. If no single end walk is too long
   but the total walk is, the longer end walk (>= MIN_AUTO_WALK_M) is replaced. Both journeys are kept, so
   the ranking can choose; the copy is "<id>_a" with variant_of = the original id, and both carry the same
   variants list (walk_first_mile / auto_first_mile and/or walk_last_mile / auto_last_mile).
   Auto leg times: last mile departs when the previous leg arrives; first mile arrives when the walk did (the
   same bus is caught). Ride minutes come from the traffic table (traffic_client.fallback_eta_min); the
   pickup wait is not in the leg times but in first_mile / last_mile.wait_p50_min (the aggregate adds it).
3. Every auto/cab first or last mile (variants, auto + metro journeys, direct auto/cab journeys) goes into
   ONE lastmile batch (pickup point, nearest_auto_stand_m from PostGIS, weather, is_holiday) and then ONE fare
   batch (distance, time, wait_min = wait_p50).
4. first_mile / last_mile describe the first and last leg when it is a walk, auto or cab leg (a single-leg
   journey has only first_mile), exactly as Doc 2 Agent 4. last_mile.is_estimate is true when the fare is an
   estimate or the wait came from the rules version.
Never fails a journey: missing DB data, weather or model answers fall back to defaults (ModelClient stubs).
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Final

from app.agents.last_mile import accessibility, walking
from app.agents.scoring.agent import generic_fare
from app.clients.model_client import ModelClient, ModelResult, get_model_client
from app.clients.traffic_client import fallback_eta_min
from app.clients.weather_client import WeatherResult, default_result, hour_key, weather_for
from app.core.config import get_settings
from app.core.logging import get_logger
from app.data.cache import Cache, get_cache
from app.data.holidays import HolidayCalendar
from app.data.reference import ReferenceData, WalkFeature, get_reference_data
from app.schemas.agents import LastMileInput, LastMileOutput
from app.schemas.common import TRANSIT_MODES
from app.schemas.journey import Journey, Leg, MileSegment
from app.schemas.models import FareInput, LastmileInput
from app.utils import cities
from app.utils.time import add_minutes, iso_ist, minutes_between

log = get_logger(__name__)

STREET_MODES: Final = frozenset({"walk", "auto", "cab"})
ROAD_MODES: Final = frozenset({"auto", "cab"})
MIN_AUTO_WALK_M: Final = 300.0  # never replace a shorter walk by an auto
MIN_RIDE_MIN: Final = 2.0
DEFAULT_STAND_M: Final = 400.0  # nearest_auto_stand_m when no stand is known nearby
VARIANT_SUFFIX: Final = "_a"
FIRST, LAST = "first", "last"
VARIANT_NAMES: Final = {
    FIRST: ("walk_first_mile", "auto_first_mile"),
    LAST: ("walk_last_mile", "auto_last_mile"),
}


@dataclass
class LastMileDeps:
    models: ModelClient | None = None
    reference: ReferenceData | None = None
    cache: Cache | None = None
    weather: Any = (
        None  # async (pairs, cache) -> {hour_key: WeatherResult}; default weather_client.weather_for
    )
    request_id: str | None = None
    use_cache: bool = True  # False: no Redis at all (tests, fixed demo data)

    def resolved(self) -> tuple[ModelClient, ReferenceData, Cache | None, Any]:
        return (
            self.models or get_model_client(),
            self.reference or get_reference_data(),
            (self.cache if self.cache is not None else get_cache()) if self.use_cache else None,
            self.weather or weather_for,
        )


@dataclass
class _RoadMile:
    """One auto/cab first or last mile waiting for its lastmile + fare answers."""

    journey_index: int
    end: str  # first / last
    leg: Leg
    point: tuple[float, float]
    city: str
    is_holiday: bool
    weather: dict[str, float] = field(default_factory=dict)
    stand_m: float = DEFAULT_STAND_M


# ---------------------------------------------------------------- variants
def end_walks(journey: Journey) -> dict[str, int]:
    """Indexes of the first / last walk legs of a journey that contains a transit leg."""
    legs = journey.legs
    if not any(leg.mode in TRANSIT_MODES for leg in legs):
        return {}
    out: dict[str, int] = {}
    if legs[0].mode == "walk":
        out[FIRST] = 0
    if len(legs) > 1 and legs[-1].mode == "walk":
        out[LAST] = len(legs) - 1
    return out


def ends_to_replace(journey: Journey, limit_m: float, distances: dict[int, float]) -> list[str]:
    walks = end_walks(journey)
    over = [end for end, i in walks.items() if distances.get(i, 0.0) > limit_m]
    if over:
        return [e for e in over if distances[walks[e]] >= MIN_AUTO_WALK_M]
    total_walk = sum(d for i, d in distances.items() if journey.legs[i].mode == "walk")
    if total_walk > limit_m and walks:
        end = max(walks, key=lambda e: distances.get(walks[e], 0.0))
        if distances.get(walks[end], 0.0) >= MIN_AUTO_WALK_M:
            return [end]
    return []


def auto_may_run(city: str, walk: Leg, stop_points: dict[str, tuple[float, float]]) -> bool:
    """Autos are not offered where they may not run (e.g. Mumbai's island city)."""
    points = (walking.endpoint_point(e, stop_points) for e in (walk.from_, walk.to))
    return cities.auto_allowed(city, *(p for p in points if p is not None))


def auto_leg(walk: Leg, end: str, distance_m: float, city: str, is_holiday: bool, prev: Leg | None) -> Leg:
    """The auto leg that replaces a first or last walk (same ends and path)."""
    if end == LAST:
        depart = prev.arrive if prev is not None else walk.depart
        ride = max(MIN_RIDE_MIN, fallback_eta_min("auto", city, distance_m / 1000, depart, is_holiday))
        arrive = add_minutes(depart, ride)
    else:
        arrive = walk.arrive
        ride = max(MIN_RIDE_MIN, fallback_eta_min("auto", city, distance_m / 1000, arrive, is_holiday))
        depart = add_minutes(arrive, -ride)
    return walk.model_copy(
        update={
            "mode": "auto",
            "depart": depart.replace(microsecond=0),
            "arrive": arrive.replace(microsecond=0),
            "distance_m": round(distance_m),
            "accessibility": None,
        }
    )


def make_variant(
    journey: Journey, ends: list[str], distances: dict[int, float], calendar: HolidayCalendar
) -> Journey:
    walks = end_walks(journey)
    legs = list(journey.legs)
    for end in ends:
        i = walks[end]
        is_holiday = calendar.is_holiday(legs[i].depart, journey.city)
        prev = legs[i - 1] if i > 0 else None
        legs[i] = auto_leg(legs[i], end, distances[i], journey.city, is_holiday, prev)
    total = minutes_between(legs[0].depart, legs[-1].arrive)
    return journey.model_copy(
        update={
            "journey_id": f"{journey.journey_id}{VARIANT_SUFFIX}",
            "legs": legs,
            "scheduled_total_min": round(max(0.0, total), 1),
            "variant_of": journey.journey_id,
        }
    )


# ---------------------------------------------------------------- mile segments
def road_ends(journey: Journey) -> list[tuple[str, Leg]]:
    legs = journey.legs
    out: list[tuple[str, Leg]] = []
    if legs[0].mode in ROAD_MODES:
        out.append((FIRST, legs[0]))
    if len(legs) > 1 and legs[-1].mode in ROAD_MODES:
        out.append((LAST, legs[-1]))
    return out


def walk_segment(leg: Leg, distance_m: float) -> MileSegment:
    return MileSegment(
        mode="walk",
        distance_m=round(distance_m),
        duration_min=walking.walk_minutes(distance_m),
        cost_inr=0,
        wait_p50_min=0,
        accessibility=leg.accessibility,
    )


def road_segment(
    leg: Leg, lastmile: dict[str, Any] | None, fare: dict[str, Any] | None, rules: bool
) -> MileSegment:
    lm = lastmile or {}
    fr = fare or {}
    return MileSegment(
        mode=leg.mode,
        distance_m=leg.distance_m,
        duration_min=round(max(0.0, minutes_between(leg.depart, leg.arrive)), 1),
        cost_inr=float(fr["fare_inr"]) if "fare_inr" in fr else generic_fare(leg.mode, leg.distance_m / 1000),
        wait_p50_min=float(lm.get("wait_p50_min", 0.0)),
        wait_p90_min=float(lm["wait_p90_min"]) if "wait_p90_min" in lm else None,
        availability_prob=float(lm["availability_prob"]) if "availability_prob" in lm else None,
        is_estimate=bool(fr.get("is_estimate", True)) or rules or not lm,
    )


# ---------------------------------------------------------------- agent
async def run(inp: LastMileInput, deps: LastMileDeps | None = None) -> LastMileOutput:
    models, reference, cache, weather_fn = (deps or LastMileDeps()).resolved()
    request_id = deps.request_id if deps else None
    settings = get_settings()
    limit_m = inp.max_walk_m if inp.max_walk_m is not None else settings.AUTO_VARIANT_WALK_M
    auto_allowed = inp.modes_allowed is None or "auto" in inp.modes_allowed

    # stop-only ends need coordinates (planner journeys always carry them)
    missing_stops = {
        ep.stop_id
        for j in inp.candidates
        for leg in j.legs
        for ep in (leg.from_, leg.to)
        if ep.stop_id and ep.lat is None
    }
    calendar, stop_points = await asyncio.gather(
        reference.calendar(), reference.stop_points(sorted(missing_stops))
    )

    # 1. walking distances, 2. variants
    journeys: list[Journey] = []
    for journey in inp.candidates:
        distances = {
            i: walking.walk_distance_m(leg, stop_points)
            for i, leg in enumerate(journey.legs)
            if leg.mode == "walk"
        }
        ends = ends_to_replace(journey, limit_m, distances) if auto_allowed else []
        walks = end_walks(journey)
        ends = [e for e in ends if auto_may_run(journey.city, journey.legs[walks[e]], stop_points)]
        if not ends:
            journeys.append(journey)
            continue
        variant = make_variant(journey, ends, distances, calendar)
        names = [n for end in (FIRST, LAST) if end in ends for n in VARIANT_NAMES[end]]
        journeys.append(journey.model_copy(update={"variants": names}))
        journeys.append(variant.model_copy(update={"variants": names}))

    # accessibility of every walk leg (one PostGIS query) and road miles (pickup points)
    walk_refs = [
        (ji, li) for ji, j in enumerate(journeys) for li, leg in enumerate(j.legs) if leg.mode == "walk"
    ]
    lines = [walking.leg_line(journeys[ji].legs[li], stop_points) for ji, li in walk_refs]
    miles: list[_RoadMile] = []
    for ji, j in enumerate(journeys):
        for end, leg in road_ends(j):
            point = walking.endpoint_point(leg.from_, stop_points)
            if point is None:
                continue
            miles.append(_RoadMile(ji, end, leg, point, j.city, calendar.is_holiday(leg.depart, j.city)))

    located = [i for i, line in enumerate(lines) if line]
    features_found, stands, weather = await asyncio.gather(
        reference.walk_features([lines[i] for i in located], accessibility.WALK_RADIUS_M),
        reference.auto_stand_distances([m.point for m in miles]),
        _weather(weather_fn, cache, [(m.city, m.leg.depart) for m in miles]),
    )
    features: dict[int, list[WalkFeature]] = dict(zip(located, features_found, strict=True))
    for m, stand_m in zip(miles, stands, strict=True):
        m.stand_m = DEFAULT_STAND_M if stand_m is None else stand_m
        m.weather = weather.get(hour_key(m.city, m.leg.depart), default_result()).weather

    # 3. ONE lastmile batch, then ONE fare batch (the fare needs the wait)
    warnings: list[str] = []
    lastmile_items, fare_items = await _price_miles(models, miles, request_id, warnings)

    # 4. assemble
    legs_access: dict[tuple[int, int], Any] = {}
    for n, (ji, li) in enumerate(walk_refs):
        legs_access[(ji, li)] = accessibility.leg_accessibility(journeys[ji].legs[li], features.get(n, []))
    by_mile = {(m.journey_index, m.end): k for k, m in enumerate(miles)}
    out: list[Journey] = []
    for ji, j in enumerate(journeys):
        legs = [
            leg.model_copy(update={"accessibility": legs_access[(ji, li)]})
            if leg.mode == "walk"
            else leg.model_copy(update={"accessibility": accessibility.leg_accessibility(leg)})
            for li, leg in enumerate(j.legs)
        ]
        segments: dict[str, MileSegment | None] = {FIRST: None, LAST: None}
        for end, li in ((FIRST, 0), (LAST, len(legs) - 1)):
            if end == LAST and len(legs) == 1:
                continue
            leg = legs[li]
            if leg.mode == "walk":
                segments[end] = walk_segment(leg, walking.walk_distance_m(leg, stop_points))
            elif leg.mode in ROAD_MODES:
                k = by_mile.get((ji, end))
                lm, rules = lastmile_items if k is not None else (None, True)
                segments[end] = road_segment(
                    leg,
                    lm[k] if lm is not None and k is not None else None,
                    fare_items[k] if k is not None and k < len(fare_items) else None,
                    rules,
                )
        out.append(
            j.model_copy(update={"legs": legs, "first_mile": segments[FIRST], "last_mile": segments[LAST]})
        )
    return LastMileOutput(journeys=out, warnings=_unique(warnings))


async def _weather(
    weather_fn: Any, cache: Cache | None, pairs: list[tuple[str, datetime]]
) -> dict[tuple[str, str], WeatherResult]:
    if not pairs:
        return {}
    try:
        result: dict[tuple[str, str], WeatherResult] = await weather_fn(pairs, cache)
    except Exception as exc:  # weather is optional input: default, never fail
        log.warning("weather_failed", extra={"error": type(exc).__name__})
        return {}
    return result


async def _price_miles(
    models: ModelClient, miles: list[_RoadMile], request_id: str | None, warnings: list[str]
) -> tuple[tuple[list[dict[str, Any]] | None, bool], list[dict[str, Any] | None]]:
    """((lastmile outputs, rules version?), fare outputs) for the road miles, one batch call each."""
    if not miles:
        return (None, True), []
    lastmile_in = [
        LastmileInput.model_validate(
            {
                "city": m.city,
                "point": {"lat": m.point[0], "lon": m.point[1]},
                "mode": m.leg.mode,
                "time": iso_ist(m.leg.depart),
                "nearest_auto_stand_m": m.stand_m,
                "weather": m.weather,
                "is_holiday": m.is_holiday,
            }
        ).model_dump(mode="json")
        for m in miles
    ]
    lm = await _predict(models, "lastmile", lastmile_in, request_id)
    lm_items: list[dict[str, Any]] | None = (
        lm.items if lm is not None and len(lm.items) == len(miles) else None
    )
    rules = lm is None or lm.is_estimate
    if lm is not None:
        warnings.extend(lm.warnings)

    fare_in = [
        FareInput.model_validate(
            {
                "city": m.city,
                "mode": m.leg.mode,
                "distance_km": round(m.leg.distance_m / 1000, 3),
                "time": iso_ist(m.leg.depart),
                "from_stop_id": None,
                "to_stop_id": None,
                "wait_min": float((lm_items[k] if lm_items else {}).get("wait_p50_min", 0.0)),
            }
        ).model_dump(mode="json")
        for k, m in enumerate(miles)
    ]
    fare = await _predict(models, "fare", fare_in, request_id)
    fare_items: list[dict[str, Any] | None] = (
        list(fare.items) if fare is not None and len(fare.items) == len(miles) else [None] * len(miles)
    )
    if fare is not None:
        warnings.extend(fare.warnings)
    if fare is None or any(f is None for f in fare_items):
        warnings.append("fare_is_estimate")
    return (lm_items, rules), fare_items


async def _predict(
    models: ModelClient, model: Any, items: list[dict[str, Any]], request_id: str | None
) -> ModelResult | None:
    try:
        return await models.predict(model, items, request_id)
    except Exception as exc:  # ModelClient never raises for model errors; this guards programming errors
        log.warning("model_call_failed", extra={"model": model, "error": type(exc).__name__})
        return None


def _unique(codes: list[str]) -> list[str]:
    return list(dict.fromkeys(codes))
