"""FinalResponse (Orchestrator output) and the support-endpoint objects.

Doc 2 §5, Backend Guide §6, open items O2-O7.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator

from app.schemas.common import (
    BookingId,
    City,
    Contract,
    CrowdLevel,
    ISTDatetime,
    JourneyId,
    Language,
    LatLon,
    ModelName,
    NonNegFloat,
    PrefixedId,
    Probability,
    RequestId,
    Weights,
    city_from_id,
)
from app.schemas.journey import Journey
from app.schemas.scoring import Metrics

# Known codes (CLAUDE.md rule 7, Backend Guide §9 Agent 7).
# Fields stay plain strings: unknown codes are allowed (the app shows a generic banner).
WARNING_CODES = (
    "crowd_is_estimate",
    "delay_is_estimate",
    "safety_is_estimate",
    "fare_is_estimate",
    "live_bus_missing",
    "traffic_unavailable",
    "llm_parse_failed",
)
REMOVED_REASONS = ("over_budget", "too_late", "over_walk_limit", "low_on_time_prob")
REASON_CODES = ("cheapest", "fastest", "low_walk", "safest", "least_crowded", "step_free")  # + NNpct_on_time

Status = Literal["ok", "clarify", "error"]


# ---------------------------------------------------------------- plan response
class Recommendation(Contract):
    rank: int = Field(ge=1)
    score: float
    journey: Journey
    metrics: Metrics
    reasons: list[str] = Field(default_factory=list)
    # Optional addition: same placement as in ScoredJourney (Frontend Guide §6 "metrics.model_versions"
    # reads it from here, because Doc 2's Metrics has no model_versions).
    model_versions: dict[ModelName, str] | None = None


class Removed(Contract):
    journey_id: JourneyId
    reason: str
    # (+) Known issue 61: what the removed option was, so the app can name it ("Bus 125", "Metro + Auto").
    # modes: the journey's modes in leg order without walk and without repeats; route_short_names: its transit
    # legs' route names in leg order (missing names left out).
    modes: list[Literal["bus", "metro", "train", "auto", "cab"]] | None = None
    route_short_names: list[str] | None = None


class Bus(Contract):
    trip_id: PrefixedId
    arrives_in_min: NonNegFloat
    crowd_level: CrowdLevel
    seat_chance: Probability
    # O3 display
    route_short_name: str | None = None
    stop_name: str | None = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)


class NextBusAdvice(Contract):
    decision: Literal["wait", "take_now"]
    extra_wait_min: NonNegFloat
    reason_code: str
    buses: list[Bus]
    p_on_time_if_wait: Probability | None = None


class WhatIfItem(Contract):
    label: str
    depart: ISTDatetime
    time_min: NonNegFloat
    cost_inr: NonNegFloat
    crowd_level: CrowdLevel
    p_on_time: Probability | None = None


class FinalResponse(Contract):
    request_id: RequestId
    language: Language
    status: Status
    recommendations: list[Recommendation] = Field(default_factory=list)
    removed: list[Removed] = Field(default_factory=list)
    next_bus_advice: NextBusAdvice | None = None
    what_if: list[WhatIfItem] = Field(default_factory=list)
    explanation_text: str = ""
    audio_url: str | None = None
    warnings: list[str] = Field(default_factory=list)
    latency_ms: int = Field(ge=0)
    clarification_question: str | None = None
    latest_safe_departure: ISTDatetime | None = None
    transcript: str | None = None  # (+) voice input: what ASR heard, for the app's echo (Frontend §9)

    @model_validator(mode="after")
    def _clarify_has_question(self) -> FinalResponse:
        if self.status == "clarify" and not self.clarification_question:
            raise ValueError("status clarify needs clarification_question")
        return self


# ---------------------------------------------------------------- booking (Agent 8)
class BookingRequest(Contract):
    """POST /v1/book. request_id is required (O2); user_id comes from the token."""

    journey_id: JourneyId
    request_id: RequestId
    passengers: int = Field(default=1, ge=1, le=4)
    payment_mode: Literal["demo"] = "demo"
    user_id: str | None = None


QrPayload = Annotated[str, StringConstraints(pattern=r"^TKT\|b_[A-Za-z0-9]+\|j_[A-Za-z0-9_]+$")]


class Ticket(Contract):
    qr_payload: QrPayload
    valid_from: ISTDatetime
    valid_to: ISTDatetime

    @model_validator(mode="after")
    def _window(self) -> Ticket:
        if self.valid_to <= self.valid_from:
            raise ValueError("valid_to must be after valid_from")
        return self


class BookingResponse(Contract):
    booking_id: BookingId
    status: Literal["confirmed", "cancelled"]
    is_demo: bool
    ticket: Ticket
    total_cost_inr: NonNegFloat
    # Optional, filled by GET /v1/bookings
    journey_id: JourneyId | None = None
    request_id: RequestId | None = None
    passengers: int | None = Field(default=None, ge=1, le=4)
    created_at: ISTDatetime | None = None
    # (+) trip timeline (S13) and history (S15): the journey as booked, where the trip stands, rated or not
    journey: Journey | None = None
    phase: Literal["upcoming", "active", "past"] | None = None
    rated: bool | None = None


class BookingsResponse(Contract):
    bookings: list[BookingResponse]


# ---------------------------------------------------------------- feedback (Agent 9)
FeedbackCrowd = Literal["Empty", "Seats", "Standing", "Packed"]


class CrowdFeedback(Contract):
    """One crowd tap. Never carries a user id (CLAUDE.md rule 10)."""

    route_id: PrefixedId
    stop_id: PrefixedId
    time: ISTDatetime
    crowd: FeedbackCrowd
    could_board: bool

    @model_validator(mode="after")
    def _same_city(self) -> CrowdFeedback:
        if city_from_id(self.route_id) != city_from_id(self.stop_id):
            raise ValueError("route_id and stop_id belong to different cities")
        return self

    @property
    def city(self) -> City:
        return city_from_id(self.route_id)


class RatingRequest(Contract):
    booking_id: BookingId
    stars: int = Field(ge=1, le=5)


class FeedbackRequest(Contract):
    feedback: CrowdFeedback | None = None
    rating: RatingRequest | None = None

    @model_validator(mode="after")
    def _not_empty(self) -> FeedbackRequest:
        if self.feedback is None and self.rating is None:
            raise ValueError("send feedback, rating or both")
        return self


class FeedbackResponse(Contract):
    feedback_saved: bool


# ---------------------------------------------------------------- alerts
class Alert(Contract):
    type: str
    message: str
    suggested_action: str | None = None
    id: str | None = None
    booking_id: BookingId | None = None
    read: bool | None = None
    created_at: ISTDatetime | None = None


class AlertsResponse(Contract):
    alerts: list[Alert]


# ---------------------------------------------------------------- user, config, places
NightMode = Literal["auto", "on", "off"]


SavedPlaceLabel = Literal["home", "college", "work"]


class SavedPlaceIn(Contract):
    """A saved place. city is filled by the backend from the bounding boxes (points outside are rejected)."""

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    city: City | None = None


class Preferences(Contract):
    """GET/PUT /v1/me/preferences.

    saved_places (optional): on PUT, omitted = unchanged; an object replaces the home/college/work set
    (a label that is missing or null is removed). GET always returns the current set.
    """

    weights: Weights
    max_walk_m: int = Field(default=800, ge=0, le=5000)
    language: Language = "en"
    night_mode: NightMode = "auto"
    voice_replies: bool = False
    saved_places: dict[SavedPlaceLabel, SavedPlaceIn | None] | None = None


class BBox(Contract):
    min_lat: float = Field(ge=-90, le=90)
    min_lon: float = Field(ge=-180, le=180)
    max_lat: float = Field(ge=-90, le=90)
    max_lon: float = Field(ge=-180, le=180)


class CityInfo(Contract):
    city: City
    name: str
    center: LatLon
    bbox: BBox


class ConfigResponse(Contract):
    """GET /v1/config."""

    show_p_on_time: bool
    voice_enabled: bool
    demo_mode: bool
    min_p_on_time: Probability
    default_weights: Weights
    night_weights: Weights | None = None
    slider_presets: dict[str, Weights] | None = None
    cities: list[CityInfo]


class PlaceSuggestion(Contract):
    name: str
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    kind: str
    city: City | None = None


class PlaceSuggestResponse(Contract):
    """GET /v1/places/suggest."""

    items: list[PlaceSuggestion]


# ---------------------------------------------------------------- auth (+)
PhoneNumber = Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=20)]


class OtpRequest(Contract):
    phone: PhoneNumber


class OtpRequestResponse(Contract):
    sent: bool
    expires_in_s: int
    demo: bool


class OtpVerify(Contract):
    phone: PhoneNumber
    otp: Annotated[str, StringConstraints(pattern=r"^\d{4,8}$")]
    language: Language | None = None  # chosen on S02; used only when the account is created


class RefreshRequest(Contract):
    refresh_token: Annotated[str, StringConstraints(min_length=20, max_length=4096)]


class TokenResponse(Contract):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in_s: int
    user_id: str
    is_new_user: bool | None = None
    demo: bool


# ---------------------------------------------------------------- devices and voice (+)
class DeviceTokenRequest(Contract):
    fcm_token: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=4096)]
    platform: Literal["android", "ios", "web"] | None = None


class VoiceUploadResponse(Contract):
    audio_url: str
    expires_at: ISTDatetime
    duration_s: NonNegFloat
    content_type: Literal["audio/wav", "audio/mp4"]
