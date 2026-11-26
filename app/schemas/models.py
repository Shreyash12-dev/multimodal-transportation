"""Per-item input and output of every ML model (Doc 1 §3) plus the batch envelope (M1).

Mirrors contracts/models/*.json; tests/contract checks that both agree. Inputs reject unknown fields (we build
them); outputs ignore extra fields so an ML release can add optional fields without breaking the backend.
"""

from __future__ import annotations

from typing import Annotated, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.schemas.common import (
    City,
    CrowdLevel,
    ISTDatetime,
    JourneyId,
    LatLon,
    ModelName,
    NonNegFloat,
    PrefixedId,
    Probability,
    RoadMode,
    TransitMode,
    Weather,
    Weights,
)


class ModelInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ModelOutput(BaseModel):
    model_config = ConfigDict(extra="ignore")


# model_version always starts with "<model>-v<digit>", e.g. crowd-v0.1.0-rules, fare-v1-rto.
CrowdVersion = Annotated[str, StringConstraints(pattern=r"^crowd-v[0-9]")]
DelayVersion = Annotated[str, StringConstraints(pattern=r"^delay-v[0-9]")]
EtaVersion = Annotated[str, StringConstraints(pattern=r"^eta-v[0-9]")]
SafetyVersion = Annotated[str, StringConstraints(pattern=r"^safety-v[0-9]")]
LastmileVersion = Annotated[str, StringConstraints(pattern=r"^lastmile-v[0-9]")]
FareVersion = Annotated[str, StringConstraints(pattern=r"^fare-v[0-9]")]
RankVersion = Annotated[str, StringConstraints(pattern=r"^rank-v[0-9]")]


# ---------------------------------------------------------------- Model 1: crowd
class CrowdInput(ModelInput):
    city: City
    route_id: PrefixedId
    trip_id: PrefixedId
    stop_id: PrefixedId
    stop_sequence: int = Field(ge=0)
    stops_total: int = Field(ge=1)
    departure_time: ISTDatetime
    prev_bus_gap_min: NonNegFloat
    next_bus_gap_min: NonNegFloat
    live_delay_min: float
    bus_type: str = Field(min_length=1)
    weather: Weather
    is_holiday: bool
    event_flag: str = Field(min_length=1)


class CrowdOutput(ModelOutput):
    crowd_level: CrowdLevel
    load_pct: float = Field(ge=0, le=100)
    seat_chance: Probability
    confidence: Probability
    model_version: CrowdVersion


# ---------------------------------------------------------------- Model 2: delay
class DelayInput(ModelInput):
    city: City
    mode: TransitMode
    route_id: PrefixedId
    trip_id: PrefixedId
    from_stop_id: PrefixedId
    to_stop_id: PrefixedId
    scheduled_departure: ISTDatetime
    scheduled_travel_min: NonNegFloat
    slack_min: float
    weather: Weather
    is_holiday: bool


class DelayOutput(ModelOutput):
    delay_p50_min: float
    delay_p90_min: float
    p_on_time: Probability
    model_version: DelayVersion


# ---------------------------------------------------------------- Model 3: road ETA
class EtaInput(ModelInput):
    city: City
    vehicle: RoadMode
    origin: LatLon
    destination: LatLon
    departure_time: ISTDatetime
    distance_km: NonNegFloat
    api_eta_min: NonNegFloat
    weather: Weather
    is_holiday: bool


class EtaOutput(ModelOutput):
    eta_p50_min: NonNegFloat
    eta_p90_min: NonNegFloat
    model_version: EtaVersion


# ---------------------------------------------------------------- Model 4: safety
class SafetyInput(ModelInput):
    city: City
    entity_type: Literal["stop", "route"]
    entity_id: PrefixedId | None
    polyline: list[LatLon] | None = Field(min_length=2)
    time: ISTDatetime

    @model_validator(mode="after")
    def _entity(self) -> SafetyInput:
        if self.entity_type == "stop" and self.entity_id is None:
            raise ValueError("entity_type stop needs entity_id")
        if self.entity_type == "route" and (self.polyline is None or len(self.polyline) < 2):
            raise ValueError("entity_type route needs a polyline of at least 2 points")
        if self.entity_type == "route" and self.entity_id is not None:
            raise ValueError("entity_type route takes entity_id null")
        return self


class SafetyOutput(ModelOutput):
    safety_score: Probability
    factors: dict[str, Probability]
    model_version: SafetyVersion


# ---------------------------------------------------------------- Model 5: last-mile
class LastmileInput(ModelInput):
    city: City
    point: LatLon
    mode: RoadMode
    time: ISTDatetime
    nearest_auto_stand_m: NonNegFloat
    weather: Weather
    is_holiday: bool


class LastmileOutput(ModelOutput):
    wait_p50_min: NonNegFloat
    wait_p90_min: NonNegFloat
    availability_prob: Probability
    model_version: LastmileVersion


# ---------------------------------------------------------------- Fare (formula)
class FareInput(ModelInput):
    city: City
    mode: Literal["bus", "metro", "train", "auto", "cab"]
    distance_km: NonNegFloat
    time: ISTDatetime
    from_stop_id: PrefixedId | None  # transit legs
    to_stop_id: PrefixedId | None  # transit legs
    wait_min: NonNegFloat | None  # auto / cab


class FareBreakdown(BaseModel):
    model_config = ConfigDict(extra="allow")

    base: NonNegFloat
    distance: NonNegFloat
    night_surcharge: NonNegFloat


class FareOutput(ModelOutput):
    fare_inr: NonNegFloat
    breakdown: FareBreakdown
    is_estimate: bool
    model_version: FareVersion


# ---------------------------------------------------------------- Model 6: personalisation ranker
class RankCandidate(ModelInput):
    journey_id: JourneyId
    time_min: NonNegFloat
    cost_inr: NonNegFloat
    crowd_score: Probability
    safety_score: Probability
    walk_m: NonNegFloat
    p_on_time: Probability


class RankContext(ModelInput):
    hour: int = Field(ge=0, le=23)
    day: int = Field(ge=0, le=6, description="Day of week, Monday = 0")


class RankInput(ModelInput):
    user_id: str | None
    candidates: list[RankCandidate] = Field(min_length=1)
    context: RankContext
    weights: Weights | None = None  # optional addition: lets the passthrough ranker apply the user's weights


class RankedJourney(BaseModel):
    model_config = ConfigDict(extra="ignore")

    journey_id: JourneyId
    personal_score: float


class RankOutput(ModelOutput):
    ranked: list[RankedJourney]
    model_version: RankVersion


# ---------------------------------------------------------------- batch envelope (M1)
InT = TypeVar("InT", bound=BaseModel)
OutT = TypeVar("OutT", bound=BaseModel)


class BatchRequest(BaseModel, Generic[InT]):
    model_config = ConfigDict(extra="forbid")

    items: list[InT]


class BatchResponse(BaseModel, Generic[OutT]):
    """Outputs in the same order as the request items."""

    items: list[OutT]


MODEL_IO: dict[ModelName, tuple[type[ModelInput], type[ModelOutput]]] = {
    "crowd": (CrowdInput, CrowdOutput),
    "delay": (DelayInput, DelayOutput),
    "eta": (EtaInput, EtaOutput),
    "safety": (SafetyInput, SafetyOutput),
    "lastmile": (LastmileInput, LastmileOutput),
    "fare": (FareInput, FareOutput),
    "rank": (RankInput, RankOutput),
}
