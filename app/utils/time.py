"""IST time helpers. Every time in the system is ISO 8601 with the +05:30 offset (CLAUDE.md rule 5).

All helpers work on aware datetimes; naive ones are rejected by to_ist (never guess a timezone).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Final

IST_OFFSET: Final = timedelta(hours=5, minutes=30)
IST: Final = timezone(IST_OFFSET, "IST")


def now_ist() -> datetime:
    return datetime.now(IST)


def is_ist(dt: datetime) -> bool:
    return dt.tzinfo is not None and dt.utcoffset() == IST_OFFSET


def to_ist(dt: datetime) -> datetime:
    """Convert an aware datetime to IST. Naive datetimes are rejected (never guess a timezone)."""
    if dt.tzinfo is None:
        raise ValueError("naive datetime: timezone required")
    return dt.astimezone(IST)


def iso_ist(dt: datetime) -> str:
    """Format as ISO 8601 with +05:30, seconds precision."""
    return to_ist(dt).isoformat(timespec="seconds")


def minutes_between(start: datetime, end: datetime) -> float:
    """end - start in minutes (negative when end is earlier)."""
    return (end - start).total_seconds() / 60.0


def add_minutes(dt: datetime, minutes: float) -> datetime:
    return dt + timedelta(minutes=minutes)


def floor_to_minutes(dt: datetime, step_min: int) -> datetime:
    """Start of the step_min slot that contains dt, in IST (e.g. 15-minute slots for the traffic cache)."""
    if step_min <= 0 or 60 % step_min:
        raise ValueError("step_min must divide 60")
    local = to_ist(dt)
    return local.replace(minute=local.minute - local.minute % step_min, second=0, microsecond=0)


def local_hour(dt: datetime) -> int:
    """Hour of day in IST (cache keys crowd:/safety: use it)."""
    return to_ist(dt).hour
