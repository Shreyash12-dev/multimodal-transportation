"""Switching a model from stub to real (Backend Guide §10.4, steps 2-5), run in-process against ml-serving
with a staging registry of small trained (simulated) models:

2. contract tests run the stub AND the real endpoint against contracts/models (fixtures + the ML person's
   1,000 test cases);
3. stub vs real on the same inputs (comparison.json from compare.py);
4. latency 30 items < 200 ms, and a timeout falls back to the stub;
5. USE_STUB_<MODEL>=false through ModelClient: served by the trained version, logged with its model_version,
   still labelled an estimate because it is simulated (CLAUDE.md rule 11).
The same checks against the live container: tests/integration/test_ml_serving_live.py.
"""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator, FormatChecker

from app.clients.model_client import CallRecord, ModelClient
from app.core.config import Settings
from app.stubs import RULES_VERSIONS, STUBS
from ml.scripts.approve_model import approve
from ml.serving.main import create_app
from ml.serving.settings import ServingSettings
from tests.conftest import FIXTURES, ROOT
from tests.contract.test_stubs import random_items
from tests.ml_support import SIM_VERSION

CONTRACTS = ROOT / "contracts" / "models"
SWAP_MODELS = ("crowd", "delay", "eta", "lastmile", "safety")


def validator(model: str, direction: str) -> Draft202012Validator:
    schema = json.loads((CONTRACTS / f"{model}.{direction}.json").read_text(encoding="utf-8"))
    return Draft202012Validator(schema, format_checker=FormatChecker())


@pytest.fixture(scope="module")
def staging(trained_travelai: Path, tmp_path_factory: pytest.TempPathFactory) -> ServingSettings:
    """Every better-than-stub model approved for staging (approve_model.py --stage staging)."""
    import shutil

    travelai = tmp_path_factory.mktemp("swap") / "TravelAI"
    shutil.copytree(trained_travelai, travelai)
    for model in SWAP_MODELS:
        folder = "ranker" if model == "rank" else model
        report = json.loads((travelai / "03_models" / folder / SIM_VERSION / "comparison.json").read_text())
        if report["better"]:
            approve(travelai, model, SIM_VERSION, stage="staging")
    return ServingSettings(
        registry_path=travelai / "06_serving_bundle" / "registry_staging.json",
        bundle_dir=travelai / "06_serving_bundle",
        models_dir=travelai / "03_models",
        contracts_dir=CONTRACTS,
    )


@pytest.fixture(scope="module")
def serving(staging: ServingSettings) -> TestClient:
    """Shape checks use a 2 s model timeout so a busy test machine never turns them into fallback runs; the
    150 ms production timeout and the 200 ms latency budget are tested on their own below."""
    import dataclasses

    return TestClient(create_app(dataclasses.replace(staging, predict_timeout_ms=2000)))


def served(serving: TestClient, model: str) -> str:
    return str(serving.get("/registry").json()["models"][model]["serving"])


def cases(staging: ServingSettings, model: str) -> list[dict[str, Any]]:
    path = staging.models_dir / model / SIM_VERSION / "test_cases.jsonl"
    return [json.loads(line)["item"] for line in path.read_text(encoding="utf-8").splitlines()]


# ---------------------------------------------------------------- step 2: both against the schemas
@pytest.mark.parametrize("model", SWAP_MODELS)
def test_stub_and_real_endpoint_match_the_contract(
    serving: TestClient, staging: ServingSettings, model: str
) -> None:
    fixture = json.loads((FIXTURES / "models" / f"{model}.input.json").read_text())["items"]
    items = fixture + cases(staging, model) + random_items(model, 50)
    out_v = validator(model, "output")
    stub_out = STUBS[model](items)
    assert list(out_v.iter_errors({"items": stub_out})) == []
    real_out = []
    for i in range(0, len(items), 30):  # the backend's batch size (Doc 1 §4 rule 5)
        r = serving.post(f"/predict/{model}", json={"items": items[i : i + 30]})
        assert r.status_code == 200 and r.headers["X-Model-Fallback"] == "false"
        real_out.extend(r.json()["items"])
    errors = list(out_v.iter_errors({"items": real_out}))
    assert errors == [], f"{errors[0].json_path}: {errors[0].message}" if errors else ""
    assert len(real_out) == len(items)
    version = served(serving, model)
    assert {o["model_version"] for o in real_out} == {version}
    assert version == f"{model}-{SIM_VERSION}" or version == RULES_VERSIONS[model]


def test_at_least_one_trained_model_is_live(serving: TestClient) -> None:
    status = serving.get("/registry").json()["models"]
    live = [m for m in SWAP_MODELS if status[m]["kind"] == "lightgbm"]
    assert live, status
    assert all(status[m]["load_error"] is None for m in SWAP_MODELS)


