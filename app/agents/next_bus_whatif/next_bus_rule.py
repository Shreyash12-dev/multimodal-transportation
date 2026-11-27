"""Take-now / wait rule (Doc 2 §5 Agent 6, Backend Guide §9 Agent 6 steps 3-4). Code, never the LLM.

    IF bus1.crowd is High
    AND bus2.crowd is at least one level lower
    AND extra_wait_min <= max_extra_wait_min            (MAX_EXTRA_WAIT_MIN, default 10)
    AND p_on_time_if_wait >= constraints.min_p_on_time  (passes when there is no threshold: no deadline)
    AND the hard constraints still hold after waiting:  p50 arrival with bus2 <= arrive_by,
                                                        cost with bus2 <= max_cost_inr
    AND weights.crowd >= CROWD_WEIGHT_THRESHOLD         (0.15: the user cares about comfort)
    THEN decision = wait ELSE decision = take_now

bus1 is the first bus the user can catch, bus2 the one after it. The checks run in the order above and the
first one that fails gives the rule code (for logs and tests); the agent reports reason_code
"estimate_from_schedule" instead when live bus positions are missing.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Final, Literal

from app.schemas.common import CROWD_ORDER
from app.utils.time import minutes_between

WAIT: Final = "next_bus_less_crowded"
NO_NEXT_BUS: Final = "no_next_bus"
FIRST_NOT_CROWDED: Final = "first_bus_not_crowded"
NEXT_NOT_LESS_CROWDED: Final = "next_bus_not_less_crowded"
WAIT_TOO_LONG: Final = "wait_too_long"
LOW_ON_TIME_IF_WAIT: Final = "low_on_time_prob_if_wait"
TOO_LATE_IF_WAIT: Final = "too_late_if_wait"
OVER_BUDGET_IF_WAIT: Final = "over_budget_if_wait"
CROWD_NOT_PRIORITY: Final = "crowd_not_priority"


@dataclass(frozen=True)
class BusOption:
    trip_id: str
    depart: datetime  # at the boarding stop (scheduled + live delay when known)
    crowd_level: str
    seat_chance: float
    p_on_time: float  # if the user takes this bus
    arrival_p50: datetime | None  # at the destination if the user takes this bus
    cost_inr: float


@dataclass(frozen=True)
class RuleResult:
    decision: Literal["wait", "take_now"]
    extra_wait_min: float
    rule_code: str
    p_on_time_if_wait: float | None


def decide(
    buses: Sequence[BusOption],
    *,
    max_extra_wait_min: float,
    min_p_on_time: float | None,
    crowd_weight: float,
    crowd_weight_threshold: float,
    arrive_by: datetime | None = None,
    max_cost_inr: float | None = None,
) -> RuleResult:
    if len(buses) < 2:
        return RuleResult("take_now", 0.0, NO_NEXT_BUS, None)
    bus1, bus2 = buses[0], buses[1]
    extra = max(0.0, minutes_between(bus1.depart, bus2.depart))
    p_wait = bus2.p_on_time

    def take(code: str) -> RuleResult:
        return RuleResult("take_now", 0.0, code, p_wait)

    if bus1.crowd_level != "High":
        return take(FIRST_NOT_CROWDED)
    if CROWD_ORDER[bus2.crowd_level] > CROWD_ORDER[bus1.crowd_level] - 1:
        return take(NEXT_NOT_LESS_CROWDED)
    if extra > max_extra_wait_min:
        return take(WAIT_TOO_LONG)
    if min_p_on_time is not None and p_wait < min_p_on_time:
        return take(LOW_ON_TIME_IF_WAIT)
    if arrive_by is not None and bus2.arrival_p50 is not None and bus2.arrival_p50 > arrive_by:
        return take(TOO_LATE_IF_WAIT)
    if max_cost_inr is not None and bus2.cost_inr > max_cost_inr:
        return take(OVER_BUDGET_IF_WAIT)
    if crowd_weight < crowd_weight_threshold:
        return take(CROWD_NOT_PRIORITY)
    return RuleResult("wait", round(extra, 1), WAIT, p_wait)
