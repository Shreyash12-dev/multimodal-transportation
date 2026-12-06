"""Shared types (Doc 1 §2, Doc 2 §2, Backend Guide §7).

Conventions: ISO 8601 with +05:30; _km/_m, _min, _inr suffixes; coords {lat, lon}; crowd Low/Medium/High with
crowd_score 0-1; safety 0-1 (1 safest); probabilities 0-1; IDs prefixed PUN:/MUM:/NSK:; languages en/hi/mr.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Final, Literal, get_args

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    WithJsonSchema,
    model_validator,
)

from app.utils.time import is_ist

# ---------------------------------------------------------------- enums
City = Literal["pune", "mumbai", "nashik"]
Language = Literal["en", "hi", "mr"]
CrowdLevel = Literal["Low", "Medium", "High"]
Mode = Literal["walk", "bus", "metro", "train", "auto", "cab"]
TransitMode = Literal["bus", "metro", "train"]
RoadMode = Literal["auto", "cab"]
ModelName = Literal["crowd", "delay", "eta", "safety", "lastmile", "fare", "rank"]

TRANSIT_MODES: Final[frozenset[str]] = frozenset(get_args(TransitMode))
CROWD_ORDER: Final[dict[str, int]] = {"Low": 0, "Medium": 1, "High": 2}

# ---------------------------------------------------------------- IDs and city prefixes
CITY_BY_PREFIX: Final[dict[str, City]] = {"PUN": "pune", "MUM": "mumbai", "NSK": "nashik"}
PREFIX_BY_CITY: Final[dict[str, str]] = {v: k for k, v in CITY_BY_PREFIX.items()}
ID_PATTERN: Final = r"^(PUN|MUM|NSK):\S+$"

PrefixedId = Annotated[str, StringConstraints(pattern=ID_PATTERN)]
RequestId = Annotated[str, StringConstraints(pattern=r"^r_[A-Za-z0-9]+$")]
JourneyId = Annotated[str, StringConstraints(pattern=r"^j_[A-Za-z0-9_]+$")]
BookingId = Annotated[str, StringConstraints(pattern=r"^b_[A-Za-z0-9]+$")]


def city_from_id(id_: str) -> City:
    """City from a GTFS ID prefix: PUN: -> pune, MUM: -> mumbai, NSK: -> nashik."""
    prefix, sep, rest = id_.partition(":")
    if not sep or not rest or prefix not in CITY_BY_PREFIX:
        raise ValueError(f"ID must start with PUN:, MUM: or NSK: (got {id_!r})")
    return CITY_BY_PREFIX[prefix]


# ---------------------------------------------------------------- numbers
Probability = Annotated[float, Field(ge=0, le=1)]
NonNegFloat = Annotated[float, Field(ge=0)]


# ---------------------------------------------------------------- time
def _require_ist(v: datetime) -> datetime:
    if not is_ist(v):
        raise ValueError("time must be ISO 8601 with the +05:30 offset")
    return v


IST_JSON_SCHEMA: Final = {
    "type": "string",
    "format": "date-time",
    "pattern": r"\+05:30$",
    "examples": ["2026-11-12T07:40:00+05:30"],
}

ISTDatetime = Annotated[datetime, AfterValidator(_require_ist), WithJsonSchema(IST_JSON_SCHEMA)]
"""Aware datetime with offset +05:30. Naive times and other offsets (including Z) are rejected."""


# ---------------------------------------------------------------- base classes
class Contract(BaseModel):
    """Base for contract objects: unknown fields rejected (catches field-name drift), aliases on output."""

    model_config = ConfigDict(
        extra="forbid",
        validate_by_name=True,
        validate_by_alias=True,
        serialize_by_alias=True,
    )


# ---------------------------------------------------------------- shared objects
class LatLon(Contract):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class Place(Contract):
    name: str | None = None
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class Weather(Contract):
    rain_mm: NonNegFloat
    temp_c: float


WEIGHT_KEYS: Final = ("time", "cost", "safety", "crowd", "walk", "on_time")
WEIGHTS_SUM_TOLERANCE: Final = 1e-6
_FLOAT_NOISE: Final = 1e-12


class Weights(Contract):
    """Exactly six weights summing to 1. Within 1e-6 of 1 they are normalised; otherwise rejected."""

    time: Probability
    cost: Probability
    safety: Probability
    crowd: Probability
    walk: Probability
    on_time: Probability

    @model_validator(mode="after")
    def _sum_to_one(self) -> Weights:
        total = sum(getattr(self, k) for k in WEIGHT_KEYS)
        if abs(total - 1.0) > WEIGHTS_SUM_TOLERANCE:
            raise ValueError(f"weights must sum to 1 (got {total:.6f})")
        if abs(total - 1.0) > _FLOAT_NOISE:
            for k in WEIGHT_KEYS:
                setattr(self, k, getattr(self, k) / total)
        return self

    def total(self) -> float:
        return float(sum(getattr(self, k) for k in WEIGHT_KEYS))


# App default weights (GET /v1/config default_weights, seeded user preferences). Balanced between the Frontend
# Guide §7 presets; the backend owns the final values.
DEFAULT_WEIGHTS: Final[dict[str, float]] = {
    "time": 0.25,
    "cost": 0.20,
    "safety": 0.15,
    "crowd": 0.15,
    "walk": 0.15,
    "on_time": 0.10,
}

# Night profile (GET /v1/config night_weights): used after sunset when night_mode is auto/on. Safety leads.
NIGHT_WEIGHTS: Final[dict[str, float]] = {
    "time": 0.15,
    "cost": 0.10,
    "safety": 0.40,
    "crowd": 0.10,
    "walk": 0.10,
    "on_time": 0.15,
}

# Slider presets, Frontend Guide §7 (starting values; served by GET /v1/config so the backend owns them).
SLIDER_PRESETS: Final[dict[str, dict[str, float]]] = {
    "cheapest": {"time": 0.15, "cost": 0.40, "safety": 0.10, "crowd": 0.10, "walk": 0.15, "on_time": 0.10},
    "fastest": {"time": 0.40, "cost": 0.10, "safety": 0.05, "crowd": 0.10, "walk": 0.10, "on_time": 0.25},
    "most_comfortable": {
        "time": 0.15,
        "cost": 0.10,
        "safety": 0.10,
        "crowd": 0.35,
        "walk": 0.20,
        "on_time": 0.10,
    },
    "safest": {"time": 0.10, "cost": 0.10, "safety": 0.40, "crowd": 0.15, "walk": 0.10, "on_time": 0.15},
}
