"""Rule-based crowd model, same I/O as POST /predict/crowd (Doc 1 §3 Model 1). Never delete: fallback.

load_pct = base load for the hour band x gap since the previous bus x stop popularity x position on the route
           x rain x day effects (holiday, event, bus type), clipped to 0-100.
Levels: Low < 45 <= Medium < 80 <= High. seat_chance falls with load (logistic around 55 %).
confidence is 0.5-0.7: higher when the stop type is known and the load is far from a level boundary.
"""

from __future__ import annotations

import math
from functools import lru_cache
from typing import Any, Final

from app.stubs._common import clip, hour_band, parse_time, r2, rain_mm, read_csv

MODEL_VERSION: Final = "crowd-v0.1.0-rules"

BASE_LOAD: Final = {"peak": 70.0, "shoulder": 52.0, "offpeak": 35.0, "night": 15.0}
STOP_POPULARITY: Final = {"station": 1.25, "it_park": 1.2, "college": 1.15, "market": 1.1, "other": 1.0}
BUS_TYPE_FACTOR: Final = {"ac": 0.9, "electric": 0.95, "midi": 1.1}
LOW_MAX: Final = 45.0
MEDIUM_MAX: Final = 80.0


@lru_cache(maxsize=1)
def _stop_types() -> dict[str, str]:
    """stop_id -> stop_type from processed/stop_types.csv (built from the stops table later)."""
    return {r["stop_id"]: r["stop_type"] for r in read_csv("stop_types.csv") if r.get("stop_id")}


def level_for(load_pct: float) -> str:
    return "Low" if load_pct < LOW_MAX else "Medium" if load_pct < MEDIUM_MAX else "High"


def seat_chance_for(load_pct: float) -> float:
    return r2(clip(1.0 / (1.0 + math.exp((load_pct - 55.0) / 8.0)), 0.02, 0.95))


def _one(item: dict[str, Any]) -> dict[str, Any]:
    city = item["city"]
    when = parse_time(item["departure_time"])
    is_holiday = bool(item.get("is_holiday"))
    band = hour_band(city, when, is_holiday)

    gap = max(0.0, float(item.get("prev_bus_gap_min") or 0.0)) + max(
        0.0, float(item.get("live_delay_min") or 0.0)
    )
    gap_factor = clip(0.7 + 0.03 * gap, 0.7, 1.6)

    stop_type = _stop_types().get(item.get("stop_id", ""), "other")
    popularity = STOP_POPULARITY.get(stop_type, 1.0)

    total = max(1, int(item.get("stops_total") or 1))
    position = clip(float(item.get("stop_sequence") or 0) / total, 0.0, 1.0)
    position_factor = 0.75 + 0.5 * math.sin(math.pi * position)  # fills towards the middle of the route

    rain_factor = 1.0 + 0.02 * min(rain_mm(item), 10.0)
    day_factor = 0.75 if when.weekday() >= 5 else 1.0
    if is_holiday:
        day_factor *= 0.7
    if (item.get("event_flag") or "none") != "none":
        day_factor *= 1.2
    bus_factor = BUS_TYPE_FACTOR.get(str(item.get("bus_type") or "standard").lower(), 1.0)

    load = BASE_LOAD[band] * gap_factor * popularity * position_factor * rain_factor * day_factor * bus_factor
    load_pct = round(clip(load, 0.0, 100.0))

    margin = min(abs(load_pct - LOW_MAX), abs(load_pct - MEDIUM_MAX))
    confidence = 0.5 + (0.1 if stop_type != "other" else 0.0) + (0.1 if margin >= 10 else 0.0)

    return {
        "crowd_level": level_for(load_pct),
        "load_pct": load_pct,
        "seat_chance": seat_chance_for(load_pct),
        "confidence": r2(confidence),
        "model_version": MODEL_VERSION,
    }


def predict(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [_one(item) for item in items]
