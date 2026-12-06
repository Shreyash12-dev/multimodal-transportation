"""ModelClient (Backend Guide §10.1): flag -> stub without HTTP, success, timeout/HTTP/schema errors -> stub +
warning, warning mapping per model, concurrent calls, asynchronous model_call_log."""

from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx
import pytest
import respx

from app.clients.model_client import CallRecord, ModelClient, is_simulated_version, warnings_for
from app.core.config import Settings
from app.stubs import STUBS
from tests.contract.test_stubs import random_items

BASE = "http://ml.test"


def settings(**flags: bool) -> Settings:
    stub_all = {f"USE_STUB_{m.upper()}": True for m in STUBS}
    stub_all.update({k.upper(): v for k, v in flags.items()})
    return Settings(_env_file=None, MODEL_BASE_URL=BASE, MODEL_TIMEOUT_MS=300, **stub_all)  # type: ignore[call-arg]


class Recorder:
    def __init__(self) -> None:
        self.records: list[CallRecord] = []

    async def __call__(self, record: CallRecord) -> None:
        self.records.append(record)


def client(rec: Recorder | None = None, **flags: bool) -> ModelClient:
    return ModelClient(settings=settings(**flags), call_logger=rec)


def remote_items(model: str, items: list[dict[str, Any]], version: str) -> dict[str, Any]:
    return {"items": [{**o, "model_version": version} for o in STUBS[model](items)]}


# ---------------------------------------------------------------- flag on: stub, no HTTP
@respx.mock(base_url=BASE, assert_all_called=False)
async def test_flag_on_uses_stub_without_http(respx_mock: respx.MockRouter) -> None:
    route = respx_mock.post("/predict/crowd")
    rec = Recorder()
    mc = client(rec)
    items = random_items("crowd", 5)
    res = await mc.predict("crowd", items, request_id="r_test1")
    await mc.aclose()
    assert not route.called
    assert res.items == STUBS["crowd"](items) and res.used_stub and res.is_rules
    assert res.model_version == "crowd-v0.1.0-rules" and res.warnings == ["crowd_is_estimate"]
    assert rec.records == [CallRecord("r_test1", "crowd", "crowd-v0.1.0-rules", True, res.latency_ms, None)]


# ---------------------------------------------------------------- success
@respx.mock(base_url=BASE)
async def test_remote_success(respx_mock: respx.MockRouter) -> None:
    items = random_items("delay", 4)
    route = respx_mock.post("/predict/delay").respond(json=remote_items("delay", items, "delay-v0.2.0-lgbm"))
    rec = Recorder()
    mc = client(rec, use_stub_delay=False)
    res = await mc.predict("delay", items, request_id="r_ok")
    await mc.aclose()
    assert route.call_count == 1
    import json as _json

    assert _json.loads(route.calls.last.request.content) == {"items": items}
    assert not res.used_stub and not res.is_rules and res.error is None
    assert res.model_version == "delay-v0.2.0-lgbm" and res.warnings == []
    assert rec.records[0].used_stub is False and rec.records[0].model_version == "delay-v0.2.0-lgbm"


@respx.mock(base_url=BASE)
async def test_serving_rules_version_still_flags_estimate(respx_mock: respx.MockRouter) -> None:
    items = random_items("crowd", 3)
    respx_mock.post("/predict/crowd").respond(json={"items": STUBS["crowd"](items)})
    mc = client(use_stub_crowd=False)
    res = await mc.predict("crowd", items)
    await mc.aclose()
    assert not res.used_stub and res.is_rules and res.warnings == ["crowd_is_estimate"]


# ---------------------------------------------------------------- failures -> stub + warning
@pytest.mark.parametrize(
    ("case", "side_effect", "response"),
    [
        ("timeout", httpx.ReadTimeout("slow"), None),
        ("connect", httpx.ConnectError("refused"), None),
        ("http_500", None, httpx.Response(500, json={"error": "boom"})),
        ("not_json", None, httpx.Response(200, content=b"<html>")),
        ("bad_schema", None, "bad_schema"),
        ("wrong_count", None, "wrong_count"),
    ],
)
async def test_failures_fall_back_to_stub(case: str, side_effect: Exception | None, response: Any) -> None:
    items = random_items("safety", 3)
    with respx.mock(base_url=BASE) as router:
        route = router.post("/predict/safety")
        if side_effect is not None:
            route.side_effect = side_effect
        elif response == "bad_schema":
            route.respond(json={"items": [{**o, "safety_score": 1.7} for o in STUBS["safety"](items)]})
        elif response == "wrong_count":
            route.respond(json={"items": STUBS["safety"](items)[:-1]})
        else:
            route.mock(return_value=response)
        rec = Recorder()
        mc = client(rec, use_stub_safety=False)
        res = await mc.predict("safety", items, request_id="r_fail")
        await mc.aclose()
    assert route.called
    assert res.items == STUBS["safety"](items)
    assert res.used_stub and res.error and res.warnings == ["safety_is_estimate"]
    assert rec.records[0].used_stub is True and rec.records[0].error == res.error


