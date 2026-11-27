"""Per-city peak windows for the What-If offsets (Backend Guide §9 Agent 6 step 6).

The windows are the stubs' weekday commuter peaks (app/stubs/_common.PEAK_WINDOWS: Pune 08:00-11:00 and
17:30-20:30, Mumbai 07:30-10:30 and 17:30-21:00, Nashik 08:30-10:30 and 17:30-19:30), so the what-if "peak"
row is scored in the same hour band the models call peak.

peak        the departure at the start of the current or next peak window (now, when already inside one)
after_peak  the end of that same window
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from app.stubs._common import PEAK_WINDOWS
from app.utils.time import IST, to_ist

SEARCH_DAYS = 3


def windows_on(city: str, day: date) -> list[tuple[datetime, datetime]]:
    return [
        (datetime.combine(day, start, IST), datetime.combine(day, end, IST))
        for start, end in PEAK_WINDOWS.get(city, PEAK_WINDOWS["pune"])
    ]


def current_or_next_window(city: str, when: datetime) -> tuple[datetime, datetime]:
    """The peak window that contains `when`, else the next one (today or the following days)."""
    local = to_ist(when)
    for offset in range(SEARCH_DAYS):
        for start, end in windows_on(city, local.date() + timedelta(days=offset)):
            if end > local:
                return start, end
    raise ValueError(f"no peak window configured for {city}")  # unreachable with PEAK_WINDOWS filled


def is_peak(city: str, when: datetime) -> bool:
    start, end = current_or_next_window(city, when)
    return start <= to_ist(when) < end


def peak_departure(city: str, now: datetime) -> datetime:
    start, _ = current_or_next_window(city, now)
    return max(to_ist(now), start)


def after_peak_departure(city: str, now: datetime) -> datetime:
    _, end = current_or_next_window(city, now)
    return end
