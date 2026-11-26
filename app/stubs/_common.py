"""Shared helpers and tables for the rule-based stubs.

Stubs are pure functions list[dict] -> list[dict] over JSON-shaped dicts (the contracts/models item
formats). They depend only on the standard library and app.utils (time, sunset) so that ml/serving can run
the very same code.
"""

from __future__ import annotations

import csv
import logging
import os
from datetime import datetime, time
from functools import lru_cache
from pathlib import Path
from typing import Any, Final, Literal

from app.utils.time import IST

log = logging.getLogger("app.stubs")

Band = Literal["peak", "shoulder", "offpeak", "night"]

# Weekday commuter peaks per city (start, end), local time. Shoulder = 1 h either side of a peak.
PEAK_WINDOWS: Final[dict[str, tuple[tuple[time, time], ...]]] = {
    "pune": ((time(8, 0), time(11, 0)), (time(17, 30), time(20, 30))),
    "mumbai": ((time(7, 30), time(10, 30)), (time(17, 30), time(21, 0))),
    "nashik": ((time(8, 30), time(10, 30)), (time(17, 30), time(19, 30))),
}
NIGHT_START: Final = time(22, 0)
NIGHT_END: Final = time(5, 30)
SHOULDER_MIN: Final = 60


def parse_time(value: Any) -> datetime:
    """ISO 8601 string or datetime -> aware datetime in IST (naive input is read as IST, not rejected)."""
    dt = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=IST)
    return dt.astimezone(IST)


def _minutes(t: time) -> int:
    return t.hour * 60 + t.minute


def hour_band(city: str, when: datetime, is_holiday: bool = False) -> Band:
    """peak / shoulder / offpeak / night for a local time. Sundays and holidays have no peak; Saturday peaks
    count as shoulder."""
    local = when.astimezone(IST)
    m = local.hour * 60 + local.minute
    if m >= _minutes(NIGHT_START) or m < _minutes(NIGHT_END):
        return "night"
    weekday = local.weekday()
    if is_holiday or weekday == 6:
        return "offpeak"
    for start, end in PEAK_WINDOWS.get(city, PEAK_WINDOWS["pune"]):
        s, e = _minutes(start), _minutes(end)
        if s <= m < e:
            return "shoulder" if weekday == 5 else "peak"
        if s - SHOULDER_MIN <= m < e + SHOULDER_MIN:
            return "shoulder"
    return "offpeak"


def clip(x: float, lo: float, hi: float) -> float:
    return lo if x < lo else hi if x > hi else x


def r1(x: float) -> float:
    return round(x, 1)


def r2(x: float) -> float:
    return round(x, 2)


def rain_mm(item: dict[str, Any]) -> float:
    weather = item.get("weather") or {}
    return max(0.0, float(weather.get("rain_mm") or 0.0))


def grid_cell(lat: float, lon: float, size_deg: float = 0.005) -> str:
    """About 500 m cells; key for precomputed OSM features."""
    return f"{round(lat / size_deg) * size_deg:.3f},{round(lon / size_deg) * size_deg:.3f}"


# ---------------------------------------------------------------- optional precomputed data (processed/)
REPO_ROOT: Final = Path(__file__).resolve().parents[2]


def data_dir() -> Path:
    """Folder of processed tables (fare_rules.csv, stop_types.csv, safety_features.csv, area_types.csv)."""
    return Path(os.environ.get("STUB_DATA_DIR", REPO_ROOT / "ml" / "TravelAI" / "01_data" / "processed"))


@lru_cache(maxsize=16)
def read_csv(name: str) -> tuple[dict[str, str], ...]:
    """Rows of an optional CSV in data_dir(); empty when the file does not exist yet."""
    path = data_dir() / name
    if not path.exists():
        log.info("stub_data_missing", extra={"file": str(path)})
        return ()
    with path.open(encoding="utf-8", newline="") as fh:
        return tuple(
            dict(row) for row in csv.DictReader(fh) if not (row.get(next(iter(row))) or "").startswith("#")
        )


def reset_caches() -> None:
    """Drop cached tables (tests, or after the DB/CSV is refreshed)."""
    read_csv.cache_clear()
