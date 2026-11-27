"""Phase 0 smoke tests: app boots, config loads, error format, log rounding, deadline helper."""

from __future__ import annotations

import asyncio
import json
import logging

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.errors import NotFound
from app.core.logging import JsonFormatter, request_id_var, round_coords
from app.core.timing import GLOBAL_DEADLINE_MS, NODE_BUDGET_MS, Deadline, run_with_budget


def test_health(client: TestClient) -> None:
    r = client.get("/health", headers={"X-Request-ID": "r_test0001"})
    assert r.status_code == 200
    body = r.json()
    # ok when db, redis and otp answer; degraded otherwise (still 200: the API itself is up)
    assert body["status"] in ("ok", "degraded")
    assert set(body["checks"]) == {"db", "redis", "otp", "ml", "lang"}
    assert r.headers["X-Request-ID"] == "r_test0001"


def test_request_id_generated(client: TestClient) -> None:
    r = client.get("/health")
    assert r.headers["X-Request-ID"].startswith("r_")


def test_error_format(client: TestClient) -> None:
    r = client.get("/nope", headers={"X-Request-ID": "r_err00001"})
    assert r.status_code == 404
    assert r.json() == {"error": {"code": "not_found", "message": "Not Found"}, "request_id": "r_err00001"}


def test_app_error_handler() -> None:
    from app.main import create_app

    app = create_app()

    @app.get("/boom")
    async def boom() -> None:
        raise NotFound("plan expired")

    r = TestClient(app).get("/boom")
    assert r.status_code == 404
    assert r.json()["error"] == {"code": "not_found", "message": "plan expired"}


def test_settings_defaults(monkeypatch: object) -> None:
    s = Settings(_env_file=None)  # type: ignore[call-arg]
    assert s.MIN_P_ON_TIME == 0.7
    assert s.MODEL_TIMEOUT_MS == 300
    assert s.DEMO_MODE is True and s.DEMO_OTP == "123456"
    assert all(s.use_stub(m) for m in ("crowd", "delay", "eta", "safety", "lastmile", "fare", "rank"))


def test_cors_origins_from_csv() -> None:
    s = Settings(_env_file=None, CORS_ORIGINS="http://a, http://b")  # type: ignore[call-arg]
    assert s.CORS_ORIGINS == ["http://a", "http://b"]


def test_round_coords_nested() -> None:
    data = {"origin": {"lat": 18.591312, "lon": 73.738934}, "legs": [{"lat": 18.52934, "name": "x"}]}
    assert round_coords(data) == {
        "origin": {"lat": 18.591, "lon": 73.739},
        "legs": [{"lat": 18.529, "name": "x"}],
    }


def test_json_log_has_request_id_and_rounded_coords() -> None:
    token = request_id_var.set("r_log00001")
    try:
        rec = logging.makeLogRecord({"msg": "plan", "levelname": "INFO", "user_location": {"lat": 18.59131}})
        out = json.loads(JsonFormatter().format(rec))
    finally:
        request_id_var.reset(token)
    assert out["request_id"] == "r_log00001"
    assert out["user_location"] == {"lat": 18.591}


def test_deadline_and_budgets() -> None:
    now = [0.0]
    d = Deadline(clock=lambda: now[0])
    assert d.budget_ms == GLOBAL_DEADLINE_MS == 1800
    assert sum(NODE_BUDGET_MS.values()) == 2000
    assert d.node_timeout_ms("route_planner") == 400
    now[0] = 1.7
    assert d.node_timeout_ms("route_planner") == 100
    now[0] = 1.9
    assert d.expired() and d.node_timeout_ms("decision") == 0


def test_run_with_budget_falls_back() -> None:
    async def slow() -> str:
        await asyncio.sleep(0.2)
        return "real"

    async def fails() -> str:
        raise RuntimeError("down")

    async def fast() -> str:
        return "real"

    async def go() -> None:
        assert (await run_with_budget(slow, 20, lambda: "stub"))[:2] == ("stub", True)
        assert (await run_with_budget(fails, 100, lambda: "stub"))[:2] == ("stub", True)
        assert (await run_with_budget(fast, 100, lambda: "stub"))[:2] == ("real", False)

    asyncio.run(go())
