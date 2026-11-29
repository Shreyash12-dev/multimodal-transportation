"""Contract tests (Backend Guide §15, Doc 2 §9).

1. Every fixture validates against its JSON Schema (contracts/) and its Pydantic model.
2. Pydantic models round-trip every fixture without losing or renaming a field.
3. contracts/agents/*.json equal what scripts/export_schemas.py produces (no silent contract change).
4. contracts/models/*.json agree with app/schemas/models.py field by field, and reject the same bad inputs.
"""

from __future__ import annotations

import copy
import json
import math
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator, FormatChecker
from pydantic import BaseModel, ValidationError

from app.schemas.agents import (
    DecisionOutput,
    LastMileEnrichment,
    MonitoringInput,
    MonitoringOutput,
    NextBusWhatIfOutput,
    RoutePlannerInput,
)
from app.schemas.journey import Journey
from app.schemas.models import MODEL_IO, BatchRequest, BatchResponse
from app.schemas.request import ConversationInput, OrchestratorInput, ParsedRequest
from app.schemas.response import (
    AlertsResponse,
    BookingRequest,
    BookingResponse,
    BookingsResponse,
    ConfigResponse,
    FeedbackRequest,
    FinalResponse,
    PlaceSuggestResponse,
    Preferences,
    TokenResponse,
    VoiceUploadResponse,
)
from app.schemas.scoring import ScoredJourney
from scripts.export_schemas import EXPORTS, OUT_DIR, build_schemas
from tests.conftest import FIXTURES, ROOT, load_fixture

MODELS_DIR = ROOT / "contracts" / "models"

# fixture file -> (Pydantic model, exported contract in contracts/agents or None for internal agent I/O)
AGENT_FIXTURES: dict[str, tuple[type[BaseModel], str | None]] = {
    "orchestrator_input.json": (OrchestratorInput, "orchestrator_input.json"),
    "orchestrator_input_form.json": (OrchestratorInput, "orchestrator_input.json"),
    "conversation_input.json": (ConversationInput, None),
    "parsed_request.json": (ParsedRequest, "parsed_request.json"),
    "route_planner_input.json": (RoutePlannerInput, None),
    "journey.json": (Journey, "journey.json"),
    "last_mile_output.json": (LastMileEnrichment, None),
    "scored_journey.json": (ScoredJourney, "scored_journey.json"),
    "next_bus.json": (NextBusWhatIfOutput, None),
    "decision_output.json": (DecisionOutput, None),
    "final_response.json": (FinalResponse, "final_response.json"),
    "demo_final_response.json": (FinalResponse, "final_response.json"),
    "final_response_clarify.json": (FinalResponse, "final_response.json"),
    "booking_request.json": (BookingRequest, "booking_request.json"),
    "booking.json": (BookingResponse, "booking_response.json"),
    "bookings.json": (BookingsResponse, "bookings_response.json"),
    "feedback.json": (FeedbackRequest, "feedback_request.json"),
    "live_events.json": (MonitoringInput, None),
    "monitoring_output.json": (MonitoringOutput, None),
    "preferences.json": (Preferences, "preferences.json"),
    "config.json": (ConfigResponse, "config.json"),
    "place_suggestions.json": (PlaceSuggestResponse, "place_suggestions.json"),
    "alerts.json": (AlertsResponse, "alerts.json"),
    "auth_tokens.json": (TokenResponse, "auth_tokens.json"),
    "voice_upload.json": (VoiceUploadResponse, "voice_upload.json"),
}

# Documented normalisations applied by the models (path -> expected value after round trip).
ROUNDTRIP_NORMALISED: dict[str, dict[tuple[str, ...], Any]] = {
    # Doc 2 Agent 2 example sends "weights": {} meaning "no saved weights".
    "conversation_input.json": {("user_defaults", "weights"): None},
}

MODEL_FIXTURES = [(m, d) for m in MODEL_IO for d in ("input", "output")]


# ---------------------------------------------------------------- helpers
def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def validator_for(path: Path) -> Draft202012Validator:
    schema = load_json(path)
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker())


def schema_errors(path: Path, instance: Any) -> list[str]:
    return [
        f"{'/'.join(map(str, e.absolute_path))}: {e.message}"
        for e in validator_for(path).iter_errors(instance)
    ]


