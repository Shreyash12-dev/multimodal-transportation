"""Feature specs per model: feature_list (Doc 1 §3 key features), categorical columns and the row builder.

    spec = SPECS["crowd"]
    row = spec.row(item, encoders)      # one contract input item -> one feature row (list[float])

`encoders` is the model folder's encoders.json: lookups fitted on the training data (stop types, route
vocabulary, OSM grid aggregates ...). The ranker is the exception: one item holds many candidates, so it has
`rows()` (one row per candidate) instead.

Feature choices per model (the contract input has no field for some Doc 1 features; how each is built):
- crowd: the Doc 1 key features. "gaps" = prev_bus_gap_min, next_bus_gap_min and live_delay_min (a late bus
  widens the gap before it; the stub adds the two). stop type comes from encoders["stop_types"] (stop_id ->
  station / it_park / college / market / other, fitted from the GTFS stops and the gazetteer); stop_position =
  stop_sequence / stops_total.
- delay: "stop distance" = straight-line km between from_stop and to_stop (encoders["stops"]); "recent delays
  on the route" = the route's historic median delay in the training data (encoders["route_delay_p50"]); the
  contract carries no live recent-delay field, so this is the closest stable proxy.
- eta: the time/day/weather context plus the API estimate itself; the model predicts actual / base ETA, where
  base = api_eta_min, or distance at the stub's fallback speed when the API had no answer (api_eta_min = 0).
- lastmile: area type from encoders["area_types"] (~500 m grid cell -> station / market / college / it_park /
  residential, fitted from the gazetteer), stand distance, time, weather.
- safety: OSM aggregates of the 3 x 3 cell neighbourhood (encoders["cells"]), distance to the nearest police
  station, hour and night flag. A route aggregates its points like the stub (0.7 mean + 0.3 worst).
- ranker: each candidate's six journey numbers, the same numbers relative to the best candidate of its list,
  and the context (hour, day).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Final

from app.stubs._common import hour_band
from app.stubs.eta_stub import FALLBACK_SPEED
from app.utils.sunset import is_night
from ml.training.features.common import (
    AREA_TYPES,
    EVENT_FLAGS,
    MODES,
    NAN,
    STOP_TYPES,
    VEHICLES,
    code,
    dow,
    grid_cell,
    haversine_km,
    hour,
    parse_time,
    rain,
)

Encoders = dict[str, Any]
RowFn = Callable[[dict[str, Any], Encoders], list[float]]


@dataclass(frozen=True)
class FeatureSpec:
    model: str
    features: tuple[str, ...]
    categorical: tuple[str, ...] = ()
    row: RowFn | None = None
    notes: dict[str, str] = field(default_factory=dict)

    @property
    def categorical_index(self) -> list[int]:
        return [self.features.index(c) for c in self.categorical]


# ---------------------------------------------------------------- crowd
def crowd_row(item: dict[str, Any], enc: Encoders) -> list[float]:
    t = item["departure_time"]
    total = max(1, int(item.get("stops_total") or 1))
    stop_type = (enc.get("stop_types") or {}).get(item.get("stop_id", ""), "other")
    return [
        float(item.get("prev_bus_gap_min") or 0.0),
        float(item.get("next_bus_gap_min") or 0.0),
        max(0.0, float(item.get("live_delay_min") or 0.0)),
        hour(t),
        dow(t),
        1.0 if item.get("is_holiday") else 0.0,
        code(STOP_TYPES, stop_type),
        min(1.0, max(0.0, float(item.get("stop_sequence") or 0) / total)),
        rain(item),
        code(EVENT_FLAGS, item.get("event_flag") or "none"),
    ]


# ---------------------------------------------------------------- delay
def stop_distance_km(enc: Encoders, a: str, b: str) -> float:
    stops = enc.get("stops") or {}
    if a in stops and b in stops:
        (la, lo), (lb, lob) = stops[a], stops[b]
        return haversine_km(float(la), float(lo), float(lb), float(lob))
    return NAN


def delay_row(item: dict[str, Any], enc: Encoders) -> list[float]:
    t = item["scheduled_departure"]
    route = str(item.get("route_id") or "")
    hist = enc.get("route_delay_p50") or {}
    mode_hist = enc.get("mode_delay_p50") or {}
    return [
        hour(t),
        dow(t),
        1.0 if item.get("is_holiday") else 0.0,
        code(list(enc.get("routes") or []), route),
        code(MODES, item.get("mode")),
        stop_distance_km(enc, str(item.get("from_stop_id")), str(item.get("to_stop_id"))),
        float(item.get("scheduled_travel_min") or 0.0),
        rain(item),
        float(hist.get(route, mode_hist.get(str(item.get("mode")), NAN))),
    ]


# ---------------------------------------------------------------- eta
def eta_base_min(item: dict[str, Any]) -> float:
    """The ETA the model corrects: the API estimate, or distance at the stub's fallback speed when the API
    gave no answer."""
    api = float(item.get("api_eta_min") or 0.0)
    if api > 0:
        return api
    band = hour_band(item["city"], parse_time(item["departure_time"]), bool(item.get("is_holiday")))
    speed = FALLBACK_SPEED.get(str(item.get("vehicle")), FALLBACK_SPEED["auto"])[band]
    return max(1.0, float(item.get("distance_km") or 0.0) / speed * 60.0)


def eta_row(item: dict[str, Any], enc: Encoders) -> list[float]:
    t = item["departure_time"]
    api = float(item.get("api_eta_min") or 0.0)
    dist = float(item.get("distance_km") or 0.0)
    o, d = item["origin"], item["destination"]
    return [
        hour(t),
        dow(t),
        1.0 if item.get("is_holiday") else 0.0,
        code(VEHICLES, item.get("vehicle")),
        dist,
        api if api > 0 else NAN,
        dist / api * 60.0 if api > 0 else NAN,
        rain(item),
        float(o["lat"]),
        float(o["lon"]),
        float(d["lat"]),
        float(d["lon"]),
    ]


# ---------------------------------------------------------------- lastmile
def area_type_for(enc: Encoders, lat: float, lon: float) -> str:
    found = (enc.get("area_types") or {}).get(grid_cell(lat, lon), "residential")
    return str(found)


def lastmile_row(item: dict[str, Any], enc: Encoders) -> list[float]:
    t = item["time"]
    lat, lon = float(item["point"]["lat"]), float(item["point"]["lon"])
    return [
        hour(t),
        dow(t),
        1.0 if item.get("is_holiday") else 0.0,
        code(VEHICLES, item.get("mode")),
        max(0.0, float(item.get("nearest_auto_stand_m") or 0.0)),
        rain(item),
        code(AREA_TYPES, area_type_for(enc, lat, lon)),
        lat,
        lon,
    ]


# ---------------------------------------------------------------- safety
SAFETY_AGG: Final = (
    "street_lamp",
    "lit_way",
    "police",
    "hospital",
    "clinic",
    "shop",
    "shop_24h",
    "footway",
    "police_dist_km",
)


def nearest_police_km(enc: Encoders, lat: float, lon: float) -> float:
    police = enc.get("police") or []
    if not police:
        return NAN
    return min(haversine_km(lat, lon, float(p[0]), float(p[1])) for p in police)


def cell_aggregates(enc: Encoders, lat: float, lon: float) -> list[float]:
    cell = grid_cell(lat, lon)
    found = (enc.get("cells") or {}).get(cell)
    if found is not None:
        return [float(v) for v in found]
    # a cell with no OSM feature at all: zero counts, police distance from the cell centre (memoised per cell)
    cache: dict[str, float] = enc.setdefault("_police_km_cache", {})
    if cell not in cache:
        clat, clon = (float(v) for v in cell.split(","))
        cache[cell] = nearest_police_km(enc, clat, clon)
    return [0.0] * (len(SAFETY_AGG) - 1) + [cache[cell]]


def safety_points(item: dict[str, Any], enc: Encoders) -> list[tuple[float, float]]:
    if item.get("entity_type") == "stop":
        found = (enc.get("stops") or {}).get(str(item.get("entity_id")))
        return [(float(found[0]), float(found[1]))] if found else []
    return [(float(p["lat"]), float(p["lon"])) for p in item.get("polyline") or []]


def safety_aggregate(item: dict[str, Any], enc: Encoders) -> list[float]:
    points = safety_points(item, enc)
    if not points:
        return [NAN] * len(SAFETY_AGG)
    rows = [cell_aggregates(enc, lat, lon) for lat, lon in points]
    out = []
    for j, name in enumerate(SAFETY_AGG):
        values = [r[j] for r in rows]
        mean = sum(values) / len(values)
        # a route is as safe as its average point, but its worst point pulls it down (police: farthest)
        worst = max(values) if name == "police_dist_km" else min(values)
        out.append(0.7 * mean + 0.3 * worst)
    return out


def safety_row(item: dict[str, Any], enc: Encoders) -> list[float]:
    when = parse_time(item["time"])
    return [*safety_aggregate(item, enc), hour(when), 1.0 if is_night(item["city"], when) else 0.0]


# ---------------------------------------------------------------- ranker
RANK_NUMBERS: Final = ("time_min", "cost_inr", "crowd_score", "safety_score", "walk_m", "p_on_time")


def ranker_rows(item: dict[str, Any], enc: Encoders) -> list[list[float]]:
    cands = list(item.get("candidates") or [])
    if not cands:
        return []
    best_time = min(float(c["time_min"]) for c in cands)
    best_cost = min(float(c["cost_inr"]) for c in cands)
    best_walk = min(float(c["walk_m"]) for c in cands)
    ctx = item.get("context") or {}
    rows = []
    for c in cands:
        rows.append(
            [
                *(float(c[k]) for k in RANK_NUMBERS),
                float(c["time_min"]) - best_time,
                float(c["cost_inr"]) - best_cost,
                float(c["walk_m"]) - best_walk,
                float(len(cands)),
                float(ctx.get("hour", 0)),
                float(ctx.get("day", 0)),
            ]
        )
    return rows


SPECS: Final[dict[str, FeatureSpec]] = {
    "crowd": FeatureSpec(
        "crowd",
        (
            "prev_bus_gap_min",
            "next_bus_gap_min",
            "live_delay_min",
            "hour",
            "dow",
            "is_holiday",
            "stop_type",
            "stop_position",
            "rain_mm",
            "event_flag",
        ),
        ("stop_type", "event_flag"),
        crowd_row,
    ),
    "delay": FeatureSpec(
        "delay",
        (
            "hour",
            "dow",
            "is_holiday",
            "route",
            "mode",
            "stop_distance_km",
            "scheduled_travel_min",
            "rain_mm",
            "route_delay_p50_min",
        ),
        ("route", "mode"),
        delay_row,
    ),
    "eta": FeatureSpec(
        "eta",
        (
            "hour",
            "dow",
            "is_holiday",
            "vehicle",
            "distance_km",
            "api_eta_min",
            "api_speed_kmph",
            "rain_mm",
            "origin_lat",
            "origin_lon",
            "dest_lat",
            "dest_lon",
        ),
        ("vehicle",),
        eta_row,
    ),
    "lastmile": FeatureSpec(
        "lastmile",
        ("hour", "dow", "is_holiday", "mode", "nearest_auto_stand_m", "rain_mm", "area_type", "lat", "lon"),
        ("mode", "area_type"),
        lastmile_row,
    ),
    "safety": FeatureSpec("safety", (*SAFETY_AGG, "hour", "is_night"), (), safety_row),
    "ranker": FeatureSpec(
        "ranker",
        (
            *RANK_NUMBERS,
            "time_vs_best_min",
            "cost_vs_best_inr",
            "walk_vs_best_m",
            "n_candidates",
            "hour",
            "day",
        ),
        (),
        None,
    ),
}


def is_finite(x: float) -> bool:
    return not (math.isnan(x) or math.isinf(x))
