"""Accessibility, Metrics and ScoredJourney (Doc 2 §4, Backend Guide §10.3, O4)."""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from app.schemas.common import (
    Contract,
    CrowdLevel,
    JourneyId,
    ModelName,
    NonNegFloat,
    Probability,
)

FootpathQuality = Literal["good", "fair", "poor"]
"""Ordered best to worst; journey footpath_quality is the worst leg. Missing = unknown."""


class Accessibility(Contract):
    step_free: bool | None = None
    footpath_quality: FootpathQuality | None = None


class Metrics(Contract):
    time_min_p50: NonNegFloat
    time_min_p90: NonNegFloat
    p_on_time: Probability
    total_cost_inr: NonNegFloat
    cost_is_estimate: bool
    crowd_level: CrowdLevel
    crowd_score: Probability
    seat_chance: Probability
    safety_score: Probability
    walk_m: NonNegFloat
    accessibility: Accessibility = Field(default_factory=Accessibility)
    safety_factors: dict[str, Probability] | None = None  # O4, from the safety model's factors
    # (+) Known issue 70: total_cost_inr split by how fares scale with passengers. Bus, metro and train fares
    # are per person; auto and cab fares (legs and first / last mile) are per vehicle. The two add up to
    # total_cost_inr. Missing in plans saved before this field existed.
    fare_per_person_inr: NonNegFloat | None = None
    fare_per_vehicle_inr: NonNegFloat | None = None

    @model_validator(mode="after")
    def _p90_not_below_p50(self) -> Metrics:
        if self.time_min_p90 < self.time_min_p50:
            raise ValueError("time_min_p90 must be >= time_min_p50")
        return self


class ScoredJourney(Contract):
    journey_id: JourneyId
    metrics: Metrics
    model_versions: dict[ModelName, str]
