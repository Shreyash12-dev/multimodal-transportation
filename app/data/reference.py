"""(+) Reference data the last-mile and scoring agents read from Postgres/PostGIS, behind one interface.

    ReferenceData.calendar()                      holidays_events -> HolidayCalendar (is_holiday, event_flag)
    ReferenceData.headways(route_ids)             headways -> HeadwayTable (prev/next bus gap)
    ReferenceData.bus_types(route_ids)            routes.bus_type (crowd model input)
    ReferenceData.auto_stand_distances(points)    metres to the nearest auto_stands row (lastmile input)
    ReferenceData.walk_features(lines, radius_m)  osm_features near each walk path (accessibility)
    ReferenceData.stop_points(stop_ids)           stops.geom for stop-only leg ends (walking distance)

DbReferenceData runs one SQL statement per method for the whole batch (unnest + LATERAL / ST_DWithin) and
never raises: a slow or missing database gives empty results (callers fall back and flag estimates); after
an error (not a timeout) the database is skipped for a short cool-down. warm_up() at API startup opens the
first connection outside the request budget. Small, slow-changing tables (holidays, bus
types, headways) are kept in memory for REFERENCE_TTL_S.
StaticReferenceData answers the same questions from in-memory rows (tests, fixed demo data).
"""

from __future__ import annotations

import asyncio
import itertools
import time
from collections.abc import Awaitable, Callable, Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any, Final, Protocol, TypeVar

from sqlalchemy import text

from app.core.logging import get_logger
from app.data.headways import HeadwayRow, HeadwayTable, row_from_mapping
from app.data.holidays import HolidayCalendar, HolidayEvent, event_from_row
from app.utils.geo import ewkt_linestring, ewkt_point, haversine_m

log = get_logger(__name__)

T = TypeVar("T")
Point = tuple[float, float]  # (lat, lon)

REFERENCE_TTL_S: Final = 3600.0
DB_TIMEOUT_S: Final = 0.4
COOLDOWN_S: Final = 10.0
WALK_FEATURE_KINDS: Final = ("footway", "kerb", "wheelchair", "steps")
METRES_PER_DEG: Final = 111_000.0


@dataclass(frozen=True)
class WalkFeature:
    kind: str
    tags: dict[str, str]
    distance_m: float


class ReferenceData(Protocol):
    async def calendar(self) -> HolidayCalendar: ...

    async def headways(self, route_ids: Sequence[str]) -> HeadwayTable: ...

    async def bus_types(self, route_ids: Sequence[str]) -> dict[str, str | None]: ...

    async def auto_stand_distances(self, points: Sequence[Point]) -> list[float | None]: ...

    async def walk_features(
        self, lines: Sequence[Sequence[Point]], radius_m: float = 25.0
    ) -> list[list[WalkFeature]]: ...

    async def stop_points(self, stop_ids: Sequence[str]) -> dict[str, Point]: ...


# ---------------------------------------------------------------- SQL
NEAREST_STAND_SQL = text(
    """
    SELECT u.ord,
           (SELECT ST_Distance(a.geom::geography, ST_GeomFromEWKT(u.ewkt)::geography)
              FROM auto_stands a
             ORDER BY a.geom <-> ST_GeomFromEWKT(u.ewkt)
             LIMIT 1) AS distance_m
      FROM unnest(CAST(:ewkts AS text[])) WITH ORDINALITY AS u(ewkt, ord)
    """
)

WALK_FEATURES_SQL = text(
    """
    SELECT u.ord, f.kind, f.tags,
           ST_Distance(f.geom::geography, ST_GeomFromEWKT(u.ewkt)::geography) AS distance_m
      FROM unnest(CAST(:ewkts AS text[])) WITH ORDINALITY AS u(ewkt, ord)
      JOIN osm_features f
        ON f.kind = ANY(CAST(:kinds AS text[]))
       AND f.geom && ST_Expand(ST_GeomFromEWKT(u.ewkt), :deg)
       AND ST_DWithin(f.geom::geography, ST_GeomFromEWKT(u.ewkt)::geography, :radius)
    """
)

BUS_TYPES_SQL = text("SELECT route_id, bus_type FROM routes WHERE route_id = ANY(CAST(:ids AS text[]))")
HEADWAYS_SQL = text(
    "SELECT route_id, stop_id, hour, day_type, median_gap_min FROM headways "
    "WHERE route_id = ANY(CAST(:ids AS text[]))"
)
STOP_POINTS_SQL = text(
    "SELECT stop_id, ST_Y(geom) AS lat, ST_X(geom) AS lon FROM stops "
    "WHERE stop_id = ANY(CAST(:ids AS text[]))"
)
HOLIDAYS_SQL = text("SELECT date, city, kind, name, event_flag FROM holidays_events")