def assert_json_close(actual: Any, expected: Any, path: str = "$") -> None:
    if isinstance(actual, dict) and isinstance(expected, dict):
        assert actual.keys() == expected.keys(), f"{path}: keys differ {set(actual) ^ set(expected)}"
        for k in actual:
            assert_json_close(actual[k], expected[k], f"{path}.{k}")
    elif isinstance(actual, list) and isinstance(expected, list):
        assert len(actual) == len(expected), f"{path}: length {len(actual)} != {len(expected)}"
        for i, (a, e) in enumerate(zip(actual, expected, strict=True)):
            assert_json_close(a, e, f"{path}[{i}]")
    elif (
        isinstance(actual, int | float)
        and isinstance(expected, int | float)
        and not isinstance(actual, bool)
        and not isinstance(expected, bool)
    ):
        assert math.isclose(actual, expected, rel_tol=1e-9, abs_tol=1e-12), f"{path}: {actual} != {expected}"
    else:
        assert actual == expected, f"{path}: {actual!r} != {expected!r}"


def set_path(data: dict[str, Any], path: tuple[str, ...], value: Any) -> None:
    for key in path[:-1]:
        data = data[key]
    data[path[-1]] = value


def batch_model(model: str, direction: str) -> type[BaseModel]:
    inp, out = MODEL_IO[model]  # type: ignore[index]
    return BatchRequest[inp] if direction == "input" else BatchResponse[out]  # type: ignore[valid-type]


# ---------------------------------------------------------------- 1 + 2: agent fixtures
# test data that is not a contract object (validated by its own test)
DATA_FIXTURES = {
    "language_eval.json",  # tests/unit/test_conversation_eval.py
    "city_samples.json",  # tests/e2e/test_city_samples.py
}


def test_every_fixture_is_covered() -> None:
    on_disk = {p.name for p in FIXTURES.glob("*.json")} - DATA_FIXTURES
    assert on_disk == set(AGENT_FIXTURES), f"untested or missing fixtures: {on_disk ^ set(AGENT_FIXTURES)}"
    model_files = {p.name for p in (FIXTURES / "models").glob("*.json")}
    assert model_files == {f"{m}.{d}.json" for m, d in MODEL_FIXTURES}


@pytest.mark.parametrize("name", sorted(AGENT_FIXTURES))
def test_agent_fixture_validates(name: str) -> None:
    model, contract = AGENT_FIXTURES[name]
    data = load_fixture(name)
    model.model_validate(data)
    if contract is not None:
        assert schema_errors(OUT_DIR / contract, data) == []


@pytest.mark.parametrize("name", sorted(AGENT_FIXTURES))
def test_agent_fixture_round_trips(name: str) -> None:
    model, _ = AGENT_FIXTURES[name]
    data = load_fixture(name)
    parsed = model.model_validate(data)
    dumped = parsed.model_dump(mode="json", exclude_unset=True)
    expected = copy.deepcopy(data)
    for path, value in ROUNDTRIP_NORMALISED.get(name, {}).items():
        set_path(expected, path, value)
    assert_json_close(dumped, expected)
    assert model.model_validate(dumped) == parsed


# ---------------------------------------------------------------- 3: exported agent contracts
@pytest.mark.parametrize("filename", sorted(EXPORTS))
def test_committed_agent_contract_matches_pydantic(filename: str) -> None:
    committed = load_json(OUT_DIR / filename)
    assert committed == build_schemas()[filename], (
        f"contracts/agents/{filename} differs from app/schemas. If the change is intended (additive, "
        "agreed in a contracts PR), run `.\\tasks.ps1 schemas` / `make schemas` and commit the result."
    )


def test_no_stray_agent_contracts() -> None:
    assert {p.name for p in OUT_DIR.glob("*.json")} == set(EXPORTS)


@pytest.mark.parametrize(
    "path", sorted([*OUT_DIR.glob("*.json"), *MODELS_DIR.glob("*.json")]), ids=lambda p: p.name
)
def test_contract_is_valid_2020_12_with_v1_id(path: Path) -> None:
    schema = load_json(path)
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert "/v1/" in schema["$id"]
    Draft202012Validator.check_schema(schema)


# ---------------------------------------------------------------- 4: model contracts
@pytest.mark.parametrize(("model", "direction"), MODEL_FIXTURES)
def test_model_fixture_validates_and_round_trips(model: str, direction: str) -> None:
    data = load_json(FIXTURES / "models" / f"{model}.{direction}.json")
    assert schema_errors(MODELS_DIR / f"{model}.{direction}.json", data) == []
    cls = batch_model(model, direction)
    parsed = cls.model_validate(data)
    assert_json_close(parsed.model_dump(mode="json", exclude_unset=True), data)


def test_model_fixture_outputs_align_with_inputs() -> None:
    for model in MODEL_IO:
        n_in = len(load_json(FIXTURES / "models" / f"{model}.input.json")["items"])
        n_out = len(load_json(FIXTURES / "models" / f"{model}.output.json")["items"])
        assert n_in == n_out, f"{model}: outputs must be one per input item, same order (M1)"


