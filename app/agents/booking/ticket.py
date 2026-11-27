"""Demo ticket (Doc 2 §5 Agent 8, Backend Guide §9 Agent 8).

booking_id   b_ + 8 random hex characters
qr_payload   TKT|booking_id|journey_id
valid_from   first departure - VALID_FROM_BEFORE_MIN (10 min): the user can show it while walking to the stop
valid_to     arrival + margin. The margin covers the late tail:
             max(VALID_TO_MIN_MARGIN_MIN (30), time_min_p90 -
             scheduled minutes) + VALID_TO_MIN_MARGIN_MIN, so a delayed trip is still covered
             (demo journey 07:40-08:35 with a 10 min late tail: valid 07:30-09:35).
Both are rounded outwards to whole minutes.
phase        upcoming before valid_from, active until valid_to, then past.
"""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta
from typing import Final, Literal

from app.schemas.journey import Journey
from app.utils.time import minutes_between

VALID_FROM_BEFORE_MIN: Final = 10
VALID_TO_MIN_MARGIN_MIN: Final = 30

Phase = Literal["upcoming", "active", "past"]


def new_booking_id() -> str:
    return f"b_{secrets.token_hex(4)}"


def qr_payload(booking_id: str, journey_id: str) -> str:
    return f"TKT|{booking_id}|{journey_id}"


def validity(journey: Journey, time_min_p90: float | None = None) -> tuple[datetime, datetime]:
    start, end = journey.legs[0].depart, journey.legs[-1].arrive
    late_tail = 0.0
    if time_min_p90 is not None:
        late_tail = max(0.0, time_min_p90 - minutes_between(start, end))
    margin = max(VALID_TO_MIN_MARGIN_MIN, late_tail) + VALID_TO_MIN_MARGIN_MIN
    valid_from = (start - timedelta(minutes=VALID_FROM_BEFORE_MIN)).replace(second=0, microsecond=0)
    valid_to = end + timedelta(minutes=margin)
    if valid_to.second or valid_to.microsecond:  # whole minutes on the ticket, rounded outwards
        valid_to = valid_to.replace(second=0, microsecond=0) + timedelta(minutes=1)
    return valid_from, valid_to


def phase(valid_from: datetime, valid_to: datetime, now: datetime) -> Phase:
    if now < valid_from:
        return "upcoming"
    return "active" if now <= valid_to else "past"
