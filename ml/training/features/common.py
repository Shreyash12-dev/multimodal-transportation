"""Pure-Python helpers shared by the feature builders.

Every builder turns one contract input item (contracts/models/<model>.input.json) into one feature row, so
training (ml/training) and serving (ml/serving) build features with the very same code. Only the standard
library and app.stubs / app.utils are used here: the serving image does not install pandas.
"""

from __future__ import annotations

import math
from datetime import datetime
from typing import Any, Final

from app.stubs._common import grid_cell, parse_time, rain_mm

NAN: Final = float("nan")

# fixed vocabularies (codes are list positions; unknown values -> NaN = LightGBM "missing")
STOP_TYPES: Final = ("other", "station", "it_park", "college", "market")
AREA_TYPES: Final = ("residential", "station", "market", "college", "it_park")
EVENT_FLAGS: Final = ("none", "exam", "festival", "festival_major", "event")
MODES: Final = ("bus", "metro", "train")
VEHICLES: Final = ("auto", "cab")

__all__ = [
    "AREA_TYPES",
    "EVENT_FLAGS",
    "MODES",
    "NAN",
    "STOP_TYPES",
    "VEHICLES",
    "code",
    "dow",
    "grid_cell",
    "haversine_km",
    "hour",
    "parse_time",
    "rain",
]


def hour(value: Any) -> float:
    """Local (IST) hour of day with minutes as a fraction: 08:45 -> 8.75 (peaks start on the half hour)."""
    t: datetime = parse_time(value)
    return t.hour + t.minute / 60.0


def dow(value: Any) -> float:
    """Day of week, Monday = 0."""
    return float(parse_time(value).weekday())


def rain(item: dict[str, Any]) -> float:
    return rain_mm(item)


def code(vocab: tuple[str, ...] | list[str], value: Any) -> float:
    """Category code for LightGBM (list position); NaN when unknown."""
    try:
        return float(vocab.index(str(value)))
    except ValueError:
        return NAN


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))
