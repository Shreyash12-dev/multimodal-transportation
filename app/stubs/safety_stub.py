"""OSM-weights safety model, same I/O as POST /predict/safety (Doc 1 §3 Model 4). Never delete: fallback.

Factors (0-1, 1 = safest): lighting, activity, police_distance, user_reports. They come from precomputed OSM
features in processed/safety_features.csv (key = stop_id or ~500 m grid cell, filled in a later phase); any
factor without data defaults to 0.6. After sunset activity drops, lighting weighs more and the score gets a
night multiplier. Always an estimate.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any, Final

from app.stubs._common import clip, grid_cell, parse_time, r2, read_csv
from app.utils.sunset import is_night

MODEL_VERSION: Final = "safety-v0.1.0-osm-weights"

FACTORS: Final = ("lighting", "activity", "police_distance", "user_reports")
DEFAULT_FACTOR: Final = 0.6
DAY_WEIGHTS: Final = {"lighting": 0.10, "activity": 0.40, "police_distance": 0.30, "user_reports": 0.20}
NIGHT_WEIGHTS: Final = {"lighting": 0.35, "activity": 0.25, "police_distance": 0.25, "user_reports": 0.15}
NIGHT_ACTIVITY: Final = 0.6  # activity factor multiplier after sunset
NIGHT_MULTIPLIER: Final = 0.85


@lru_cache(maxsize=1)
def _features() -> dict[str, dict[str, float]]:
    """key (stop_id or grid cell) -> factor values present in processed/safety_features.csv."""
    out: dict[str, dict[str, float]] = {}
    for row in read_csv("safety_features.csv"):
        key = row.get("key") or ""
        out[key] = {f: float(row[f]) for f in FACTORS if row.get(f) not in (None, "")}
    return out


def _lookup(key: str) -> dict[str, float]:
    found = _features().get(key, {})
    return {f: found.get(f, DEFAULT_FACTOR) for f in FACTORS}


def _base_factors(item: dict[str, Any]) -> dict[str, float]:
    if item.get("entity_type") == "stop" and item.get("entity_id"):
        return _lookup(str(item["entity_id"]))
    points = item.get("polyline") or []
    if not points:
        return {f: DEFAULT_FACTOR for f in FACTORS}
    cells = [_lookup(grid_cell(float(p["lat"]), float(p["lon"]))) for p in points]
    # a route is as safe as its average segment, but its worst point pulls it down
    return {f: 0.7 * sum(c[f] for c in cells) / len(cells) + 0.3 * min(c[f] for c in cells) for f in FACTORS}


def _one(item: dict[str, Any]) -> dict[str, Any]:
    factors = _base_factors(item)
    night = is_night(item["city"], parse_time(item["time"]))
    if night:
        factors["activity"] *= NIGHT_ACTIVITY
    weights = NIGHT_WEIGHTS if night else DAY_WEIGHTS
    score = sum(weights[f] * factors[f] for f in FACTORS) * (NIGHT_MULTIPLIER if night else 1.0)
    return {
        "safety_score": r2(clip(score, 0.0, 1.0)),
        "factors": {f: r2(clip(factors[f], 0.0, 1.0)) for f in FACTORS},
        "model_version": MODEL_VERSION,
    }


def predict(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [_one(item) for item in items]
