"""Record the sample answers of the public web demo into frontend/mocks/samples/.

    python -m tests.web_demo_samples          (from the repo root; no database, Redis or network)

The backend's own orchestrator plans the trips on committed test data, so the web demo shows real output of
this code and nothing hand-written:
  pune    the acceptance demo on tests/fixtures/demo_gtfs and its fixture-only fare table (bus Rs 35 first,
          Metro + auto about Rs 120 removed), as tests/e2e/test_demo_request.py
  mumbai  the sample trips of tests/fixtures/city_samples.json on the recorded OpenTripPlanner answers, as
  nashik  tests/e2e/test_city_samples.py, with a budget (Mumbai Rs 100, Nashik Rs 50)
Each trip is recorded in en, hi and mr. Every model is its rule-based stub. Journey ids get the city in them,
so the demo's booking can tell the trips apart.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

from app.agents.orchestrator.agent import Orchestrator, OrchestratorDeps
from app.agents.orchestrator.state import UserContext
from app.data.reference import StaticReferenceData
from app.schemas.request import OrchestratorInput
from app.stubs import fare_stub
from tests.conftest import ROOT, demo_fare_rows
from tests.demo_planner import demo_form_request, demo_planner, demo_reference, no_weather
from tests.e2e.test_city_samples import form_request, replay
from tests.journey_builders import spy

OUT = ROOT / "frontend" / "mocks" / "samples"
LANGUAGES = ("en", "hi", "mr")
CITIES = ("pune", "mumbai", "nashik")
# The budgets of the web demo's sample sentences (frontend/src/demo/samples.ts); Pune's is in its request.
BUDGET_INR = {"mumbai": 100, "nashik": 50}


def orchestrator(city: str) -> Orchestrator:
    common: dict[str, Any] = {
        "models": spy(),
        "use_cache": False,
        "weather": no_weather,
        "next_bus_otp": False,
    }
    if city == "pune":
        return Orchestrator(
            OrchestratorDeps(route_planner=demo_planner, reference=demo_reference(), **common)
        )
    return Orchestrator(OrchestratorDeps(routing=replay(city), reference=StaticReferenceData(), **common))


def request(city: str, language: str) -> OrchestratorInput:
    if city == "pune":
        return OrchestratorInput.model_validate(demo_form_request(f"r_pune{language}", language))
    body = form_request(city, language).model_dump(mode="json", by_alias=True, exclude_unset=True)
    body["form"]["constraints"]["max_cost_inr"] = BUDGET_INR[city]
    return OrchestratorInput.model_validate(body)


def with_city_ids(answer: dict[str, Any], city: str) -> dict[str, Any]:
    ids = {r["journey"]["journey_id"] for r in answer.get("recommendations", [])}
    ids |= {r["journey_id"] for r in answer.get("removed", [])}

    def rename(value: Any) -> Any:
        if isinstance(value, dict):
            return {k: rename(v) for k, v in value.items()}
        if isinstance(value, list):
            return [rename(v) for v in value]
        if isinstance(value, str) and value in ids:
            return value.replace("j_", f"j_{city}_", 1)
        return value

    renamed: dict[str, Any] = rename(answer)
    return renamed


async def record(city: str) -> dict[str, Any]:
    answers = {}
    for language in LANGUAGES:
        outcome = await orchestrator(city).run(
            request(city, language), UserContext(user_id="u_demo", language=language)
        )
        answer = outcome.response.model_dump(mode="json", by_alias=True, exclude_unset=True)
        assert answer["status"] == "ok" and answer["language"] == language, answer
        # a run's own timing would change the file on every recording
        answer["latency_ms"] = 300
        answers[language] = with_city_ids(answer, city)
    return answers


async def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for city in CITIES:
        if city == "pune":
            fare_stub.set_fare_rules(demo_fare_rows())
        else:
            fare_stub.reset_fare_rules()
        answers = await record(city)
        text = json.dumps(answers, ensure_ascii=False, indent=2) + "\n"
        (OUT / f"{city}.json").write_text(text, encoding="utf-8", newline="\n")
        best = answers["en"]
        print(f"{city}: {best['explanation_text']}")
        print(f"  removed: {best.get('removed')}  warnings: {best.get('warnings')}")


if __name__ == "__main__":
    asyncio.run(main())
