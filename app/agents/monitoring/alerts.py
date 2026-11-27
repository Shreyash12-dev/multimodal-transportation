"""Delay alerts for active bookings (Backend Guide §9 Agent 9 step 2; Frontend S13).

alert_for(booking, route_id, delay_min, now) -> AlertDraft | None
- Only a delay of ALERT_MIN_DELAY_MIN (5) or more counts, and only on a leg the user has not finished yet.
- The delay shown is rounded up to 5 minutes ("about 10 min late"), so a delay that creeps from 11 to 13 min
  does not alert again; the same message is never sent twice for one booking.
- suggested_action "rebook" when the delay threatens the user's deadline: scheduled arrival + delay after
  arrive_by. Otherwise no action (the trip still works). Without a deadline the alert only informs.
- The message is in the user's language (users.language; en / hi / mr templates in app/utils/i18n.py), with
  the
  route as the app shows it ("Bus 125", "बस 125").
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Final

from app.data.bookings import ActiveBooking
from app.schemas.journey import Journey, Leg
from app.utils.i18n import format_clock, lang_or_default, t
from app.utils.time import to_ist

ALERT_MIN_DELAY_MIN: Final = 5
DELAY_STEP_MIN: Final = 5
REBOOK: Final = "rebook"
DELAY: Final = "delay"


@dataclass(frozen=True)
class AlertDraft:
    booking_id: str
    user_id: str | None
    type: str
    message: str
    suggested_action: str | None
    title: str
    language: str


def shown_delay(delay_min: float) -> int:
    return int(math.ceil(delay_min / DELAY_STEP_MIN) * DELAY_STEP_MIN)


def route_label(leg: Leg | None, route_id: str, lang: str) -> str:
    if leg is None:
        return route_id.split(":", 1)[-1]
    short = leg.route_short_name or route_id.split(":", 1)[-1]
    return f"{t(f'mode.{leg.mode}', lang)} {short}"


def _leg_on(journey: Journey | None, route_id: str) -> Leg | None:
    if journey is None:
        return None
    return next((leg for leg in journey.legs if leg.route_id == route_id), None)


def alert_for(b: ActiveBooking, route_id: str, delay_min: float, now: datetime) -> AlertDraft | None:
    if delay_min < ALERT_MIN_DELAY_MIN:
        return None
    journey = Journey.model_validate(b.journey) if b.journey else None
    leg = _leg_on(journey, route_id)
    if leg is not None and leg.arrive + timedelta(minutes=delay_min) < now:
        return None  # the user is already past that leg
    lang = lang_or_default(b.language)
    delay = shown_delay(delay_min)
    label = route_label(leg, route_id, lang)
    arrival: datetime | None = journey.legs[-1].arrive if journey is not None else None
    threatened = (
        b.arrive_by is not None
        and arrival is not None
        and arrival + timedelta(minutes=delay_min) > b.arrive_by
    )
    if threatened:
        assert b.arrive_by is not None
        deadline = format_clock(to_ist(b.arrive_by), lang)
        message = t("alert.delay_rebook", lang, route=label, delay=delay, deadline=deadline)
    else:
        message = t("alert.delay", lang, route=label, delay=delay)
    return AlertDraft(
        booking_id=b.booking_id,
        user_id=b.user_id,
        type=DELAY,
        message=message,
        suggested_action=REBOOK if threatened else None,
        title=t("alert.title", lang),
        language=lang,
    )


def push_data(draft: AlertDraft, alert_id: str) -> dict[str, Any]:
    return {
        "type": draft.type,
        "booking_id": draft.booking_id,
        "alert_id": alert_id,
        "suggested_action": draft.suggested_action or "",
    }
