"""Validators in app/schemas (Backend Guide §7).

Weights, time offset, city from ID prefix, cross-field rules.
"""

from __future__ import annotations

import copy
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest
from pydantic import ValidationError

from app.schemas.common import WEIGHT_KEYS, Weights, city_from_id
from app.schemas.journey import Journey, Leg
from app.schemas.request import OrchestratorInput, ParsedRequest, UserDefaults
from app.schemas.response import BookingRequest, CrowdFeedback, FeedbackRequest, FinalResponse
from app.schemas.scoring import Metrics
from app.utils.time import IST, iso_ist, to_ist
from tests.conftest import load_fixture

DOC_WEIGHTS = {"time": 0.20, "cost": 0.25, "safety": 0.10, "crowd": 0.15, "walk": 0.20, "on_time": 0.10}


# ---------------------------------------------------------------- weights
def test_weights_doc_example_accepted() -> None:
    w = Weights.model_validate(DOC_WEIGHTS)
    assert w.total() == pytest.approx(1.0, abs=1e-12)
    assert w.cost == 0.25  # float noise (sum 1.0000000000000002) is not rescaled


def test_weights_within_tolerance_are_normalised() -> None:
    raw = {**DOC_WEIGHTS, "time": 0.2000005}  # sum = 1 + 5e-7
    w = Weights.model_validate(raw)
    assert w.total() == pytest.approx(1.0, abs=1e-12)
    assert w.time == pytest.approx(0.2000005 / 1.0000005)


@pytest.mark.parametrize("delta", [2e-6, -2e-6, 0.01, -0.15])
def test_weights_outside_tolerance_rejected(delta: float) -> None:
    with pytest.raises(ValidationError, match="sum to 1"):
        Weights.model_validate({**DOC_WEIGHTS, "time": DOC_WEIGHTS["time"] + delta})


@pytest.mark.parametrize("missing", WEIGHT_KEYS)
def test_weights_missing_key_rejected(missing: str) -> None:
    raw = {k: v for k, v in DOC_WEIGHTS.items() if k != missing}
    with pytest.raises(ValidationError):
        Weights.model_validate(raw)


@pytest.mark.parametrize("extra", ["comfort", "price", "Time"])
def test_weights_extra_key_rejected(extra: str) -> None:
    with pytest.raises(ValidationError):
        Weights.model_validate({**DOC_WEIGHTS, extra: 0.0})


def test_weights_negative_or_above_one_rejected() -> None:
    with pytest.raises(ValidationError):
        Weights.model_validate({**DOC_WEIGHTS, "time": -0.1, "cost": 0.55})
    with pytest.raises(ValidationError):
        Weights.model_validate({"time": 1.5, "cost": -0.5, "safety": 0, "crowd": 0, "walk": 0, "on_time": 0})


def test_user_defaults_empty_weights_means_none() -> None:
    assert UserDefaults.model_validate({"weights": {}, "max_walk_m": 800}).weights is None


# ---------------------------------------------------------------- time offset
def _parsed(**over: Any) -> dict[str, Any]:
    data: dict[str, Any] = copy.deepcopy(load_fixture("parsed_request.json"))
    data.update(over)
    return data


@pytest.mark.parametrize(
    "value",
    [
        "2026-11-12T07:40:00",  # naive
        "2026-11-12T02:10:00Z",  # UTC
        "2026-11-12T02:10:00+00:00",
        "2026-11-12T07:10:00+05:00",
        "2026-11-12",  # date only
        1762740600,  # unix timestamp
    ],
)
def test_time_without_ist_offset_rejected(value: Any) -> None:
    with pytest.raises(ValidationError, match=r"\+05:30|datetime"):
        ParsedRequest.model_validate(_parsed(depart_after=value))


def test_time_with_ist_offset_accepted_and_serialised_with_offset() -> None:
    p = ParsedRequest.model_validate(_parsed(depart_after="2026-11-12T07:40:00+05:30"))
    assert p.depart_after.utcoffset() == timedelta(hours=5, minutes=30)
    assert p.model_dump(mode="json")["depart_after"] == "2026-11-12T07:40:00+05:30"


def test_time_aware_datetime_objects() -> None:
    ok = datetime(2026, 11, 10, 7, 40, tzinfo=IST)
    assert ParsedRequest.model_validate(_parsed(depart_after=ok)).depart_after == ok
    with pytest.raises(ValidationError):
        ParsedRequest.model_validate(_parsed(depart_after=datetime(2026, 11, 10, 2, 10, tzinfo=UTC)))
    with pytest.raises(ValidationError):
        ParsedRequest.model_validate(_parsed(depart_after=datetime(2026, 11, 10, 7, 40)))


def test_nested_times_checked() -> None:
    data = _parsed()
    data["constraints"]["arrive_by"] = "2026-11-12T09:00:00"
    with pytest.raises(ValidationError):
        ParsedRequest.model_validate(data)


