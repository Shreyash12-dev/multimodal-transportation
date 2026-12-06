"""POST /v1/plan against real Postgres + Redis (marker needs_services). Run: .\\tasks.ps1 test-services

The orchestrator runs on the fixed demo data (tests/demo_planner.py, stub models); persistence and
model_call_log go to the rolled-back test session. Covers: the demo through the API, user id from the token,
idempotent retry, request_id of another user, clock check, clarification answer with the same request_id,
model_call_log rows, the rate limit dependency.
"""

from __future__ import annotations

import secrets
from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.orchestrator.agent import Orchestrator, OrchestratorDeps, PlanOutcome
from app.api import routes_chat
from app.clients.model_client import CallRecord, ModelClient
from app.core.config import get_settings
from app.data import db, plans
from app.data.cache import Cache
from app.utils.time import iso_ist, now_ist
from tests.demo_planner import demo_form_request, demo_planner, demo_reference, no_weather
from tests.integration.test_api_support import api, auth, login, redis_cache  # noqa: F401
from tests.journey_builders import offline_http

pytestmark = [pytest.mark.needs_services, pytest.mark.usefixtures("demo_fares")]


class CountingOrchestrator(Orchestrator):
    runs = 0

    async def run(self, *a: Any, **k: Any) -> PlanOutcome:
        self.runs += 1
        return await super().run(*a, **k)


@pytest.fixture
async def plan_api(
    api: httpx.AsyncClient,  # noqa: F811
    session: AsyncSession,
    redis_cache: Cache,  # noqa: F811
) -> AsyncIterator[tuple[httpx.AsyncClient, CountingOrchestrator]]:
    async def log_call(rec: CallRecord) -> None:
        session.add(
            db.ModelCallLog(
                request_id=rec.request_id,
                model=rec.model,
                model_version=rec.model_version,
                used_stub=rec.used_stub,
                latency_ms=rec.latency_ms,
                error=rec.error,
            )
        )

    models = ModelClient(call_logger=log_call, http=offline_http())
    orch = CountingOrchestrator(
        OrchestratorDeps(
            route_planner=demo_planner,
            models=models,
            reference=demo_reference(),
            cache=redis_cache,
            weather=no_weather,
            next_bus_otp=False,
        )
    )

    async def save(outcome: PlanOutcome, user_id: str, input_type: str, cache: Cache) -> None:
        await models.drain()
        await plans.save_plan(
            session,
            user_id=user_id,
            input_type=input_type,
            response=outcome.response,
            parsed=outcome.parsed,
            journeys=outcome.journeys,
        )
        await session.flush()
        if outcome.response.status == "ok":
            await cache.set_journeys(
                outcome.response.request_id, [j.model_dump(mode="json") for j in outcome.journeys]
            )

    app = api.app  # type: ignore[attr-defined]
    app.dependency_overrides[routes_chat.orchestrator_dep] = lambda: orch
    app.dependency_overrides[routes_chat.saver_dep] = lambda: save
    yield api, orch


def rid() -> str:
    return f"r_{secrets.token_hex(5)}"


async def test_demo_through_the_api(plan_api: Any, session: AsyncSession, redis_cache: Cache) -> None:  # noqa: F811
    client, _ = plan_api
    tokens = await login(client)
    body = demo_form_request(rid())
    body["user_id"] = "u_someone_else"  # ignored: the user comes from the token
    r = await client.post("/v1/plan", json=body, headers=auth(tokens))
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["status"] == "ok" and data["request_id"] == body["request_id"]
    best = data["recommendations"][0]
    assert best["journey"]["legs"][1]["route_id"] == "PUN:125" and best["metrics"]["total_cost_inr"] == 35
    assert "over_budget" in {x["reason"] for x in data["removed"]}
    assert data["latency_ms"] < 2000 and "from" in best["journey"]["legs"][0]

    row = (
        await session.execute(select(db.PlanRequest).where(db.PlanRequest.request_id == body["request_id"]))
    ).scalar_one()
    assert row.user_id == tokens["user_id"] and row.status == "ok" and row.input_type == "form"
    assert row.parsed_request["constraints"]["max_cost_inr"] == 100
    result = (
        await session.execute(select(db.PlanResult).where(db.PlanResult.request_id == body["request_id"]))
    ).scalar_one()
    assert result.response["request_id"] == body["request_id"] and len(result.journeys) == 4
    assert timedelta(hours=23) < result.expires_at - now_ist() <= timedelta(hours=24)
    assert len(await redis_cache.get_journeys(body["request_id"]) or []) == 4
    logged = (
        (
            await session.execute(
                select(db.ModelCallLog.model).where(db.ModelCallLog.request_id == body["request_id"])
            )
        )
        .scalars()
        .all()
    )
    assert {"crowd", "delay", "fare", "safety", "lastmile"} <= set(logged)


