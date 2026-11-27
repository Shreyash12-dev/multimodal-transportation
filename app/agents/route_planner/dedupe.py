"""Remove journeys with the same ordered legs (Backend Guide §9 Agent 3 step 5).

Two journeys are the same when their ordered non-walk legs match on (mode, route_id, boarding stop, alighting
stop). Trip ids and times are NOT part of the key: OTP returns the 07:50, 08:05 and 08:20 runs of bus 125 as
three itineraries; they are one option with three departures. Walk legs are left out of the key (a different
footpath to the same stop is not a different option); walk-only journeys share the key ("walk",). Road legs
(auto / cab) are keyed by their endpoint stop, or their coordinates rounded to ~100 m.

The survivor is the earliest arrival (then less walking, then fewer transfers). The trips of the dropped
duplicates become `alternatives` on the survivor's first transit leg: the next departures at the same stop on
the same route, ascending, the survivor's own trip first (what Agent 6 needs).
"""

from __future__ import annotations

from collections.abc import Hashable, Iterable, Sequence

from app.schemas.journey import Journey, Leg, LegDeparture, LegEndpoint

TRANSIT = ("bus", "metro", "train")
MAX_ALTERNATIVES = 4


def _place_key(e: LegEndpoint) -> Hashable:
    if e.stop_id:
        return e.stop_id
    return (round(e.lat or 0.0, 3), round(e.lon or 0.0, 3))


def signature(journey: Journey) -> tuple[Hashable, ...]:
    parts: list[Hashable] = []
    for leg in journey.legs:
        if leg.mode == "walk":
            continue
        if leg.mode in TRANSIT:
            parts.append((leg.mode, leg.route_id, leg.from_.stop_id, leg.to.stop_id))
        else:
            parts.append((leg.mode, _place_key(leg.from_), _place_key(leg.to)))
    return tuple(parts) or ("walk",)


def walk_m(journey: Journey) -> float:
    return sum(leg.distance_m for leg in journey.legs if leg.mode == "walk")


def rank_key(journey: Journey) -> tuple[float, float, int, float]:
    return (
        journey.legs[-1].arrive.timestamp(),
        walk_m(journey),
        journey.transfers,
        journey.scheduled_total_min,
    )


def first_transit(journey: Journey) -> tuple[int, Leg] | None:
    for i, leg in enumerate(journey.legs):
        if leg.mode in TRANSIT:
            return i, leg
    return None


def own_departure(leg: Leg) -> LegDeparture:
    assert leg.trip_id is not None
    return LegDeparture(trip_id=leg.trip_id, depart=leg.depart, arrive=leg.arrive)


def merge_alternatives(
    journey: Journey, extra: Iterable[LegDeparture], limit: int = MAX_ALTERNATIVES
) -> Journey:
    """Add departures to the first transit leg's alternatives (unique trips, ascending, own trip kept)."""
    found = first_transit(journey)
    if found is None:
        return journey
    idx, leg = found
    by_trip: dict[str, LegDeparture] = {d.trip_id: d for d in (leg.alternatives or [])}
    own = own_departure(leg)
    by_trip.setdefault(own.trip_id, own)
    for d in extra:
        if d.depart >= leg.depart:
            by_trip.setdefault(d.trip_id, d)
    ordered = sorted(by_trip.values(), key=lambda d: d.depart)
    if own.trip_id not in {d.trip_id for d in ordered[:limit]}:
        ordered = [own, *[d for d in ordered if d.trip_id != own.trip_id]]
    new_leg = leg.model_copy(update={"alternatives": ordered[:limit]})
    legs = list(journey.legs)
    legs[idx] = new_leg
    return journey.model_copy(update={"legs": legs})


def dedupe(journeys: Sequence[Journey]) -> list[Journey]:
    """One journey per signature, best first within the group; duplicates feed alternatives."""
    groups: dict[tuple[Hashable, ...], list[Journey]] = {}
    for j in journeys:
        groups.setdefault(signature(j), []).append(j)
    out: list[Journey] = []
    for group in groups.values():
        group.sort(key=rank_key)
        best = group[0]
        extra: list[LegDeparture] = []
        for dup in group[1:]:
            found = first_transit(dup)
            if found:
                extra.append(own_departure(found[1]))
        out.append(merge_alternatives(best, extra) if first_transit(best) else best)
    return out
