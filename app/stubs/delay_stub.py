"""Rule-based delay model, same I/O as POST /predict/delay (Doc 1 §3 Model 2). Never delete: fallback.

p50/p90 come from a fixed buffer table per mode x hour band. Bus buffers scale with trip length; rain adds
buffer; holidays reduce it. p_on_time = P(delay < slack_min) under a lognormal fitted through p50 and p90,
clipped to 0.02-0.98.
"""

from __future__ import annotations

import math
from typing import Any, Final

from app.stubs._common import clip, hour_band, parse_time, r1, r2, rain_mm

MODEL_VERSION: Final = "delay-v0.1.0-buffer"

# (p50, p90) minutes
BUFFER: Final[dict[str, dict[str, tuple[float, float]]]] = {
    "bus": {"peak": (6.0, 15.0), "shoulder": (4.0, 11.0), "offpeak": (3.0, 8.0), "night": (1.5, 5.0)},
    "metro": {"peak": (1.0, 3.0), "shoulder": (1.0, 2.5), "offpeak": (0.5, 2.0), "night": (0.5, 2.0)},
    "train": {"peak": (3.0, 10.0), "shoulder": (2.0, 7.0), "offpeak": (1.5, 5.0), "night": (1.0, 4.0)},
}
# extra (p50, p90) minutes per mm of rain, capped at 20 mm
RAIN_PER_MM: Final = {"bus": (0.3, 0.6), "metro": (0.05, 0.1), "train": (0.2, 0.4)}
Z90: Final = 1.2815515655446004  # standard normal quantile at 0.9
P_MIN: Final = 0.02
P_MAX: Final = 0.98


def p_within(slack_min: float, p50: float, p90: float) -> float:
    """P(delay < slack) for a lognormal with the given median and 90th percentile."""
    if slack_min <= 0:
        return P_MIN
    p50 = max(p50, 0.1)
    p90 = max(p90, p50 * 1.05)
    mu = math.log(p50)
    sigma = (math.log(p90) - mu) / Z90
    z = (math.log(slack_min) - mu) / sigma
    return clip(0.5 * (1.0 + math.erf(z / math.sqrt(2.0))), P_MIN, P_MAX)


def _one(item: dict[str, Any]) -> dict[str, Any]:
    mode = item.get("mode", "bus")
    table = BUFFER.get(mode, BUFFER["bus"])
    band = hour_band(item["city"], parse_time(item["scheduled_departure"]), bool(item.get("is_holiday")))
    p50, p90 = table[band]

    if mode == "bus":
        length = clip(float(item.get("scheduled_travel_min") or 30.0) / 30.0, 0.5, 2.0)
        p50, p90 = p50 * length, p90 * length

    rain = min(rain_mm(item), 20.0)
    add50, add90 = RAIN_PER_MM.get(mode, RAIN_PER_MM["bus"])
    p50, p90 = p50 + add50 * rain, p90 + add90 * rain

    if item.get("is_holiday"):
        p50, p90 = p50 * 0.7, p90 * 0.7

    p50, p90 = r1(p50), r1(max(p90, p50))
    return {
        "delay_p50_min": p50,
        "delay_p90_min": p90,
        "p_on_time": r2(p_within(float(item.get("slack_min") or 0.0), p50, p90)),
        "model_version": MODEL_VERSION,
    }


def predict(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [_one(item) for item in items]
