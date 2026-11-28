"""Backend Guide §10.4 steps 2 and 4 against the running ml-serving container (docker compose --profile ml).

    $env:ML_REGISTRY_FILE='registry_staging.json'; docker compose --profile ml up -d ml-serving
    $env:ML_SERVING_URL='http://127.0.0.1:9001'; pytest tests/integration/test_ml_serving_live.py

Skipped when nothing answers at ML_SERVING_URL (default http://127.0.0.1:9001, the ML_PORT of this repo).
One keep-alive client, like the backend's ModelClient.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from typing import Any

import httpx
import pytest
from jsonschema import Draft202012Validator, FormatChecker

from app.clients.model_client import CallRecord, ModelClient
from app.core.config import Settings
from app.stubs import RULES_VERSIONS, STUBS
from tests.conftest import FIXTURES, ROOT
from tests.contract.test_stubs import random_items

# 127.0.0.1, not localhost: on Windows "localhost" tries IPv6 first and adds ~200 ms per new connection
URL = os.environ.get("ML_SERVING_URL", "http://127.0.0.1:9001")
MODELS = ("crowd", "delay", "eta", "safety", "lastmile", "fare", "rank")


def _registry() -> dict[str, Any] | None:
    try:
        r = httpx.get(f"{URL}/registry", timeout=2)
        r.raise_for_status()
        data: dict[str, Any] = r.json()
        return data
    except (httpx.HTTPError, ValueError):
        return None


REGISTRY = _registry()
pytestmark = pytest.mark.skipif(REGISTRY is None, reason=f"ml-serving not reachable at {URL}")


@pytest.mark.parametrize("model", MODELS)
def test_live_endpoint_matches_contract(model: str) -> None:
    schema = json.loads((ROOT / "contracts" / "models" / f"{model}.output.json").read_text())
    v = Draft202012Validator(schema, format_checker=FormatChecker())
    items = json.loads((FIXTURES / "models" / f"{model}.input.json").read_text())["items"] + random_items(
        model, 29
    )
    r = httpx.post(f"{URL}/predict/{model}", json={"items": items}, timeout=5)
    assert r.status_code == 200
    out = r.json()["items"]
    assert len(out) == len(items) and list(v.iter_errors({"items": out})) == []
    assert REGISTRY is not None
    status = REGISTRY["models"][model]
    assert {o["model_version"] for o in out} == {status["serving"]}
    assert r.headers["X-Model-Fallback"] == "false"
    if status["kind"] == "rules":
        assert out == STUBS[model](items)


@pytest.mark.parametrize("model", MODELS)
def test_live_latency_30_items(model: str) -> None:
    body = {"items": random_items(model, 30)}
    best = float("inf")
    with httpx.Client(base_url=URL, timeout=5) as http:
        http.post(f"/predict/{model}", json=body)  # warm up (connection + first predict)
        for _ in range(5):
            start = time.perf_counter()
            assert http.post(f"/predict/{model}", json=body).status_code == 200
            best = min(best, (time.perf_counter() - start) * 1000)
    assert best < 200, f"{model}: {best:.1f} ms"


def test_use_stub_crowd_false_against_container() -> None:
    assert REGISTRY is not None
    records: list[CallRecord] = []

    async def logger(rec: CallRecord) -> None:
        records.append(rec)

    async def run() -> Any:
        client = ModelClient(settings=Settings(MODEL_BASE_URL=URL, USE_STUB_CROWD=False), call_logger=logger)
        res = await client.predict("crowd", random_items("crowd", 30))
        await client.aclose()
        return res

    res = asyncio.run(run())
    serving = REGISTRY["models"]["crowd"]["serving"]
    assert res.used_stub is False and res.model_version == serving and records[0].model_version == serving
    if serving != RULES_VERSIONS["crowd"] and serving.endswith("-sim"):
        assert res.warnings == ["crowd_is_estimate"]  # simulated model: still an estimate