def test_time_helpers() -> None:
    utc = datetime(2026, 11, 12, 2, 10, tzinfo=UTC)
    assert iso_ist(utc) == "2026-11-12T07:40:00+05:30"
    assert to_ist(datetime(2026, 11, 10, 7, 40, tzinfo=timezone(timedelta(hours=5, minutes=30)))).hour == 7
    with pytest.raises(ValueError):
        to_ist(datetime(2026, 11, 10, 7, 40))


# ---------------------------------------------------------------- city from ID prefix
@pytest.mark.parametrize(
    ("id_", "city"),
    [("PUN:125", "pune"), ("MUM:S_10", "mumbai"), ("NSK:T_1_0800", "nashik"), ("PUN:125_0845_01", "pune")],
)
def test_city_from_id(id_: str, city: str) -> None:
    assert city_from_id(id_) == city


@pytest.mark.parametrize("id_", ["125", "pun:125", "DEL:1", "PUN:", ":125", "PUN125"])
def test_city_from_bad_id_rejected(id_: str) -> None:
    with pytest.raises(ValueError):
        city_from_id(id_)


def test_journey_city_must_match_id_prefixes() -> None:
    data = load_fixture("journey.json")
    assert Journey.model_validate(data).city == "pune"
    data["city"] = "mumbai"
    with pytest.raises(ValidationError, match="does not belong to city mumbai"):
        Journey.model_validate(data)


def test_feedback_city_from_route_prefix() -> None:
    fb = FeedbackRequest.model_validate(load_fixture("feedback.json")).feedback
    assert fb is not None and fb.city == "pune"
    bad = load_fixture("feedback.json")["feedback"] | {"stop_id": "MUM:S_1"}
    with pytest.raises(ValidationError, match="different cities"):
        CrowdFeedback.model_validate(bad)


def test_feedback_crowd_values() -> None:
    base = load_fixture("feedback.json")["feedback"]
    for crowd in ("Empty", "Seats", "Standing", "Packed"):
        CrowdFeedback.model_validate(base | {"crowd": crowd})
    for crowd in ("Seats available", "High", "packed"):
        with pytest.raises(ValidationError):
            CrowdFeedback.model_validate(base | {"crowd": crowd})
    with pytest.raises(ValidationError):
        CrowdFeedback.model_validate(base | {"user_id": "u_102"})  # never carries a user id


# ---------------------------------------------------------------- cross-field rules
def test_parsed_request_clarification_rules() -> None:
    with pytest.raises(ValidationError, match="origin and destination"):
        ParsedRequest.model_validate(_parsed(destination=None))
    with pytest.raises(ValidationError, match="clarification_question"):
        ParsedRequest.model_validate(_parsed(destination=None, needs_clarification=True))
    p = ParsedRequest.model_validate(
        _parsed(destination=None, needs_clarification=True, clarification_question="Where to?")
    )
    assert p.destination is None


def test_orchestrator_input_type_rules() -> None:
    base = load_fixture("orchestrator_input.json")
    with pytest.raises(ValidationError, match="non-empty text"):
        OrchestratorInput.model_validate(base | {"text": "  "})
    with pytest.raises(ValidationError, match="audio_url"):
        OrchestratorInput.model_validate(base | {"input_type": "voice"})
    with pytest.raises(ValidationError, match="form object"):
        OrchestratorInput.model_validate(base | {"input_type": "form"})
    with pytest.raises(ValidationError):
        OrchestratorInput.model_validate(base | {"request_id": "8f21"})


def test_leg_rules() -> None:
    bus = load_fixture("journey.json")["legs"][1]
    leg = Leg.model_validate(bus)
    assert leg.from_.stop_id == "PUN:S_2231"
    assert leg.model_dump(mode="json", exclude_unset=True)["from"] == {"stop_id": "PUN:S_2231"}
    with pytest.raises(ValidationError, match="route_id and trip_id"):
        Leg.model_validate({k: v for k, v in bus.items() if k != "trip_id"})
    with pytest.raises(ValidationError, match="before depart"):
        Leg.model_validate(bus | {"arrive": "2026-11-12T08:00:00+05:30"})
    with pytest.raises(ValidationError, match="stop_id or lat/lon"):
        Leg.model_validate(bus | {"to": {"name": "nowhere"}})


def test_metrics_p90_not_below_p50() -> None:
    m = load_fixture("scored_journey.json")["metrics"]
    with pytest.raises(ValidationError, match="p90"):
        Metrics.model_validate(m | {"time_min_p90": 40})


def test_final_response_clarify_needs_question() -> None:
    data = load_fixture("final_response_clarify.json")
    with pytest.raises(ValidationError):
        FinalResponse.model_validate(data | {"clarification_question": None})


def test_booking_request_needs_request_id_and_demo() -> None:
    data = load_fixture("booking_request.json")
    with pytest.raises(ValidationError):
        BookingRequest.model_validate({k: v for k, v in data.items() if k != "request_id"})
    with pytest.raises(ValidationError):
        BookingRequest.model_validate(data | {"payment_mode": "card"})
    with pytest.raises(ValidationError):
        BookingRequest.model_validate(data | {"passengers": 5})
