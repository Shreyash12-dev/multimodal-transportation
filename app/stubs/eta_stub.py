"""ETA passthrough, same I/O as POST /predict/eta (Doc 1 §3 Model 3). Never delete: it is the fallback.

p50 = api_eta_min x peak multiplier; p90 = p50 x 1.3 (1.4 when it rains). Without an API ETA (0) the time
comes from distance and a typical city speed per vehicle and hour band.
"""

from __future__ import annotations

from typing import Any, Final

from app.stubs._common import hour_band, parse_time, r1, rain_mm

MODEL_VERSION: Final = "eta-v0.1.0-passthrough"

PEAK_MULTIPLIER: Final = {"peak": 1.12, "shoulder": 1.06, "offpeak": 1.0, "night": 1.0}
# km/h when no API ETA is available
FALLBACK_SPEED: Final = {
    "auto": {"peak": 14.0, "shoulder": 17.0, "offpeak": 20.0, "night": 25.0},
    "cab": {"peak": 16.0, "shoulder": 19.0, "offpeak": 23.0, "night": 30.0},
}
RAIN_THRESHOLD_MM: Final = 1.0


def _one(item: dict[str, Any]) -> dict[str, Any]:
    band = hour_band(item["city"], parse_time(item["departure_time"]), bool(item.get("is_holiday")))
    api_eta = float(item.get("api_eta_min") or 0.0)
    if api_eta > 0:
        p50 = api_eta * PEAK_MULTIPLIER[band]
    else:
        speed = FALLBACK_SPEED.get(item.get("vehicle", "auto"), FALLBACK_SPEED["auto"])[band]
        p50 = float(item.get("distance_km") or 0.0) / speed * 60.0
    ratio = 1.4 if rain_mm(item) >= RAIN_THRESHOLD_MM else 1.3
    return {"eta_p50_min": r1(p50), "eta_p90_min": r1(p50 * ratio), "model_version": MODEL_VERSION}


def predict(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [_one(item) for item in items]
