"""IST time helpers. Every time in the system is ISO 8601 with the +05:30 offset (CLAUDE.md rule 5)."""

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