async def query_nearest_stands(session: Any, points: Sequence[Point]) -> list[float | None]:
    if not points:
        return []
    rows = await session.execute(NEAREST_STAND_SQL, {"ewkts": [ewkt_point(lat, lon) for lat, lon in points]})
    by_ord = {int(r.ord): (None if r.distance_m is None else round(float(r.distance_m), 1)) for r in rows}
    return [by_ord.get(i + 1) for i in range(len(points))]


async def query_walk_features(
    session: Any, lines: Sequence[Sequence[Point]], radius_m: float
) -> list[list[WalkFeature]]:
    if not lines:
        return []
    rows = await session.execute(
        WALK_FEATURES_SQL,
        {
            "ewkts": [ewkt_linestring(list(line)) for line in lines],
            "kinds": list(WALK_FEATURE_KINDS),
            "deg": radius_m / METRES_PER_DEG * 1.5,
            "radius": radius_m,
        },
    )
    out: list[list[WalkFeature]] = [[] for _ in lines]
    for r in rows:
        tags = {str(k): str(v) for k, v in (r.tags or {}).items()}
        out[int(r.ord) - 1].append(WalkFeature(str(r.kind), tags, round(float(r.distance_m), 1)))
    return out


# ---------------------------------------------------------------- DB implementation
SessionFactory = Callable[[], Any]  # () -> async context manager yielding an AsyncSession


def _default_sessions() -> Any:
    from app.data.db import session_scope

    return session_scope()


@dataclass
class DbReferenceData:
    sessions: SessionFactory = _default_sessions
    timeout_s: float = DB_TIMEOUT_S
    ttl_s: float = REFERENCE_TTL_S
    _down_until: float = 0.0
    _calendar: tuple[float, HolidayCalendar] | None = None
    _bus_types: dict[str, tuple[float, bool, str | None]] = field(
        default_factory=dict
    )  # expires, known, type
    _headways: dict[str, tuple[float, list[HeadwayRow]]] = field(default_factory=dict)

    async def _run(self, what: str, fn: Callable[[Any], Awaitable[T]], empty: T) -> T:
        if time.monotonic() < self._down_until:
            return empty
        try:

            async def go() -> T:
                async with self.sessions() as session:
                    return await fn(session)

            return await asyncio.wait_for(go(), timeout=self.timeout_s)
        except TimeoutError:  # slow (e.g. a cold connection), not down: empty this time, no cool-down
            log.warning("reference_data_slow", extra={"what": what})
            return empty
        except Exception as exc:  # DB down or not loaded: empty, never fail a request
            self._down_until = time.monotonic() + COOLDOWN_S
            log.warning("reference_data_unavailable", extra={"what": what, "error": type(exc).__name__})
            return empty

    async def warm_up(self, timeout_s: float = 10.0) -> bool:
        """Open a pooled connection and load the holiday calendar (API startup; the first connection of a
        process takes most of a second, which would otherwise exceed the per-request budget)."""
        saved, self.timeout_s = self.timeout_s, timeout_s
        try:
            await self.calendar()
        finally:
            self.timeout_s = saved
        return self._calendar is not None

    async def calendar(self) -> HolidayCalendar:
        now = time.monotonic()
        if self._calendar and self._calendar[0] > now:
            return self._calendar[1]

        async def load(session: Any) -> HolidayCalendar | None:
            rows = await session.execute(HOLIDAYS_SQL)
            return HolidayCalendar(event_from_row(dict(r._mapping)) for r in rows)

        cal = await self._run("holidays", load, None)
        if cal is None:
            return HolidayCalendar()
        self._calendar = (now + self.ttl_s, cal)
        return cal

    async def bus_types(self, route_ids: Sequence[str]) -> dict[str, str | None]:
        now = time.monotonic()
        ids = sorted(set(route_ids))
        missing = [r for r in ids if r not in self._bus_types or self._bus_types[r][0] <= now]
        if missing:

            async def load(session: Any) -> dict[str, str | None] | None:
                rows = await session.execute(BUS_TYPES_SQL, {"ids": missing})
                return {str(r.route_id): r.bus_type for r in rows}

            found = await self._run("bus_types", load, None)
            if found is not None:
                for r in missing:
                    self._bus_types[r] = (now + self.ttl_s, r in found, found.get(r))
        return {r: self._bus_types[r][2] for r in ids if r in self._bus_types and self._bus_types[r][1]}

    async def headways(self, route_ids: Sequence[str]) -> HeadwayTable:
        now = time.monotonic()
        ids = sorted(set(route_ids))
        missing = [r for r in ids if r not in self._headways or self._headways[r][0] <= now]
        if missing:

            async def load(session: Any) -> list[HeadwayRow] | None:
                rows = await session.execute(HEADWAYS_SQL, {"ids": missing})
                return [row_from_mapping(dict(r._mapping)) for r in rows]

            found = await self._run("headways", load, None)
            if found is not None:
                by_route: dict[str, list[HeadwayRow]] = {r: [] for r in missing}
                for row in found:
                    by_route.setdefault(row.route_id, []).append(row)
                for r, rows in by_route.items():
                    self._headways[r] = (now + self.ttl_s, rows)
        return HeadwayTable(row for r in ids if r in self._headways for row in self._headways[r][1])

    async def auto_stand_distances(self, points: Sequence[Point]) -> list[float | None]:
        if not points:
            return []
        empty: list[float | None] = [None] * len(points)
        return await self._run("auto_stands", lambda s: query_nearest_stands(s, points), empty)

    async def walk_features(
        self, lines: Sequence[Sequence[Point]], radius_m: float = 25.0
    ) -> list[list[WalkFeature]]:
        if not lines:
            return []
        empty: list[list[WalkFeature]] = [[] for _ in lines]
        return await self._run("osm_features", lambda s: query_walk_features(s, lines, radius_m), empty)

    async def stop_points(self, stop_ids: Sequence[str]) -> dict[str, Point]:
        ids = sorted(set(stop_ids))
        if not ids:
            return {}

        async def load(session: Any) -> dict[str, Point]:
            rows = await session.execute(STOP_POINTS_SQL, {"ids": ids})
            return {str(r.stop_id): (float(r.lat), float(r.lon)) for r in rows}

        empty: dict[str, Point] = {}
        return await self._run("stops", load, empty)


