"""Export the Pydantic agent/app schemas to contracts/agents/*.json (Backend Guide §7).

Run with `make schemas` or `.\\tasks.ps1 schemas`. tests/contract fails if the committed files differ
from what this script produces, so a contract can never change silently.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.schemas.journey import Journey  # noqa: E402
from app.schemas.request import OrchestratorInput, ParsedRequest  # noqa: E402
from app.schemas.response import (  # noqa: E402
    AlertsResponse,
    BookingRequest,
    BookingResponse,
    BookingsResponse,
    ConfigResponse,
    FeedbackRequest,
    FeedbackResponse,
    FinalResponse,
    PlaceSuggestResponse,
    Preferences,
    TokenResponse,
    VoiceUploadResponse,
)
from app.schemas.scoring import ScoredJourney  # noqa: E402

CONTRACT_VERSION = "v1"
BASE_ID = f"https://contracts.travel-agent.dev/agents/{CONTRACT_VERSION}"
OUT_DIR = ROOT / "contracts" / "agents"

EXPORTS: dict[str, type[BaseModel]] = {
    "parsed_request.json": ParsedRequest,
    "journey.json": Journey,
    "scored_journey.json": ScoredJourney,
    "final_response.json": FinalResponse,
    "orchestrator_input.json": OrchestratorInput,
    "booking_request.json": BookingRequest,
    "booking_response.json": BookingResponse,
    "bookings_response.json": BookingsResponse,
    "feedback_request.json": FeedbackRequest,
    "feedback_response.json": FeedbackResponse,
    "preferences.json": Preferences,
    "config.json": ConfigResponse,
    "place_suggestions.json": PlaceSuggestResponse,
    "alerts.json": AlertsResponse,
    "auth_tokens.json": TokenResponse,
    "voice_upload.json": VoiceUploadResponse,
}


def build_schemas() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for filename, model in EXPORTS.items():
        schema = model.model_json_schema(mode="validation")
        out[filename] = {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": f"{BASE_ID}/{filename}",
            **schema,
        }
    return out


def render(schema: dict[str, Any]) -> str:
    return json.dumps(schema, indent=2, ensure_ascii=False) + "\n"


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for filename, schema in build_schemas().items():
        (OUT_DIR / filename).write_text(render(schema), encoding="utf-8", newline="\n")
        print(f"wrote contracts/agents/{filename}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
