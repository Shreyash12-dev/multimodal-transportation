"""What-If and latest safe departure (Doc 2 §5 Agent 6 (b), Backend Guide §9 Agent 6 steps 6-7).

What-if: the top journey is moved to each departure (offset 0 = leave now, +N minutes, "peak", "after_peak";
peak_hours.py per city) and the same models score it again at that time. All moved copies, together with the
latest-safe-departure candidates, go into ONE scoring call (one batch per model).

Moving a journey shifts every leg by the same minutes. With the headway-based timetables this is the same
trip pattern later in the day; the models see the new hour band, weather hour and slack to the deadline.

Latest safe departure (only with arrive_by and min_p_on_time): candidate departures from the latest one that
can still arrive on time on p50 (arrive_by - time_min_p50) back to now, in STEP_MIN steps (wider steps when
the window is long, at most MAX_STEPS candidates). Stepping back from the latest, the first candidate whose
p_on_time meets min_p_on_time is the answer; none -> null.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from app.agents.next_bus_whatif import peak_hours
from app.schemas.agents import WhatIfOffset
from app.schemas.journey import Journey
from app.utils.i18n import t
from app.utils.time import add_minutes, minutes_between, to_ist

STEP_MIN: Final = 5.0
MAX_STEPS: Final = 24


def shift_journey(journey: Journey, minutes: float, journey_id: str) -> Journey:
    legs = [
        leg.model_copy(
            update={
                "depart": add_minutes(leg.depart, minutes),
                "arrive": add_minutes(leg.arrive, minutes),
                "alternatives": None,
            }
        )
        for leg in journey.legs
    ]
    return journey.model_copy(update={"journey_id": journey_id, "legs": legs, "variant_of": None})


@dataclass(frozen=True)
class Offset:
    label: str
    delta_min: float  # minutes after now

    def depart(self, now: datetime) -> datetime:
        return to_ist(add_minutes(now, self.delta_min)).replace(second=0, microsecond=0)


def offsets_for(city: str, now: datetime, offsets: Sequence[WhatIfOffset], lang: str) -> list[Offset]:
    out: list[Offset] = []
    for o in offsets:
        if o == "peak":
            out.append(
                Offset(t("whatif.peak", lang), minutes_between(now, peak_hours.peak_departure(city, now)))
            )
        elif o == "after_peak":
            delta = minutes_between(now, peak_hours.after_peak_departure(city, now))
            out.append(Offset(t("whatif.after_peak", lang), delta))
        elif o == 0:
            out.append(Offset(t("whatif.now", lang), 0.0))
        else:
            out.append(Offset(t("whatif.offset", lang, n=int(o)), float(o)))
    return out


def safe_candidates(now: datetime, arrive_by: datetime, time_p50: float) -> list[float]:
    """Departure offsets (minutes after now) to test, latest first, ending at 0."""
    latest = minutes_between(now, arrive_by) - time_p50
    if latest <= 0:
        return [0.0]
    step = max(STEP_MIN, math.ceil(latest / MAX_STEPS / STEP_MIN) * STEP_MIN)
    first = math.floor(latest / step) * step
    out = [first - k * step for k in range(int(first // step) + 1)]
    return [*out, 0.0] if out[-1] > 0 else out


def latest_safe(candidates: Sequence[float], p_on_time: Sequence[float], min_p: float) -> float | None:
    """The first candidate (latest first) whose p_on_time meets min_p."""
    for delta, p in zip(candidates, p_on_time, strict=True):
        if p >= min_p:
            return delta
    return None
