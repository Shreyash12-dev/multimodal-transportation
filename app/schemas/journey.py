"""Leg and Journey (Doc 2 §4) with Agent 4 enrichment and O3 display fields."""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from app.schemas.common import (
    TRANSIT_MODES,
    City,
    Contract,
    ISTDatetime,
    JourneyId,
    LatLon,
    Mode,
    NonNegFloat,
    PrefixedId,
    Probability,
    city_from_id,
)
from app.schemas.scoring import Accessibility


class LegEndpoint(Contract):
    """A leg's from/to: a stop (stop_id) or a point (lat/lon).

    On stops, stop_name/lat/lon are the O3 display fields.
    """

    name: str | None = None
    stop_id: PrefixedId | None = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    stop_name: str | None = None

    @model_validator(mode="after")
    def _located(self) -> LegEndpoint:
        if (self.lat is None) != (self.lon is None):
            raise ValueError("lat and lon must be given together")
        if self.stop_id is None and self.lat is None:
            raise ValueError("endpoint needs stop_id or lat/lon")
        return self


class LegDeparture(Contract):
    """(+) One departure of the same route from the same boarding stop (Agent 3 -> Agent 6 next-bus)."""

    trip_id: PrefixedId
    depart: ISTDatetime
    arrive: ISTDatetime | None = None  # at the leg's alighting stop


class Leg(Contract):
    leg_id: str = Field(min_length=1)
    mode: Mode
    route_id: PrefixedId | None = None
    trip_id: PrefixedId | None = None
    from_: LegEndpoint = Field(alias="from")
    to: LegEndpoint
    depart: ISTDatetime
    arrive: ISTDatetime
    distance_m: NonNegFloat
    stop_sequence: int | None = Field(default=None, ge=0)
    stops_total: int | None = Field(default=None, ge=1)
    route_short_name: str | None = None  # O3 display
    # (+) transit legs only: stops passed between from and to (display, per-stop scoring)
    intermediate_stops: list[LegEndpoint] | None = None
    # (+) first transit leg of the best options: the next departures at the boarding stop on the same route,
    # ascending, the leg's own trip first (Agent 6 compares them). Doc 2 Agent 3 rule "next 3 departures".
    alternatives: list[LegDeparture] | None = None
    # O3 display + scoring: thinned path of walk / auto / cab legs (safety of the segment, accessibility)
    polyline: list[LatLon] | None = None
    # (+) Agent 4: step_free / footpath_quality of this leg (walk legs: OSM tags; metro: stations step-free)
    accessibility: Accessibility | None = None

    @model_validator(mode="after")
    def _consistent(self) -> Leg:
        if self.arrive < self.depart:
            raise ValueError("arrive is before depart")
        if self.mode in TRANSIT_MODES and (self.route_id is None or self.trip_id is None):
            raise ValueError(f"{self.mode} leg needs route_id and trip_id")
        return self

    def prefixed_ids(self) -> list[str]:
        ids = [self.route_id, self.trip_id, self.from_.stop_id, self.to.stop_id]
        return [i for i in ids if i is not None]


class MileSegment(Contract):
    """first_mile / last_mile from the Last-mile agent (Doc 2 §5 Agent 4)."""

    mode: Literal["walk", "auto", "cab"]
    distance_m: NonNegFloat
    duration_min: NonNegFloat
    cost_inr: NonNegFloat
    wait_p50_min: NonNegFloat = 0
    wait_p90_min: NonNegFloat | None = None  # (+) lastmile model p90, used for time_min_p90
    availability_prob: Probability | None = None
    accessibility: Accessibility | None = None
    is_estimate: bool | None = None


class Journey(Contract):
    journey_id: JourneyId
    city: City
    legs: list[Leg] = Field(min_length=1)
    transfers: int = Field(ge=0)
    scheduled_total_min: NonNegFloat
    # Agent 4 enrichment
    first_mile: MileSegment | None = None
    last_mile: MileSegment | None = None
    variants: list[str] | None = None
    # (+) Agent 4: an auto variant points at the journey it was made from (both stay in the list)
    variant_of: JourneyId | None = None
    # O3 display: one polyline for the whole journey
    polyline: list[LatLon] | None = None

    @model_validator(mode="after")
    def _city_matches_ids(self) -> Journey:
        for leg in self.legs:
            for id_ in leg.prefixed_ids():
                if city_from_id(id_) != self.city:
                    raise ValueError(f"{id_} does not belong to city {self.city}")
        return self
