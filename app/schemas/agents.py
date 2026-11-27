"""Inputs and outputs of the individual agents (Doc 2 §5) that are not app-facing objects."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.schemas.common import (
    BookingId,
    Contract,
    ISTDatetime,
    JourneyId,
    Language,
    LatLon,
    Mode,
    PrefixedId,
    Weights,
)
from app.schemas.journey import Journey, MileSegment
from app.schemas.request import DEFAULT_MODES_ALLOWED, Constraints
from app.schemas.response import Alert, CrowdFeedback, NextBusAdvice, Removed, WhatIfItem
from app.schemas.scoring import ScoredJourney


# Agent 3
class RoutePlannerInput(Contract):
    origin: LatLon
    destination: LatLon
    depart_after: ISTDatetime
    arrive_by: ISTDatetime | None = None
    modes_allowed: list[Mode] = Field(default_factory=lambda: list(DEFAULT_MODES_ALLOWED), min_length=1)
    max_results: int = Field(default=30, ge=1, le=30)


class RoutePlannerOutput(Contract):
    candidates: list[Journey]
    engine: str
    engine_version: str
    # (+) status=error only when OTP is unreachable or returns no journey at all (Backend Guide §12, the only
    # fatal case); the orchestrator turns it into FinalResponse status=error with `message` as the retry text.
    status: Literal["ok", "error"] = "ok"
    error_code: str | None = None
    message: str | None = None
    warnings: list[str] = Field(default_factory=list)


# Agent 4
class LastMileInput(Contract):
    candidates: list[Journey]
    time: ISTDatetime
    preferences: Weights
    # (+) constraints.max_walk_m: a first/last walk beyond it gets an auto variant (else AUTO_VARIANT_WALK_M)
    max_walk_m: float | None = Field(default=None, ge=0)
    # (+) constraints.modes_allowed: auto variants only when auto is allowed (None = allowed)
    modes_allowed: list[Mode] | None = None


class LastMileOutput(Contract):
    """(+) Agent 4 output: every candidate enriched (first_mile, last_mile, variants), auto variants added."""

    journeys: list[Journey]
    warnings: list[str] = Field(default_factory=list)


class LastMileEnrichment(Contract):
    """What Agent 4 adds to each journey (Doc 2 §5 example)."""

    journey_id: JourneyId
    first_mile: MileSegment | None = None
    last_mile: MileSegment | None = None
    variants: list[str] = Field(default_factory=list)


# Agent 5
class ScoringInput(Contract):
    journeys: list[Journey]
    constraints: Constraints
    now: ISTDatetime
    night_mode: bool | None = None  # (+) ui_overrides.night_mode; None = automatic (after sunset)


class ScoringOutput(Contract):
    """(+) Agent 5 output: one ScoredJourney per input journey (never dropped), warnings, night mode."""

    scored: list[ScoredJourney]
    warnings: list[str] = Field(default_factory=list)
    night_mode: bool = False


# Agent 6
WhatIfOffset = int | Literal["peak", "after_peak"]
DEFAULT_WHATIF_OFFSETS: tuple[WhatIfOffset, ...] = (0, 20, "peak", "after_peak")


class NextBusWhatIfInput(Contract):
    top_journeys: list[ScoredJourney]
    now: ISTDatetime
    constraints: Constraints
    weights: Weights
    max_extra_wait_min: int = Field(default=10, ge=0)
    offsets: list[WhatIfOffset] = Field(default_factory=lambda: list(DEFAULT_WHATIF_OFFSETS))
    # (+) the Journey objects of top_journeys (legs, boarding stop, next departures); matched by journey_id
    journeys: list[Journey] = Field(default_factory=list)
    language: Language = "en"  # (+) what-if labels


class NextBusWhatIfOutput(Contract):
    next_bus_advice: NextBusAdvice | None = None
    what_if: list[WhatIfItem] = Field(default_factory=list)
    latest_safe_departure: ISTDatetime | None = None
    warnings: list[str] = Field(default_factory=list)  # (+) live_bus_missing and the model estimate codes


# Agent 7
class DecisionInput(Contract):
    scored_journeys: list[ScoredJourney]
    constraints: Constraints
    weights: Weights
    what_if: list[WhatIfItem] = Field(default_factory=list)
    next_bus_advice: NextBusAdvice | None = None
    language: Language
    # (+) the Journey objects (start time for the p50 arrival check, labels for the explanation)
    journeys: list[Journey] = Field(default_factory=list)
    # (+) request time: arrival check without a Journey, lateness scale, rank model context
    now: ISTDatetime | None = None


class RankedItem(Contract):
    rank: int = Field(ge=1)
    journey_id: JourneyId
    score: float
    reasons: list[str] = Field(default_factory=list)


class ExplanationFact(Contract):
    """(+) One fact the explanation may use: key and its display value (every number in the text is one)."""

    key: str
    value: str


class DecisionOutput(Contract):
    ranked: list[RankedItem]
    removed: list[Removed] = Field(default_factory=list)
    explanation_text: str
    language: Language
    facts: list[ExplanationFact] = Field(default_factory=list)  # (+) built in code (step 7)
    no_result: bool = False  # (+) nothing passed the filters: ranked holds the closest options


# Agent 9
class LiveEvent(Contract):
    type: str
    route_id: PrefixedId
    delay_min: float | None = None


class MonitoringInput(Contract):
    booking_id: BookingId | None = None
    live_events: list[LiveEvent] = Field(default_factory=list)
    feedback: CrowdFeedback | None = None


class MonitoringOutput(Contract):
    alerts: list[Alert] = Field(default_factory=list)
    feedback_saved: bool = False
