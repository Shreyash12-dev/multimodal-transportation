"""What-If and latest safe departure (Doc 2 §5 Agent 6 (b), Backend Guide §9 Agent 6 steps 6-7).

What-if: the top journey is moved to each departure (offset 0 = leave now, +N minutes, "peak", "after_peak";
peak_hours.py per city) and the same models score it again at that time. All moved copies, together with the
latest-safe-departure candidates, go into ONE scoring call (one batch per model).

Moving a journey: while the later trips of its first transit leg are known (Leg.alternatives), the copy takes
the first one that someone leaving at that time can still reach, so a missed bus costs the wait for the next
one. The legs before it start when the traveller leaves (or just in time for that trip); that leg and the legs
after it move with the trip. Beyond the known trips, and for road or walk journeys, every leg shifts by the
same minutes: the same pattern later in the day. Either way the models see the new hour band, weather hour and
slack to the deadline. Later transfers are not re-planned.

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
from app.agents.route_planner.dedupe import first_transit
from app.schemas.agents import WhatIfOffset
from app.schemas.journey import Journey, Leg
from app.utils.i18n import t
from app.utils.time import add_minutes, minutes_between, to_ist

STEP_MIN: Final = 5.0
MAX_STEPS: Final = 24


def _shifted(leg: Leg, depart_min: float, arrive_min: float, **update: object) -> Leg:
    return leg.model_copy(
        update={
            "depart": add_minutes(leg.depart, depart_min),
            "arrive": add_minutes(leg.arrive, arrive_min),
            "alternatives": None,
            **update,
        }
    )


def shift_journey(journey: Journey, minutes: float, journey_id: str) -> Journey:
    """Every leg the same minutes later."""
    legs = [_shifted(leg, minutes, minutes) for leg in journey.legs]
    return journey.model_copy(update={"journey_id": journey_id, "legs": legs, "variant_of": None})


def _access_min(journey: Journey, boarding: int) -> float:
    """Minutes from leaving to standing at the first boarding stop: the legs before it and an auto's wait."""
    if boarding == 0:
        return 0.0
    out = minutes_between(journey.legs[0].depart, journey.legs[boarding - 1].arrive)
    first = journey.first_mile
    if first is not None and first.mode in ("auto", "cab"):
        out += first.wait_p50_min or 0.0
    return out


def move_journey(journey: Journey, minutes: float, now: datetime, journey_id: str) -> Journey:
    """The journey for someone leaving `minutes` after now (see the module docstring)."""
    found = first_transit(journey)
    if found is None or minutes <= 0:
        return shift_journey(journey, minutes, journey_id)
    boarding, ride = found
    leave = add_minutes(now, minutes)
    ready = add_minutes(leave, _access_min(journey, boarding))
    runs = [(ride.trip_id, ride.depart, ride.arrive)]
    for a in ride.alternatives or []:
        arrive = a.arrive or add_minutes(a.depart, minutes_between(ride.depart, ride.arrive))
        runs.append((a.trip_id, a.depart, arrive))
    run = next((r for r in sorted(runs, key=lambda r: r[1]) if r[1] >= ready), None)
    if run is None:  # past the last known trip
        return shift_journey(journey, minutes, journey_id)
    trip_id, depart, arrive = run
    to_depart = minutes_between(ride.depart, depart)
    to_arrive = minutes_between(ride.arrive, arrive)
    before = max(to_depart, minutes_between(journey.legs[0].depart, leave))
    legs = [_shifted(leg, before, before) for leg in journey.legs[:boarding]]
    legs.append(_shifted(ride, to_depart, to_arrive, trip_id=trip_id))
    legs += [_shifted(leg, to_arrive, to_arrive) for leg in journey.legs[boarding + 1 :]]
    return journey.model_copy(update={"journey_id": journey_id, "legs": legs, "variant_of": None})


def extra_wait_min(journey: Journey, moved: Journey, minutes: float, now: datetime) -> float:
    """Minutes the moved copy keeps the traveller waiting to set out, beyond what leaving now does. The scored
    trip time starts at the first leg, so this is added to it."""
    waits = minutes_between(add_minutes(now, minutes), moved.legs[0].depart)
    return max(0.0, waits - max(0.0, minutes_between(now, journey.legs[0].depart)))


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