async def test_slow_model_times_out_within_budget() -> None:
    async def slow(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(1.0)
        return httpx.Response(200, json={"items": []})

    http = httpx.AsyncClient(base_url=BASE, transport=httpx.MockTransport(slow))
    mc = ModelClient(settings=settings(use_stub_eta=False), http=http, call_logger=None)
    items = random_items("eta", 2)
    start = time.perf_counter()
    res = await mc.predict("eta", items)
    elapsed = time.perf_counter() - start
    await http.aclose()
    assert elapsed < 0.6  # 300 ms budget, not the 1 s the model would take
    assert res.used_stub and "TimeoutError" in (res.error or "") and res.warnings == ["traffic_unavailable"]


# ---------------------------------------------------------------- warning mapping
def test_warning_mapping() -> None:
    bus = STUBS["fare"](random_items("fare", 30))
    assert warnings_for("fare", [f for f in bus if not f["is_estimate"]], is_estimate=True) == []
    assert warnings_for("fare", bus, is_estimate=False) == ["fare_is_estimate"]  # the fare's own flag
    assert warnings_for("eta", [{"x": 1}], is_estimate=True) == ["traffic_unavailable"]
    assert warnings_for("lastmile", [{"x": 1}], is_estimate=True) == []
    assert warnings_for("rank", [{"x": 1}], is_estimate=True) == []
    assert warnings_for("delay", [{"x": 1}], is_estimate=False) == []
    assert warnings_for("crowd", [], is_estimate=True) == []
    # a model trained on simulated data (-sim) is never presented as accurate (CLAUDE.md rule 11)
    assert is_simulated_version("crowd-v0.2.0-sim") and not is_simulated_version("crowd-v0.2.0")
    assert not is_simulated_version(None)


async def test_fare_stub_warning_only_for_estimates() -> None:
    mc = client()
    bus = {"city": "pune", "mode": "bus", "distance_km": 18.6, "time": "2026-11-12T07:50:00+05:30",
           "from_stop_id": "PUN:S_2231", "to_stop_id": "PUN:S_3302", "wait_min": None}  # fmt: skip
    auto = {**bus, "mode": "auto", "from_stop_id": None, "to_stop_id": None, "wait_min": 3}
    assert (await mc.predict("fare", [bus])).warnings == []
    assert (await mc.predict("fare", [bus, auto])).warnings == ["fare_is_estimate"]
    lm = await mc.predict("lastmile", random_items("lastmile", 2))
    assert lm.warnings == [] and lm.is_rules  # the Last-mile agent sets last_mile.is_estimate
    await mc.aclose()


# ---------------------------------------------------------------- concurrency, logging, edge cases
async def test_predict_many_runs_concurrently() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(0.15)
        model = request.url.path.rsplit("/", 1)[-1]
        import json as _json

        items = _json.loads(request.content)["items"]
        return httpx.Response(200, json={"items": STUBS[model](items)})

    http = httpx.AsyncClient(base_url=BASE, transport=httpx.MockTransport(handler))
    flags = {f"use_stub_{m}": False for m in ("crowd", "delay", "safety", "fare")}
    mc = ModelClient(settings=settings(**flags), http=http, call_logger=None)
    calls = {m: random_items(m, 5) for m in ("crowd", "delay", "safety", "fare")}
    start = time.perf_counter()
    results = await mc.predict_many(calls, request_id="r_many")  # type: ignore[arg-type]
    elapsed = time.perf_counter() - start
    await http.aclose()
    assert set(results) == set(calls)
    assert all(not r.used_stub for r in results.values())
    # 4 calls x 0.15 s: concurrent ~0.15 s, sequential >= 0.6 s. 0.45 s leaves room for first-call overhead
    # (schema loading) on a loaded CI/Docker host while still proving the calls overlap.
    assert elapsed < 0.45, f"{elapsed:.2f}s: calls were not concurrent"


async def test_logger_failure_never_breaks_a_call() -> None:
    async def broken(record: CallRecord) -> None:
        raise RuntimeError("db down")

    mc = ModelClient(settings=settings(), call_logger=broken)
    res = await mc.predict("crowd", random_items("crowd", 2))
    await mc.aclose()
    assert len(res.items) == 2


async def test_empty_batch_and_unknown_model() -> None:
    rec = Recorder()
    mc = client(rec, use_stub_crowd=False)
    res = await mc.predict("crowd", [])
    assert res.items == [] and res.warnings == [] and res.model_version is None
    with pytest.raises(ValueError):
        await mc.predict("weather", [{}])  # type: ignore[arg-type]
    await mc.aclose()
    assert len(rec.records) == 1
