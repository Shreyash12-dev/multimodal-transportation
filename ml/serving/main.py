"""ML serving app on :9000 (Doc 1 §3-4).

POST /predict/{crowd,delay,eta,safety,lastmile,fare,rank}: {"items": [...]} -> {"items": [...]} in the
same order (M1). The request is validated against contracts/models/<model>.input.json. The registry's current
version answers; on an exception, a timeout, a wrong item count or an output that breaks the contract, the
rules version answers instead and every item carries the rules model_version (Doc 1 §4 rule 4).
GET /health, GET /registry.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from jsonschema import Draft202012Validator, FormatChecker

from ml.serving.models import MODEL_NAMES
from ml.serving.registry import ModelSlot, Registry, load_registry
from ml.serving.settings import ServingSettings

log = logging.getLogger("ml.serving")


class Service:
    def __init__(self, settings: ServingSettings) -> None:
        self.settings = settings
        self.registry: Registry = load_registry(settings)
        self.input_validators = {m: self._validator(m, "input") for m in MODEL_NAMES}
        self.output_validators = {m: self._validator(m, "output") for m in MODEL_NAMES}

    def _validator(self, model: str, direction: str) -> Draft202012Validator:
        path: Path = self.settings.contracts_dir / f"{model}.{direction}.json"
        schema = json.loads(path.read_text(encoding="utf-8"))
        return Draft202012Validator(schema, format_checker=FormatChecker())

    def reload(self) -> None:
        self.registry = load_registry(self.settings)

    async def predict(self, model: str, items: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], bool]:
        """Returns (outputs, used_fallback)."""
        slot: ModelSlot = self.registry.slots[model]
        if slot.primary is slot.rules:
            return slot.rules.predict(items), False
        try:
            out = await asyncio.wait_for(
                asyncio.to_thread(slot.primary.predict, items),
                timeout=self.settings.predict_timeout_ms / 1000,
            )
            if len(out) != len(items):
                raise ValueError(f"{len(out)} outputs for {len(items)} items")
            error = next(self.output_validators[model].iter_errors({"items": out}), None)
            if error is not None:
                raise ValueError(f"output breaks contract: {error.message}")
            return out, False
        except Exception as exc:  # any failure -> rules version, never an error to the caller
            slot.fallbacks += 1
            log.warning("model_fallback model=%s version=%s error=%r", model, slot.primary.model_version, exc)
            return slot.rules.predict(items), True


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


def create_app(settings: ServingSettings | None = None) -> FastAPI:
    service = Service(settings or ServingSettings())

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        for model, slot in service.registry.slots.items():
            log.info("serving model=%s version=%s", model, slot.primary.model_version)
        yield

    app = FastAPI(title="TravelAI ML serving", version="0.2.0", lifespan=lifespan)
    app.state.service = service

    @app.get("/health")
    async def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "models": {m: s.primary.model_version for m, s in service.registry.slots.items()},
        }

    @app.get("/registry")
    async def registry() -> dict[str, Any]:
        return {
            "registry_path": str(service.settings.registry_path),
            "models": {m: s.status() for m, s in service.registry.slots.items()},
        }

    @app.post("/predict/{model}", response_model=None)
    async def predict(model: str, request: Request) -> JSONResponse | dict[str, Any]:
        if model not in service.registry.slots:
            return _error(404, "unknown_model", f"unknown model {model!r}; one of {', '.join(MODEL_NAMES)}")
        try:
            body = await request.json()
        except ValueError:
            return _error(400, "bad_json", "request body is not valid JSON")
        error = next(service.input_validators[model].iter_errors(body), None)
        if error is not None:
            where = "/".join(str(p) for p in error.absolute_path) or "body"
            return _error(422, "validation_error", f"{where}: {error.message}")
        start = time.perf_counter()
        out, used_fallback = await service.predict(model, body["items"])
        elapsed_ms = (time.perf_counter() - start) * 1000
        log.info("predict model=%s items=%d fallback=%s ms=%.1f", model, len(out), used_fallback, elapsed_ms)
        return JSONResponse(
            {"items": out},
            headers={
                "X-Model-Fallback": str(used_fallback).lower(),
                "X-Model-Version": out[0]["model_version"],
            }
            if out
            else {"X-Model-Fallback": str(used_fallback).lower()},
        )

    return app


app = create_app()
