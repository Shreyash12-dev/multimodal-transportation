"""ModelClient (Backend Guide §10.1, Doc 2 §6): one class for every model, so agents never know whether a stub
or a real model answered.

    if USE_STUB_<MODEL>: out = stub(items)
    else: POST {MODEL_BASE_URL}/predict/<model> {"items": items} within MODEL_TIMEOUT_MS,
          validate against contracts/models/<model>.output.json (and one output per item);
          on ANY error -> out = stub(items)  (fallback, never fail)
    log the call to model_call_log (asynchronously; keeps model_version)

Warnings (CLAUDE.md rule 7/8):
- crowd, delay, safety: crowd_is_estimate / delay_is_estimate / safety_is_estimate when a rules version
  answered (local stub, fallback, or the serving app's own rules version) or a model trained on simulated
  data (model_version ending in -sim, staging only).
- fare: fare_is_estimate only when an item says is_estimate (auto/cab), never just because it was a stub.
- eta: traffic_unavailable when the rules passthrough (or a -sim model) answered.
- lastmile: no warning code; the Last-mile agent sets last_mile.is_estimate from ModelResult.is_estimate.
- rank: none (the passthrough keeps the weighted-formula order).
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

import httpx
from jsonschema import Draft202012Validator

from app.core import metrics
from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.schemas.common import ModelName
from app.stubs import RULES_VERSIONS, STUBS, StubFn

log = get_logger(__name__)

CONTRACTS_DIR: Final = Path(__file__).resolve().parents[2] / "contracts" / "models"
MODEL_NAMES: Final[tuple[ModelName, ...]] = ("crowd", "delay", "eta", "safety", "lastmile", "fare", "rank")
RULES_WARNING: Final[dict[str, str]] = {
    "crowd": "crowd_is_estimate",
    "delay": "delay_is_estimate",
    "safety": "safety_is_estimate",
    "eta": "traffic_unavailable",
}


@dataclass(frozen=True)
class ModelResult:
    model: str
    items: list[dict[str, Any]]
    warnings: list[str]
    used_stub: bool  # answered by the local stub (flag on, or fallback after an error)
    model_version: str | None
    latency_ms: int
    error: str | None = None

    @property
    def is_rules(self) -> bool:
        """True when a rules version produced the items (local stub or the serving app's rules version)."""
        return self.used_stub or self.model_version == RULES_VERSIONS.get(self.model)

    @property
    def is_estimate(self) -> bool:
        """Rules version, or a model trained on simulated data (version ending in -sim, staging only).
        Neither is presented as accurate (CLAUDE.md rule 11): both keep the *_is_estimate warnings."""
        return self.is_rules or is_simulated_version(self.model_version)


@dataclass(frozen=True)
class CallRecord:
    request_id: str | None
    model: str
    model_version: str | None
    used_stub: bool
    latency_ms: int
    error: str | None


CallLogger = Callable[[CallRecord], Awaitable[None]]


async def db_call_logger(record: CallRecord) -> None:
    """Insert one model_call_log row (default logger)."""
    from app.data.db import ModelCallLog, session_scope  # lazy: the DB driver is only needed here

    async with session_scope() as session:
        session.add(
            ModelCallLog(
                request_id=record.request_id,
                model=record.model,
                model_version=record.model_version,
                used_stub=record.used_stub,
                latency_ms=record.latency_ms,
                error=record.error,
            )
        )


def is_simulated_version(model_version: str | None) -> bool:
    """Versions trained on simulated data end in -sim (ml/training, approve_model.py --stage staging)."""
    return bool(model_version) and str(model_version).endswith("-sim")


def warnings_for(model: str, items: Sequence[Mapping[str, Any]], is_estimate: bool) -> list[str]:
    if model == "fare":
        return ["fare_is_estimate"] if any(i.get("is_estimate") for i in items) else []
    code = RULES_WARNING.get(model)
    return [code] if code and is_estimate and items else []


@dataclass
class ModelClient:
    settings: Settings = field(default_factory=get_settings)
    http: httpx.AsyncClient | None = None
    stubs: Mapping[str, StubFn] = field(default_factory=lambda: dict(STUBS))
    call_logger: CallLogger | None = db_call_logger
    contracts_dir: Path = CONTRACTS_DIR

    def __post_init__(self) -> None:
        self._owns_http = self.http is None
        if self.http is None:
            self.http = httpx.AsyncClient(base_url=self.settings.MODEL_BASE_URL)
        self._validators = {m: self._load_validator(m) for m in MODEL_NAMES}
        self._log_tasks: set[asyncio.Task[None]] = set()

    def _load_validator(self, model: str) -> Draft202012Validator:
        path = self.contracts_dir / f"{model}.output.json"
        return Draft202012Validator(json.loads(path.read_text(encoding="utf-8")))

    @property
    def timeout_s(self) -> float:
        return self.settings.MODEL_TIMEOUT_MS / 1000

    # ------------------------------------------------------------ calls
    async def predict(
        self, model: ModelName, items: Sequence[Mapping[str, Any]], request_id: str | None = None
    ) -> ModelResult:
        """One batch call for a model. Never raises for model/network problems."""
        if model not in self.stubs:
            raise ValueError(f"unknown model {model!r}")
        payload = [dict(i) for i in items]
        start = time.perf_counter()
        error: str | None = None
        if not payload:
            out: list[dict[str, Any]] = []
            used_stub = self.settings.use_stub(model)
        elif self.settings.use_stub(model):
            out, used_stub = self.stubs[model](payload), True
        else:
            try:
                out = await asyncio.wait_for(self._remote(model, payload), timeout=self.timeout_s)
                used_stub = False
            except Exception as exc:  # timeout, HTTP, JSON, schema: fall back, never fail
                error = f"{type(exc).__name__}: {exc}"[:500]
                log.warning(
                    "model_fallback", extra={"model": model, "error": error, "request_id": request_id}
                )
                out, used_stub = self.stubs[model](payload), True
        latency_ms = int((time.perf_counter() - start) * 1000)
        version = out[0].get("model_version") if out else None
        result = ModelResult(
            model=model,
            items=out,
            warnings=[],
            used_stub=used_stub,
            model_version=version,
            latency_ms=latency_ms,
            error=error,
        )
        result = ModelResult(**{**result.__dict__, "warnings": warnings_for(model, out, result.is_estimate)})
        metrics.observe_model(model, used_stub, error is not None, latency_ms / 1000)
        self._log(CallRecord(request_id, model, version, used_stub, latency_ms, error))
        return result

    async def predict_many(
        self, calls: Mapping[ModelName, Sequence[Mapping[str, Any]]], request_id: str | None = None
    ) -> dict[str, ModelResult]:
        """Several models concurrently (asyncio.gather): one batch per model."""
        names = list(calls)
        results = await asyncio.gather(*(self.predict(m, calls[m], request_id) for m in names))
        return dict(zip(names, results, strict=True))

    async def _remote(self, model: ModelName, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        assert self.http is not None
        resp = await self.http.post(f"/predict/{model}", json={"items": items}, timeout=self.timeout_s)
        resp.raise_for_status()
        body = resp.json()
        error = next(self._validators[model].iter_errors(body), None)
        if error is not None:
            where = "/".join(str(p) for p in error.absolute_path) or "body"
            raise ValueError(f"response breaks contract at {where}: {error.message}")
        out: list[dict[str, Any]] = body["items"]
        if len(out) != len(items):
            raise ValueError(f"{len(out)} outputs for {len(items)} items")
        return out

    # ------------------------------------------------------------ model_call_log
    def _log(self, record: CallRecord) -> None:
        if self.call_logger is None:
            return
        task = asyncio.get_running_loop().create_task(self._safe_log(record))
        self._log_tasks.add(task)
        task.add_done_callback(self._log_tasks.discard)

    async def _safe_log(self, record: CallRecord) -> None:
        assert self.call_logger is not None
        try:
            await self.call_logger(record)
        except Exception as exc:  # logging must never break a request
            log.warning("model_call_log_failed", extra={"model": record.model, "error": repr(exc)})

    async def drain(self) -> None:
        """Wait for pending model_call_log writes (shutdown, tests)."""
        if self._log_tasks:
            await asyncio.gather(*list(self._log_tasks), return_exceptions=True)

    async def aclose(self) -> None:
        await self.drain()
        if self._owns_http and self.http is not None:
            await self.http.aclose()


_client: ModelClient | None = None


def get_model_client() -> ModelClient:
    """Process-wide ModelClient (one keep-alive HTTP client for ml-serving)."""
    global _client
    if _client is None:
        _client = ModelClient()
    return _client


async def close_model_client() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None