def _resolve(prop: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
    """Follow a local $ref and unwrap a nullable anyOf to its non-null branch."""
    if "anyOf" in prop:
        branches = [b for b in prop["anyOf"] if b.get("type") != "null"]
        assert len(branches) == 1, prop
        merged = {k: v for k, v in prop.items() if k != "anyOf"}
        return {**_resolve(branches[0], schema), **merged, "nullable": True}
    if "$ref" in prop:
        name = prop["$ref"].split("/")[-1]
        return _resolve(schema["$defs"][name], schema)
    return prop


COMPARED_KEYWORDS = ("type", "enum", "minimum", "maximum", "pattern", "minItems", "nullable")


@pytest.mark.parametrize(("model", "direction"), MODEL_FIXTURES)
def test_model_contract_matches_pydantic(model: str, direction: str) -> None:
    hand = load_json(MODELS_DIR / f"{model}.{direction}.json")
    item = hand["$defs"]["item"]
    inp, out = MODEL_IO[model]  # type: ignore[index]
    pyd = (inp if direction == "input" else out).model_json_schema()

    assert set(item["properties"]) == set(pyd["properties"]), "field names differ"
    assert set(item["required"]) == set(pyd.get("required", [])), "required fields differ"
    for name, hand_prop in item["properties"].items():
        h = _resolve(hand_prop, hand)
        p = _resolve(pyd["properties"][name], pyd)
        for kw in COMPARED_KEYWORDS:
            if kw in h or kw in p:
                assert h.get(kw) == p.get(kw), (
                    f"{model}.{direction}.{name}: {kw} {h.get(kw)!r} != {p.get(kw)!r}"
                )


def _item(model: str, direction: str) -> dict[str, Any]:
    item: dict[str, Any] = load_json(FIXTURES / "models" / f"{model}.{direction}.json")["items"][0]
    return item


BAD_MODEL_ITEMS: dict[str, tuple[str, str, Callable[[dict[str, Any]], None]]] = {
    "crowd level not an enum": ("crowd", "output", lambda d: d.update(crowd_level="Very High")),
    "seat_chance above 1": ("crowd", "output", lambda d: d.update(seat_chance=1.5)),
    "load_pct above 100": ("crowd", "output", lambda d: d.update(load_pct=120)),
    "missing model_version": ("crowd", "output", lambda d: d.pop("model_version")),
    "wrong model_version prefix": ("delay", "output", lambda d: d.update(model_version="crowd-v0.1.0-rules")),
    "route_id without city prefix": ("crowd", "input", lambda d: d.update(route_id="125")),
    "time without +05:30": ("crowd", "input", lambda d: d.update(departure_time="2026-11-10T08:45:00")),
    "time in UTC": ("delay", "input", lambda d: d.update(scheduled_departure="2026-11-10T03:15:00Z")),
    "unknown input field": ("crowd", "input", lambda d: d.update(crowd_hint="High")),
    "missing input field": ("eta", "input", lambda d: d.pop("api_eta_min")),
    "unknown city": ("lastmile", "input", lambda d: d.update(city="delhi")),
    "delay mode auto": ("delay", "input", lambda d: d.update(mode="auto")),
    "fare mode unknown": ("fare", "input", lambda d: d.update(mode="rickshaw")),
    "negative fare": ("fare", "output", lambda d: d.update(fare_inr=-1)),
    "safety stop without id": ("safety", "input", lambda d: d.update(entity_id=None)),
    "safety factor above 1": ("safety", "output", lambda d: d["factors"].update(lighting=1.2)),
    "rank hour 24": ("rank", "input", lambda d: d["context"].update(hour=24)),
}


@pytest.mark.parametrize("case", sorted(BAD_MODEL_ITEMS))
def test_bad_model_item_rejected_by_schema_and_pydantic(case: str) -> None:
    model, direction, mutate = BAD_MODEL_ITEMS[case]
    item = copy.deepcopy(_item(model, direction))
    mutate(item)
    batch = {"items": [item]}
    assert schema_errors(MODELS_DIR / f"{model}.{direction}.json", batch), "JSON Schema accepted a bad item"
    with pytest.raises(ValidationError):
        batch_model(model, direction).model_validate(batch)


def test_safety_route_rules() -> None:
    route = copy.deepcopy(load_json(FIXTURES / "models" / "safety.input.json")["items"][1])
    path = MODELS_DIR / "safety.input.json"
    for mutate in (lambda d: d.update(entity_id="PUN:S_1"), lambda d: d.update(polyline=None)):
        bad = copy.deepcopy(route)
        mutate(bad)
        assert schema_errors(path, {"items": [bad]})
        with pytest.raises(ValidationError):
            batch_model("safety", "input").model_validate({"items": [bad]})
