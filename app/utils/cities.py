"""(+) Everything that differs between Pune, Mumbai and Nashik, in one place (Phase 15).

Boxes, map centres, weekday peaks, OTP feed ids, the metro / train crowd rule tables and the places
autos may not run. Data that is typed from notices or lists stays data: fares (processed/fare_rules.csv,
fare_rules), traffic corridors (worker/corridors.json), gazetteer, holidays and auto stands (Postgres).

Standard library only: app/stubs and ml-serving import this. data_download/_dl.py keeps its own copy of
the boxes (it runs in Colab without the app); tests/unit/test_cities.py keeps the two equal.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import time
from typing import Final

Point = tuple[float, float]  # (lat, lon)
# hour band (peak / shoulder / offpeak / night) -> (crowd_score, seat_chance)
CrowdTable = Mapping[str, tuple[float, float]]


@dataclass(frozen=True)
class CityConfig:
    key: str
    name: str
    prefix: str
    bbox: tuple[float, float, float, float]  # min_lon, min_lat, max_lon, max_lat (osmium -b order)
    center: Point  # default map centre, weather point
    peak_windows: tuple[tuple[time, time], ...]  # weekday commuter peaks, local time
    bus_feed: str  # OTP feed id of the city bus operator
    feeds: tuple[str, ...]  # every OTP feed id of the city (routing/<city>/build-config.json)
    rail_crowd: Mapping[str, CrowdTable]  # O6 rule for metro / train legs
    # Query local trains and metro separately, so one cannot hide the other (route planner).
    separate_rail_search: bool = False
    # Route planner time budget when the city needs more than OTP_TIMEOUT_MS (0 = the setting).
    planner_budget_ms: int = 0
    no_auto_zones: tuple[tuple[Point, ...], ...] = ()  # polygons autos may not enter


# O6 defaults (Backend Guide §10.3: the crowd model is per bus; metro and rail legs use a rule by
# mode and hour)
METRO_CROWD: Final[CrowdTable] = {
    "peak": (0.65, 0.25),
    "shoulder": (0.50, 0.45),
    "offpeak": (0.30, 0.75),
    "night": (0.15, 0.90),
}
TRAIN_CROWD: Final[CrowdTable] = {
    "peak": (0.85, 0.08),
    "shoulder": (0.65, 0.25),
    "offpeak": (0.45, 0.50),
    "night": (0.25, 0.80),
}
# Mumbai suburban trains and metro are far fuller than elsewhere (rule of thumb, not measured).
MUMBAI_TRAIN_CROWD: Final[CrowdTable] = {
    "peak": (0.97, 0.02),
    "shoulder": (0.85, 0.08),
    "offpeak": (0.60, 0.30),
    "night": (0.30, 0.70),
}
MUMBAI_METRO_CROWD: Final[CrowdTable] = {
    "peak": (0.82, 0.10),
    "shoulder": (0.62, 0.30),
    "offpeak": (0.40, 0.60),
    "night": (0.18, 0.88),
}

# Auto-rickshaws may not run in Mumbai's island city (south of Mahim creek and Sion). Approximate outline.
MUMBAI_ISLAND_CITY: Final[tuple[Point, ...]] = (
    (19.0480, 72.7700),
    (19.0480, 72.8380),  # Mahim causeway
    (19.0455, 72.8550),  # Mithi river, Dharavi
    (19.0465, 72.8700),  # Sion
    (19.0350, 72.8800),  # Wadala salt pans
    (19.0050, 72.8750),  # Sewri
    (18.9500, 72.8650),  # docks
    (18.8900, 72.8450),  # off Colaba
    (18.8900, 72.7700),
)

CITIES: Final[dict[str, CityConfig]] = {
    "pune": CityConfig(
        key="pune",
        name="Pune",
        prefix="PUN",
        bbox=(73.70, 18.40, 74.05, 18.70),
        center=(18.5204, 73.8567),
        peak_windows=((time(8, 0), time(11, 0)), (time(17, 30), time(20, 30))),
        bus_feed="PMPML",
        feeds=("PMPML", "PUNEMETRO", "PUNERAIL"),
        rail_crowd={"metro": METRO_CROWD, "train": TRAIN_CROWD},
    ),
    "mumbai": CityConfig(
        key="mumbai",
        name="Mumbai",
        prefix="MUM",
        # widened in Phase 15 to hold Kalyan (73.13) and Bhayandar (19.31)
        bbox=(72.77, 18.89, 73.15, 19.32),
        center=(19.0760, 72.8777),
        peak_windows=((time(7, 30), time(10, 30)), (time(17, 30), time(21, 0))),
        bus_feed="BEST",
        feeds=("BEST", "MUMBAIMETRO", "MUMBAIRAIL"),
        rail_crowd={"metro": MUMBAI_METRO_CROWD, "train": MUMBAI_TRAIN_CROWD},
        separate_rail_search=True,
        # more queries (train and metro apart) over denser timetables: 380-470 ms warm, up to about 690 ms
        planner_budget_ms=800,
        no_auto_zones=(MUMBAI_ISLAND_CITY,),
    ),
    "nashik": CityConfig(
        key="nashik",
        name="Nashik",
        prefix="NSK",
        bbox=(73.68, 19.92, 73.90, 20.08),
        center=(19.9975, 73.7898),
        peak_windows=((time(8, 30), time(10, 30)), (time(17, 30), time(19, 30))),
        bus_feed="NASHIK",
        feeds=("NASHIK", "NASHIKRAIL"),
        rail_crowd={"metro": METRO_CROWD, "train": TRAIN_CROWD},
    ),
}
DEFAULT_CITY: Final = "pune"
FEED_CITY: Final[dict[str, str]] = {feed: c.key for c in CITIES.values() for feed in c.feeds}


def config(city: str) -> CityConfig:
    """The city's settings; an unknown key gets the default city's."""
    return CITIES.get(city, CITIES[DEFAULT_CITY])


def in_polygon(lat: float, lon: float, polygon: Sequence[Point]) -> bool:
    """Even-odd ray cast (flat earth is fine at city scale)."""
    inside = False
    j = len(polygon) - 1
    for i, (yi, xi) in enumerate(polygon):
        yj, xj = polygon[j]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def auto_allowed(city: str, *points: Point) -> bool:
    """False when any of the points lies where autos may not run in that city."""
    zones = config(city).no_auto_zones
    return not any(in_polygon(lat, lon, zone) for lat, lon in points for zone in zones)
