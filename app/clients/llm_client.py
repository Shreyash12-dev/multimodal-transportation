"""Provider-agnostic LLM client (Backend Guide §9 Agents 2 and 7, CLAUDE.md rule 2).

The LLM only (1) parses a request into the extraction JSON and (2) words an explanation from a facts list.
Everything that decides is deterministic code; this client never raises and never retries:

    json_call(system, user, schema)  -> dict | None   structured output validated against `schema`
    text_call(system, user)          -> str | None

None means "no usable answer" (provider off, timeout, HTTP / network error, refusal, invalid JSON, schema
mismatch); the callers fall back (clarifying question / template text) and add a warning.

Providers (LLM_PROVIDER):
  none       always None
  anthropic  the official `anthropic` SDK (AsyncAnthropic, max_retries=0). Structured output through
             output_config.format json_schema; output_config.effort = LLM_EFFORT. Model LLM_MODEL, default
             claude-opus-5-5. A refusal stop_reason gives None.
  openai     any OpenAI-compatible /chat/completions endpoint (LLM_BASE_URL, default api.openai.com/v1) over
             httpx: response_format json_schema (strict). LLM_MODEL is required.
Budgets: LLM_PARSE_TIMEOUT_MS (600) for the parse, LLM_EXPLAIN_TIMEOUT_MS for wording, both capped by the
caller's remaining time. The system prompt is static per task (prompt-cache friendly); the per-request text
goes in the user message.
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Final, Protocol

import httpx
from jsonschema import Draft202012Validator

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

log = get_logger(__name__)

DEFAULT_ANTHROPIC_MODEL: Final = "claude-opus-5-5"
DEFAULT_OPENAI_URL: Final = "https://api.openai.com/v1"
PARSE_MAX_TOKENS: Final = 1024
TEXT_MAX_TOKENS: Final = 400


class LLM(Protocol):
    @property
    def enabled(self) -> bool: ...

    async def json_call(
        self, system: str, user: str, schema: Mapping[str, Any], *, timeout_ms: int, name: str = "result"
    ) -> dict[str, Any] | None: ...

    async def text_call(self, system: str, user: str, *, timeout_ms: int) -> str | None: ...


@dataclass
class CallStats:
    """Last call outcome, for logs and tests."""

    provider: str = "none"
    model: str = ""
    latency_ms: int = 0
    error: str | None = None


def _valid(data: Any, schema: Mapping[str, Any]) -> bool:
    return isinstance(data, dict) and next(Draft202012Validator(schema).iter_errors(data), None) is None


@dataclass
class LLMClient:
    settings: Settings = field(default_factory=get_settings)
    http: httpx.AsyncClient | None = None  # openai provider (tests inject a MockTransport client)
    anthropic_client: Any = None  # anthropic.AsyncAnthropic (tests inject a fake)
    last: CallStats = field(default_factory=CallStats)

    @property
    def provider(self) -> str:
        return self.settings.LLM_PROVIDER

    @property
    def model(self) -> str:
        if self.settings.LLM_MODEL:
            return self.settings.LLM_MODEL
        return DEFAULT_ANTHROPIC_MODEL if self.provider == "anthropic" else ""

    @property
    def enabled(self) -> bool:
        if self.provider == "none" or not self.model:
            return False
        return bool(self.settings.LLM_API_KEY) or self.anthropic_client is not None or self.http is not None

    # ------------------------------------------------------------ public calls
    async def json_call(
        self, system: str, user: str, schema: Mapping[str, Any], *, timeout_ms: int, name: str = "result"
    ) -> dict[str, Any] | None:
        raw = await self._call(system, user, schema, name, timeout_ms, PARSE_MAX_TOKENS)
        if raw is None:
            return None
        try:
            data = json.loads(raw)
        except ValueError:
            self.last.error = "invalid_json"
            log.warning("llm_invalid_json", extra={"provider": self.provider})
            return None
        if not _valid(data, schema):
            self.last.error = "schema_mismatch"
            log.warning("llm_schema_mismatch", extra={"provider": self.provider})
            return None
        result: dict[str, Any] = data
        return result

    async def text_call(self, system: str, user: str, *, timeout_ms: int) -> str | None:
        raw = await self._call(system, user, None, "text", timeout_ms, TEXT_MAX_TOKENS)
        return raw.strip() if raw and raw.strip() else None

    # ------------------------------------------------------------ providers
    async def _call(
        self,
        system: str,
        user: str,
        schema: Mapping[str, Any] | None,
        name: str,
        timeout_ms: int,
        max_tokens: int,
    ) -> str | None:
        self.last = CallStats(self.provider, self.model)
        if not self.enabled or timeout_ms <= 0:
            self.last.error = "disabled" if not self.enabled else "no_time"
            return None
        t0 = time.perf_counter()
        try:
            if self.provider == "anthropic":
                call = self._anthropic(system, user, schema, timeout_ms, max_tokens)
            else:
                call = self._openai(system, user, schema, name, timeout_ms, max_tokens)
            return await asyncio.wait_for(call, timeout=timeout_ms / 1000)  # hard cap over the whole call
        except Exception as exc:  # any provider / network / timeout error: no answer, never raise
            self.last.error = type(exc).__name__
            log.warning(
                "llm_call_failed",
                extra={"provider": self.provider, "error": type(exc).__name__, "detail": str(exc)[:200]},
            )
            return None
        finally:
            self.last.latency_ms = int((time.perf_counter() - t0) * 1000)

    def _anthropic_client(self) -> Any:
        if self.anthropic_client is None:
            import anthropic  # lazy: only needed when the provider is on

            kwargs: dict[str, Any] = {"api_key": self.settings.LLM_API_KEY, "max_retries": 0}
            if self.settings.LLM_BASE_URL:
                kwargs["base_url"] = self.settings.LLM_BASE_URL
            self.anthropic_client = anthropic.AsyncAnthropic(**kwargs)
        return self.anthropic_client

    async def _anthropic(
        self, system: str, user: str, schema: Mapping[str, Any] | None, timeout_ms: int, max_tokens: int
    ) -> str | None:
        output_config: dict[str, Any] = {"effort": self.settings.LLM_EFFORT}
        if schema is not None:
            output_config["format"] = {"type": "json_schema", "schema": dict(schema)}
        client = self._anthropic_client()
        response = await client.with_options(timeout=timeout_ms / 1000, max_retries=0).messages.create(
            model=self.model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
            output_config=output_config,
        )
        if response.stop_reason == "refusal":
            self.last.error = "refusal"
            return None
        if response.stop_reason == "max_tokens":
            self.last.error = "max_tokens"
            return None
        text = next((b.text for b in response.content if b.type == "text"), None)
        return str(text) if text is not None else None

    async def _openai(
        self,
        system: str,
        user: str,
        schema: Mapping[str, Any] | None,
        name: str,
        timeout_ms: int,
        max_tokens: int,
    ) -> str | None:
        body: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        if schema is not None:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": name, "strict": True, "schema": dict(schema)},
            }
        url = (self.settings.LLM_BASE_URL or DEFAULT_OPENAI_URL).rstrip("/") + "/chat/completions"
        headers = (
            {"Authorization": f"Bearer {self.settings.LLM_API_KEY}"} if self.settings.LLM_API_KEY else {}
        )
        timeout = timeout_ms / 1000
        if self.http is None:
            self.http = httpx.AsyncClient()
        r = await self.http.post(url, json=body, headers=headers, timeout=timeout)
        r.raise_for_status()
        choice = (r.json().get("choices") or [{}])[0]
        if choice.get("finish_reason") not in (None, "stop"):
            self.last.error = str(choice.get("finish_reason"))
            return None
        message = choice.get("message") or {}
        if message.get("refusal"):
            self.last.error = "refusal"
            return None
        content = message.get("content")
        return str(content) if content else None

    async def aclose(self) -> None:
        if self.http is not None:
            await self.http.aclose()
        if self.anthropic_client is not None and hasattr(self.anthropic_client, "close"):
            await self.anthropic_client.close()


_client: LLMClient | None = None


def get_llm_client() -> LLMClient:
    global _client
    if _client is None:
        _client = LLMClient()
    return _client


async def close_llm_client() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None
