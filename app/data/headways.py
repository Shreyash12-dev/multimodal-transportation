"""(+) prev/next bus gap lookup from the headways table (feeds prev_bus_gap_min / next_bus_gap_min of the
crowd model).

headways holds the median gap between consecutive departures per (route, stop, hour, day_type), computed from
GTFS
stop_times by scripts/build_headways.py (the gap is filed under the hour of the later departure).

For a bus at `when`:
  next_gap = median gap at the hour of `when`
  prev_gap = median gap at the hour of (when - next_gap), i.e. when the previous bus came
Fallback chain for each gap: exact (route, stop, hour, day_type) -> same stop, nearest hour within 2 h ->
route median
for the day type -> route median over all day types -> None. `source` reports the weakest step used so
callers can
flag the value (route_median / none = estimate).
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Final, Literal

from app.data.cache import DayType, day_type
from app.utils.time import IST

Source = Literal["stop_hour", "stop_nearby_hour", "route_median", "none"]
SOURCE_RANK: Final[dict[str, int]] = {"stop_hour": 0, "stop_nearby_hour": 1, "route_median": 2, "none": 3}
NEARBY_HOURS: Final = 2


@dataclass(frozen=True)
class HeadwayRow:
    route_id: str
    stop_id: str
    hour: int
    day_type: str
    median_gap_min: float


@dataclass(frozen=True)
class Gaps:
    prev_gap_min: float | None
    next_gap_min: float | None
    source: Source


class HeadwayTable:
    def __init__(self, rows: Iterable[HeadwayRow]) -> None:
        self._stop: dict[tuple[str, str, str], dict[int, float]] = defaultdict(dict)
        by_route_day: dict[tuple[str, str], list[float]] = defaultdict(list)
        by_route: dict[str, list[float]] = defaultdict(list)
        for r in rows:
            self._stop[(r.route_id, r.stop_id, r.day_type)][r.hour] = r.median_gap_min
            by_route_day[(r.route_id, r.day_type)].append(r.median_gap_min)
            by_route[r.route_id].append(r.median_gap_min)
        self._route_day = {k: statistics.median(v) for k, v in by_route_day.items()}
        self._route = {k: statistics.median(v) for k, v in by_route.items()}

    def __len__(self) -> int:
        return sum(len(v) for v in self._stop.values())

    def gap_at(self, route_id: str, stop_id: str, hour: int, dtype: str) -> tuple[float | None, Source]:
        hours = self._stop.get((route_id, stop_id, dtype), {})
        if hour in hours:
            return hours[hour], "stop_hour"
        for delta in range(1, NEARBY_HOURS + 1):
            for h in (hour - delta, hour + delta):
                if h in hours:
                    return hours[h], "stop_nearby_hour"
        if (route_id, dtype) in self._route_day:
            return self._route_day[(route_id, dtype)], "route_median"
        if route_id in self._route:
            return self._route[route_id], "route_median"
        return None, "none"

    def gaps(self, route_id: str, stop_id: str, when: datetime, dtype: DayType | None = None) -> Gaps:
        local = when.astimezone(IST)
        dt_key = dtype or day_type(local)
        nxt, src_next = self.gap_at(route_id, stop_id, local.hour, dt_key)
        if nxt is None:
            return Gaps(None, None, "none")
        prev_hour = (local - timedelta(minutes=nxt)).hour
        prev, src_prev = self.gap_at(route_id, stop_id, prev_hour, dt_key)
        worst = max(src_next, src_prev, key=lambda s: SOURCE_RANK[s])
        return Gaps(prev_gap_min=prev, next_gap_min=nxt, source=worst)


def _field(row: Any, key: str) -> Any:
    """Column of a dict (CSV) or a SQLAlchemy row."""
    return row.get(key) if isinstance(row, dict) else getattr(row, key, None)


def row_from_mapping(row: Any) -> HeadwayRow:
    def get(key: str) -> Any:
        return _field(row, key)

    return HeadwayRow(
        str(get("route_id")),
        str(get("stop_id")),
        int(get("hour")),
        str(get("day_type")),
        float(get("median_gap_min")),
    )


async def load_from_db(session: Any, route_ids: Iterable[str] | None = None) -> HeadwayTable:
    from sqlalchemy import text

    ids = list(route_ids) if route_ids is not None else None
    if ids is None:
        rows = await session.execute(
            text("SELECT route_id, stop_id, hour, day_type, median_gap_min FROM headways")
        )
    else:
        rows = await session.execute(
            text(
                "SELECT route_id, stop_id, hour, day_type, median_gap_min FROM headways "
                "WHERE route_id = ANY(:ids)"
            ),
            {"ids": ids},
        )
    return HeadwayTable(row_from_mapping(dict(r._mapping)) for r in rows)


async def lookup(
    session: Any, route_id: str, stop_id: str, when: datetime, dtype: DayType | None = None
) -> Gaps:
    """prev/next gap for one bus straight from Postgres (loads only that route's rows)."""
    table = await load_from_db(session, [route_id])
    return table.gaps(route_id, stop_id, when, dtype)
