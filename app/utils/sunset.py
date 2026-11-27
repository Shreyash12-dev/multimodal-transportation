"""(+) Sunrise and sunset per city for night mode and the safety stub (Backend Guide §10.3).

NOAA solar position approximation (accurate to about a minute at these latitudes). Standard library
only, because app/stubs uses it and the stubs also run inside the ml-serving image.
"""

from __future__ import annotations

import math
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from typing import Final

from app.utils.time import IST

CITY_CENTERS: Final[dict[str, tuple[float, float]]] = {
    "pune": (18.5204, 73.8567),
    "mumbai": (19.0760, 72.8777),
    "nashik": (19.9975, 73.7898),
}
_ZENITH_DEG: Final = 90.833  # official sunrise/sunset (refraction + solar disc)


def _sun_event_utc_min(day: date, lat: float, lon: float, rising: bool) -> float:
    """Minutes after UTC midnight of the sunrise (rising=True) or sunset."""
    n = day.timetuple().tm_yday
    gamma = 2 * math.pi / 365 * (n - 1)
    eqtime = 229.18 * (
        0.000075
        + 0.001868 * math.cos(gamma)
        - 0.032077 * math.sin(gamma)
        - 0.014615 * math.cos(2 * gamma)
        - 0.040849 * math.sin(2 * gamma)
    )
    decl = (
        0.006918
        - 0.399912 * math.cos(gamma)
        + 0.070257 * math.sin(gamma)
        - 0.006758 * math.cos(2 * gamma)
        + 0.000907 * math.sin(2 * gamma)
        - 0.002697 * math.cos(3 * gamma)
        + 0.00148 * math.sin(3 * gamma)
    )
    lat_r = math.radians(lat)
    cos_ha = math.cos(math.radians(_ZENITH_DEG)) / (math.cos(lat_r) * math.cos(decl)) - math.tan(
        lat_r
    ) * math.tan(decl)
    ha = math.degrees(math.acos(max(-1.0, min(1.0, cos_ha))))
    return 720 - 4 * (lon + (ha if rising else -ha)) - eqtime


@lru_cache(maxsize=4096)
def sun_times(lat: float, lon: float, day: date) -> tuple[datetime, datetime]:
    """(sunrise, sunset) in IST for a point and a local date (India: both fall on the same UTC date)."""
    midnight_utc = datetime(day.year, day.month, day.day, tzinfo=UTC)
    rise = midnight_utc + timedelta(minutes=_sun_event_utc_min(day, lat, lon, True))
    sett = midnight_utc + timedelta(minutes=_sun_event_utc_min(day, lat, lon, False))
    return rise.astimezone(IST), sett.astimezone(IST)


def city_sun_times(city: str, day: date) -> tuple[datetime, datetime]:
    lat, lon = CITY_CENTERS.get(city, CITY_CENTERS["pune"])
    return sun_times(lat, lon, day)


def is_night(city: str, when: datetime) -> bool:
    """True after sunset or before sunrise (local IST time) in the given city."""
    local = when.astimezone(IST)
    rise, sett = city_sun_times(city, local.date())
    return local < rise or local >= sett


def sunset(city: str, day: date) -> datetime:
    """Sunset in IST for a city and local date."""
    return city_sun_times(city, day)[1]


def night_mode_active(city: str, when: datetime, override: bool | None = None) -> bool:
    """Night mode (Backend Guide §10.3): the user's ui_overrides.night_mode when given, else after sunset
    (or before sunrise) in the city. The safety model still receives the real time of day."""
    return override if override is not None else is_night(city, when)