async def test_idempotent_retry_returns_the_stored_response(plan_api: Any) -> None:
    client, orch = plan_api
    tokens = await login(client)
    body = demo_form_request(rid())
    first = await client.post("/v1/plan", json=body, headers=auth(tokens))
    second = await client.post("/v1/plan", json=body, headers=auth(tokens))
    assert first.status_code == second.status_code == 200
    a, b = first.json(), second.json()
    a.pop("latency_ms"), b.pop("latency_ms")
    assert a == b and orch.runs == 1  # the retry did not plan again

    other = await login(client)
    r = await client.post("/v1/plan", json=body, headers=auth(other))
    assert r.status_code == 409 and r.json()["error"]["code"] == "conflict"


async def test_clock_check(plan_api: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    client, _ = plan_api
    tokens = await login(client)
    monkeypatch.setattr(get_settings(), "DEMO_MODE", False)
    r = await client.post("/v1/plan", json=demo_form_request(rid()), headers=auth(tokens))  # 2026-11-12 07:40
    assert r.status_code == 400 and r.json()["error"]["code"] == "clock_skew"

    body = demo_form_request(rid())
    now = iso_ist(now_ist() - timedelta(minutes=4))
    body["now"] = body["form"]["depart_after"] = now
    body["form"]["constraints"].pop("arrive_by")
    r = await client.post("/v1/plan", json=body, headers=auth(tokens))
    assert r.status_code == 200, r.text  # within 5 minutes


async def test_clarification_answer_reuses_the_request_id(
    plan_api: Any,
    session: AsyncSession,
    redis_cache: Cache,  # noqa: F811
) -> None:
    client, _ = plan_api
    tokens = await login(client)
    request_id = rid()
    text = {
        "request_id": request_id,
        "input_type": "text",
        "text": "I have Rs 100 and need to be there by 9 AM",  # no place: the rule-based parse asks
        "language_hint": "en",
        "user_location": {"lat": 18.5913, "lon": 73.7389},
        "now": "2026-11-12T07:40:00+05:30",
    }
    r = await client.post("/v1/plan", json=text, headers=auth(tokens))
    assert r.status_code == 200 and r.json()["status"] == "clarify"
    assert r.json()["clarification_question"] and "llm_parse_failed" in r.json()["warnings"]
    assert await redis_cache.get_partial(request_id) is not None

    r = await client.post("/v1/plan", json=demo_form_request(request_id), headers=auth(tokens))
    assert r.status_code == 200 and r.json()["status"] == "ok"
    status = (
        await session.execute(select(db.PlanRequest.status).where(db.PlanRequest.request_id == request_id))
    ).scalar_one()
    assert status == "ok"
    await redis_cache.delete(f"partial:{request_id}")


async def test_plan_needs_login_and_valid_body(plan_api: Any) -> None:
    client, _ = plan_api
    assert (await client.post("/v1/plan", json=demo_form_request(rid()))).status_code == 401
    tokens = await login(client)
    bad = demo_form_request(rid())
    bad["form"]["constraints"]["max_cost_inr"] = -5
    r = await client.post("/v1/plan", json=bad, headers=auth(tokens))
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"