# ---------------------------------------------------------------- step 3: same inputs, comparison read
@pytest.mark.parametrize("model", SWAP_MODELS)
def test_comparison_on_the_same_1000_cases(staging: ServingSettings, model: str) -> None:
    report = json.loads((staging.models_dir / model / SIM_VERSION / "comparison.json").read_text())
    assert report["test_cases"] == 1000 and report["stub_version"] == RULES_VERSIONS[model]
    assert report["primary_metric"]["name"] in report["stub"]


# ---------------------------------------------------------------- step 4: latency and timeout fallback
@pytest.mark.parametrize("model", SWAP_MODELS)
def test_latency_30_items_real_endpoint(serving: TestClient, staging: ServingSettings, model: str) -> None:
    body = {"items": cases(staging, model)[:30]}
    serving.post(f"/predict/{model}", json=body)
    best = float("inf")
    for _ in range(5):
        start = time.perf_counter()
        assert serving.post(f"/predict/{model}", json=body).status_code == 200
        best = min(best, (time.perf_counter() - start) * 1000)
    assert best < 200, f"{model}: {best:.1f} ms"


def test_slow_trained_model_falls_back_to_rules(staging: ServingSettings) -> None:
    client = TestClient(create_app(staging))
    slot = client.app.state.service.registry.slots["crowd"]  # type: ignore[attr-defined]
    if slot.primary.kind != "lightgbm":
        pytest.skip("crowd not staged")
    real = slot.primary.predict

    def slow(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        time.sleep(0.4)
        return real(items)

    slot.primary.predict = slow  # type: ignore[method-assign]
    items = random_items("crowd", 5)
    r = client.post("/predict/crowd", json={"items": items})
    assert r.headers["X-Model-Fallback"] == "true"
    assert r.json()["items"] == STUBS["crowd"](items)


# ---------------------------------------------------------------- step 5: USE_STUB_CROWD=false via
# ModelClient
class SlowTransport(httpx.ASGITransport):
    """ml-serving that answers late, so the timeout test does not depend on the machine's speed."""

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(0.5)
        return await super().handle_async_request(request)


def model_client(
    serving: TestClient, slow: bool = False, **flags: Any
) -> tuple[ModelClient, list[CallRecord]]:
    records: list[CallRecord] = []

    async def logger(rec: CallRecord) -> None:
        records.append(rec)

    transport = (SlowTransport if slow else httpx.ASGITransport)(app=serving.app)
    http = httpx.AsyncClient(transport=transport, base_url="http://ml-serving")
    settings = Settings(**{"MODEL_BASE_URL": "http://ml-serving", "MODEL_TIMEOUT_MS": 2000, **flags})
    return ModelClient(settings=settings, http=http, call_logger=logger), records


def test_use_stub_crowd_false_uses_the_trained_model(serving: TestClient) -> None:
    if served(serving, "crowd") == RULES_VERSIONS["crowd"]:
        pytest.skip("crowd not better than the stub in this run")
    client, records = model_client(serving, USE_STUB_CROWD=False)
    items = json.loads((FIXTURES / "models" / "crowd.input.json").read_text())["items"]

    async def run() -> Any:
        res = await client.predict("crowd", items, request_id="r_swap")
        await client.aclose()
        return res

    res = asyncio.run(run())
    assert res.used_stub is False and res.error is None
    assert res.model_version == f"crowd-{SIM_VERSION}"
    assert res.is_rules is False and res.is_estimate is True
    assert res.warnings == ["crowd_is_estimate"]  # simulated: never presented as accurate
    assert records and records[0].model_version == f"crowd-{SIM_VERSION}" and records[0].used_stub is False


def test_flag_true_rolls_back_to_the_stub(serving: TestClient) -> None:
    client, records = model_client(serving, USE_STUB_CROWD=True)
    items = random_items("crowd", 3)

    async def run() -> Any:
        res = await client.predict("crowd", items)
        await client.aclose()
        return res

    res = asyncio.run(run())
    assert res.used_stub is True and res.items == STUBS["crowd"](items)
    assert records[0].model_version == RULES_VERSIONS["crowd"]


def test_model_client_timeout_falls_back_to_stub(serving: TestClient) -> None:
    client, records = model_client(serving, slow=True, USE_STUB_DELAY=False, MODEL_TIMEOUT_MS=50)
    items = random_items("delay", 30)

    async def run() -> Any:
        res = await client.predict("delay", items)
        await client.aclose()
        return res

    res = asyncio.run(run())
    assert res.used_stub is True and res.items == STUBS["delay"](items)
    assert res.warnings == ["delay_is_estimate"] and records[0].error
