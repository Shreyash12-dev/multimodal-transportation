"""Distance and coordinate helpers (pure Python, no GIS dependency) and PostGIS helpers.

haversine_m is accurate to well under 1% at city scale. GridIndex answers "what is near this point" over a few
thousand points (stops, POIs, auto stands) without PostGIS, for loaders and in-memory lookups; the API uses
PostGIS (ST_DWithin / KNN) once data is in the database: ewkt_point / ewkt_linestring build the geometry
literals those queries take (app/data/reference.py), always SRID 4326 with lon before lat.
Polylines: Google encoded polyline format (OTP legGeometry), precision 5.
"""

from __future__ import annotations

import itertools
import math
from collections import defaultdict
from collections.abc import Iterable
from typing import Generic, TypeVar

EARTH_RADIUS_M = 6_371_000.0
T = TypeVar("T")


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(min(1.0, a)))


def round_coord(value: float, ndigits: int = 3) -> float:
    """Logged coordinates are rounded to 3 decimals (~100 m) for privacy (CLAUDE.md rule 10)."""
    return round(value, ndigits)


class GridIndex(Generic[T]):
    """Bucket points into ~cell_m squares; near() checks only neighbouring cells."""

    def __init__(self, items: Iterable[tuple[float, float, T]], cell_m: float = 500.0) -> None:
        self.cell_deg = cell_m / 111_000.0
        self._cells: dict[tuple[int, int], list[tuple[float, float, T]]] = defaultdict(list)
        self._n = 0
        for lat, lon, item in items:
            self._cells[self._key(lat, lon)].append((lat, lon, item))
            self._n += 1

    def __len__(self) -> int:
        return self._n

    def _key(self, lat: float, lon: float) -> tuple[int, int]:
        return math.floor(lat / self.cell_deg), math.floor(lon / self.cell_deg)

    def near(self, lat: float, lon: float, radius_m: float) -> list[tuple[float, T]]:
        """(distance_m, item) within radius_m, nearest first."""
        reach = math.ceil(radius_m / (self.cell_deg * 111_000.0 * max(0.2, math.cos(math.radians(lat)))))
        ci, cj = self._key(lat, lon)
        found: list[tuple[float, T]] = []
        for i in range(ci - reach, ci + reach + 1):
            for j in range(cj - reach, cj + reach + 1):
                for plat, plon, item in self._cells.get((i, j), ()):
                    d = haversine_m(lat, lon, plat, plon)
                    if d <= radius_m:
                        found.append((d, item))
        found.sort(key=lambda x: x[0])
        return found

    def nearest(self, lat: float, lon: float, max_m: float = 2000.0) -> tuple[float, T] | None:
        hits = self.near(lat, lon, max_m)
        return hits[0] if hits else None


# min_lon, min_lat, max_lon, max_lat (same boxes as data_download/_dl.py CITY_BBOX)
CITY_BBOX: dict[str, tuple[float, float, float, float]] = {
    "pune": (73.70, 18.40, 74.05, 18.70),
    "mumbai": (72.77, 18.89, 73.13, 19.30),
    "nashik": (73.68, 19.92, 73.90, 20.08),
}
CITY_CENTER: dict[str, tuple[float, float]] = {
    "pune": (18.5204, 73.8567),
    "mumbai": (19.0760, 72.8777),
    "nashik": (19.9975, 73.7898),
}


CITY_NAMES: dict[str, str] = {"pune": "Pune", "mumbai": "Mumbai", "nashik": "Nashik"}


def city_containing(lat: float, lon: float) -> str | None:
    """City whose bounding box contains the point, or None (outside the service area)."""
    for city, (min_lon, min_lat, max_lon, max_lat) in CITY_BBOX.items():
        if min_lat <= lat <= max_lat and min_lon <= lon <= max_lon:
            return city
    return None


def city_for_point(lat: float, lon: float) -> str:
    """City whose box contains the point, else the nearest city centre."""
    for city, (min_lon, min_lat, max_lon, max_lat) in CITY_BBOX.items():
        if min_lat <= lat <= max_lat and min_lon <= lon <= max_lon:
            return city
    return min(CITY_CENTER, key=lambda c: haversine_m(lat, lon, *CITY_CENTER[c]))


def decode_polyline(encoded: str, precision: int = 5) -> list[tuple[float, float]]:
    """Google encoded polyline (OTP legGeometry.points) -> [(lat, lon), ...]."""
    coords: list[tuple[float, float]] = []
    index = lat = lon = 0
    factor = 10**precision
    while index < len(encoded):
        for is_lon in (False, True):
            shift = result = 0
            while True:
                b = ord(encoded[index]) - 63
                index += 1
                result |= (b & 0x1F) << shift
                shift += 5
                if b < 0x20:
                    break
            delta = ~(result >> 1) if result & 1 else result >> 1
            if is_lon:
                lon += delta
            else:
                lat += delta
        coords.append((lat / factor, lon / factor))
    return coords


def thin_polyline(
    points: list[tuple[float, float]], min_spacing_m: float = 30.0
) -> list[tuple[float, float]]:
    """Drop points closer than min_spacing_m to the last kept one (always keeps both ends)."""
    if len(points) <= 2:
        return list(points)
    kept = [points[0]]
    for p in points[1:-1]:
        if haversine_m(*kept[-1], *p) >= min_spacing_m:
            kept.append(p)
    kept.append(points[-1])
    return kept


def encode_polyline(points: Iterable[tuple[float, float]], precision: int = 5) -> str:
    """[(lat, lon), ...] -> Google encoded polyline (inverse of decode_polyline)."""
    factor = 10**precision
    out: list[str] = []
    prev_lat = prev_lon = 0
    for lat, lon in points:
        ilat, ilon = round(lat * factor), round(lon * factor)
        for delta in (ilat - prev_lat, ilon - prev_lon):
            value = ~(delta << 1) if delta < 0 else delta << 1
            while value >= 0x20:
                out.append(chr((0x20 | (value & 0x1F)) + 63))
                value >>= 5
            out.append(chr(value + 63))
        prev_lat, prev_lon = ilat, ilon
    return "".join(out)


def polyline_length_m(points: list[tuple[float, float]]) -> float:
    return sum(haversine_m(*a, *b) for a, b in itertools.pairwise(points))


# ---------------------------------------------------------------- PostGIS helpers
def ewkt_point(lat: float, lon: float) -> str:
    """EWKT for ST_GeomFromEWKT: SRID=4326;POINT(lon lat)."""
    return f"SRID=4326;POINT({lon:.6f} {lat:.6f})"


def ewkt_linestring(points: list[tuple[float, float]]) -> str:
    """EWKT linestring; a single point is repeated so PostGIS accepts it."""
    if not points:
        raise ValueError("linestring needs at least one point")
    pts = points if len(points) > 1 else [points[0], points[0]]
    return "SRID=4326;LINESTRING(" + ", ".join(f"{lon:.6f} {lat:.6f}" for lat, lon in pts) + ")"
