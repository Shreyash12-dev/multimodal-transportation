"""Rule-based last-mile model, same I/O as POST /predict/lastmile (Doc 1 §3 Model 5). Never delete: fallback.

Wait time and availability come from a table by area type (station, market, residential, it_park,
college) x hour band, adjusted by the distance to the nearest auto stand and by rain. The area type comes from
processed/area_types.csv (~500 m grid cells, filled in a later phase); without it the area is residential.
Cabs are booked in an app: shorter street wait, less affected by stand distance.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any, Final

from app.stubs._common import clip, grid_cell, hour_band, parse_time, r1, r2, rain_mm, read_csv

MODEL_VERSION: Final = "lastmile-v0.1.0-rules"

# auto wait p50 (min) by area type x band
WAIT_P50: Final[dict[str, dict[str, float]]] = {
    "station": {"peak": 3.0, "shoulder": 3.0, "offpeak": 4.0, "night": 8.0},
    "market": {"peak": 4.0, "shoulder": 4.0, "offpeak": 5.0, "night": 12.0},
    "it_park": {"peak": 6.0, "shoulder": 5.0, "offpeak": 7.0, "night": 15.0},
    "college": {"peak": 6.0, "shoulder": 5.0, "offpeak": 6.0, "night": 15.0},
    "residential": {"peak": 7.0, "shoulder": 6.0, "offpeak": 7.0, "night": 18.0},
}
AVAILABILITY: Final = {"station": 0.92, "market": 0.88, "college": 0.82, "it_park": 0.8, "residential": 0.75}
DEFAULT_AREA: Final = "residential"
P90_RATIO: Final = 2.3
NIGHT_AVAILABILITY: Final = 0.7


@lru_cache(maxsize=1)
def _area_types() -> dict[str, str]:
    return {r["cell"]: r["area_type"] for r in read_csv("area_types.csv") if r.get("cell")}


def _one(item: dict[str, Any]) -> dict[str, Any]:
    point = item["point"]
    area = _area_types().get(grid_cell(float(point["lat"]), float(point["lon"])), DEFAULT_AREA)
    area = area if area in WAIT_P50 else DEFAULT_AREA
    band = hour_band(item["city"], parse_time(item["time"]), bool(item.get("is_holiday")))
    is_cab = item.get("mode") == "cab"
    stand_m = max(0.0, float(item.get("nearest_auto_stand_m") or 0.0))
    rain = min(rain_mm(item), 20.0)

    p50 = WAIT_P50[area][band]
    stand_factor = clip(0.7 + stand_m / 400.0, 0.7, 1.6)
    if is_cab:
        p50 = 0.8 * p50 + 2.0
        stand_factor = 1.0 + (stand_factor - 1.0) / 2.0
    p50 *= stand_factor * (1.0 + 0.03 * rain)

    availability = AVAILABILITY[area]
    if band == "night":
        availability *= NIGHT_AVAILABILITY
    availability -= min(0.2, 0.01 * rain)
    availability -= min(0.2, 0.0004 * max(0.0, stand_m - 200.0)) * (0.5 if is_cab else 1.0)

    return {
        "wait_p50_min": r1(p50),
        "wait_p90_min": r1(p50 * P90_RATIO),
        "availability_prob": r2(clip(availability, 0.05, 0.98)),
        "model_version": MODEL_VERSION,
    }


def predict(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [_one(item) for item in items]
