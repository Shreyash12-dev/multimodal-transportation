"""Walking distance and time for first, last and transfer walks (Backend Guide §9 Agent 4 step 1).

The walk distance is OTP's street-network distance of the walk leg (OSM footpaths). A leg without one (0 m,
e.g. built by hand) uses the straight-line distance between its ends x DETOUR_FACTOR; stop-only ends are
located from the stops table (PostGIS) first. Walking time = distance / WALK_SPEED_M_PER_MIN (80 m/min),
the same rule as the aggregate (Backend Guide §10.3).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final

from app.core.config import get_settings
from app.schemas.journey import Leg, LegEndpoint
from app.utils.geo import haversine_m

DETOUR_FACTOR: Final = 1.3  # street distance / straight line for short urban walks

Point = tuple[float, float]


def endpoint_point(ep: LegEndpoint, stop_points: Mapping[str, Point] | None = None) -> Point | None:
    if ep.lat is not None and ep.lon is not None:
        return ep.lat, ep.lon
    if ep.stop_id and stop_points and ep.stop_id in stop_points:
        return stop_points[ep.stop_id]
    return None


def leg_line(leg: Leg, stop_points: Mapping[str, Point] | None = None) -> list[Point]:
    """The leg's path: its polyline, else its two ends (empty when neither end is located)."""
    if leg.polyline and len(leg.polyline) >= 2:
        return [(p.lat, p.lon) for p in leg.polyline]
    ends = [endpoint_point(leg.from_, stop_points), endpoint_point(leg.to, stop_points)]
    return [p for p in ends if p is not None]


def walk_distance_m(leg: Leg, stop_points: Mapping[str, Point] | None = None) -> float:
    if leg.distance_m > 0:
        return float(leg.distance_m)
    a, b = endpoint_point(leg.from_, stop_points), endpoint_point(leg.to, stop_points)
    if a is None or b is None:
        return 0.0
    return round(haversine_m(*a, *b) * DETOUR_FACTOR)


def walk_minutes(distance_m: float) -> float:
    return round(distance_m / get_settings().WALK_SPEED_M_PER_MIN, 1)