_reference: DbReferenceData | None = None


def get_reference_data() -> DbReferenceData:
    global _reference
    if _reference is None:
        _reference = DbReferenceData()
    return _reference


# ---------------------------------------------------------------- in-memory implementation
def _point_to_line_m(p: Point, line: Sequence[Point]) -> float:
    """Distance from a point to a polyline (equirectangular projection; fine for tens of metres)."""
    import math

    if len(line) == 1:
        return haversine_m(*p, *line[0])
    lat0 = math.radians(p[0])
    kx, ky = METRES_PER_DEG * math.cos(lat0), METRES_PER_DEG
    px, py = p[1] * kx, p[0] * ky
    best = math.inf
    for (alat, alon), (blat, blon) in itertools.pairwise(line):
        ax, ay, bx, by = alon * kx, alat * ky, blon * kx, blat * ky
        dx, dy = bx - ax, by - ay
        seg = dx * dx + dy * dy
        t = 0.0 if seg == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg))
        best = min(best, math.hypot(px - (ax + t * dx), py - (ay + t * dy)))
    return best


@dataclass
class StaticReferenceData:
    """In-memory reference data. Features are points (lat, lon) with kind and tags."""

    events: Iterable[HolidayEvent] = ()
    headway_rows: Iterable[HeadwayRow] = ()
    route_bus_types: dict[str, str | None] = field(default_factory=dict)
    auto_stands: Sequence[Point] = ()
    features: Sequence[tuple[str, dict[str, str], float, float]] = ()
    stops: dict[str, Point] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self._calendar = HolidayCalendar(self.events)
        self._rows = list(self.headway_rows)

    async def calendar(self) -> HolidayCalendar:
        return self._calendar

    async def headways(self, route_ids: Sequence[str]) -> HeadwayTable:
        ids = set(route_ids)
        return HeadwayTable(r for r in self._rows if r.route_id in ids)

    async def bus_types(self, route_ids: Sequence[str]) -> dict[str, str | None]:
        return {r: self.route_bus_types[r] for r in route_ids if r in self.route_bus_types}

    async def auto_stand_distances(self, points: Sequence[Point]) -> list[float | None]:
        if not self.auto_stands:
            return [None] * len(points)
        return [round(min(haversine_m(*p, *s) for s in self.auto_stands), 1) for p in points]

    async def walk_features(
        self, lines: Sequence[Sequence[Point]], radius_m: float = 25.0
    ) -> list[list[WalkFeature]]:
        out: list[list[WalkFeature]] = []
        for line in lines:
            near = []
            for kind, tags, lat, lon in self.features:
                d = _point_to_line_m((lat, lon), line)
                if kind in WALK_FEATURE_KINDS and d <= radius_m:
                    near.append(WalkFeature(kind, dict(tags), round(d, 1)))
            out.append(near)
        return out

    async def stop_points(self, stop_ids: Sequence[str]) -> dict[str, Point]:
        return {i: self.stops[i] for i in stop_ids if i in self.stops}
