"""Provider-agnostic LLM client: never raises, no retries, None on every failure; Anthropic (SDK) and
OpenAI-compatible (HTTP) request shapes."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from typing import Any

import httpx
import pytest

from app.clients.llm_client import DEFAULT_ANTHROPIC_MODEL, LLMClient
from app.core.config import get_settings

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["city"],
    "properties": {"city": {"type": "string"}},
}


@dataclass
class Block:
    type: str
    text: str


@dataclass
class Response:
    content: list[Block]
    stop_reason: str = "end_turn"


@dataclass
class FakeAnthropic:
    """Stands in for anthropic.AsyncAnthropic: records the call, returns a canned response."""

    response: Any = None
    delay_s: float = 0.0
    error: Exception | None = None
    calls: list[dict[str, Any]] = field(default_factory=list)
    options: list[dict[str, Any]] = field(default_factory=list)

    def with_options(self, **kw: Any) -> FakeAnthropic:
        self.options.append(kw)
        return self

    @property
    def messages(self) -> FakeAnthropic:
        return self

    async def create(self, **kw: Any) -> Any:
        self.calls.append(kw)
        if self.delay_s:
            await asyncio.sleep(self.delay_s)
        if self.error:
            raise self.error
        return self.response


def settings(**kw: Any) -> Any:
    return get_settings().model_copy(update={"LLM_API_KEY": "test-key", "LLM_MODEL": "", **kw})


def anthropic_client(fake: FakeAnthropic, **kw: Any) -> LLMClient:
    return LLMClient(settings=settings(LLM_PROVIDER="anthropic", **kw), anthropic_client=fake)


async def test_disabled_provider_returns_none() -> None:
    c = LLMClient(settings=settings(LLM_PROVIDER="none"))
    assert not c.enabled
    assert await c.json_call("s", "u", SCHEMA, timeout_ms=600) is None
    assert c.last.error == "disabled"


async def test_anthropic_structured_output_request() -> None:
    fake = FakeAnthropic(Response([Block("text", '{"city": "pune"}')]))
    c = anthropic_client(fake)
    assert await c.json_call("system prompt", "user text", SCHEMA, timeout_ms=600) == {"city": "pune"}
    call = fake.calls[0]
    assert call["model"] == DEFAULT_ANTHROPIC_MODEL
    assert call["system"] == "system prompt" and call["messages"] == [
        {"role": "user", "content": "user text"}
    ]
    assert call["output_config"] == {"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}}
    assert fake.options == [{"timeout": 0.6, "max_retries": 0}]  # no retries inside the budget


async def test_anthropic_text_call_and_model_override() -> None:
    fake = FakeAnthropic(Response([Block("text", "  Best: Bus 125.  ")]))
    c = anthropic_client(fake, LLM_MODEL="claude-haiku-5-5", LLM_EFFORT="medium")
    assert await c.text_call("s", "u", timeout_ms=900) == "Best: Bus 125."
    assert fake.calls[0]["model"] == "claude-haiku-5-5"
    assert fake.calls[0]["output_config"] == {"effort": "medium"}


@pytest.mark.parametrize(
    ("fake", "error"),
    [
        (FakeAnthropic(Response([Block("text", "{}")], stop_reason="refusal")), "refusal"),
        (FakeAnthropic(Response([Block("text", '{"city"')], stop_reason="max_tokens")), "max_tokens"),
        (FakeAnthropic(Response([Block("text", "not json")])), "invalid_json"),
        (FakeAnthropic(Response([Block("text", '{"town": "pune"}')])), "schema_mismatch"),
        (FakeAnthropic(error=RuntimeError("APIConnectionError")), "RuntimeError"),
        (FakeAnthropic(Response([Block("text", '{"city": "x"}')]), delay_s=1.0), "TimeoutError"),
    ],
)
async def test_anthropic_failures_give_none(fake: FakeAnthropic, error: str) -> None:
    c = anthropic_client(fake)
    assert await c.json_call("s", "u", SCHEMA, timeout_ms=100) is None
    assert c.last.error == error and len(fake.calls) == 1  # never retried


def openai_client(handler: Any, **kw: Any) -> LLMClient:
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return LLMClient(
        settings=settings(
            LLM_PROVIDER="openai", LLM_MODEL="local-model", LLM_BASE_URL="http://llm.test/v1", **kw
        ),
        http=http,
    )


async def test_openai_compatible_request() -> None:
    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(
            {
                "url": str(request.url),
                "auth": request.headers.get("authorization"),
                **json.loads(request.content),
            }
        )
        return httpx.Response(
            200, json={"choices": [{"finish_reason": "stop", "message": {"content": '{"city": "pune"}'}}]}
        )

    c = openai_client(handler)
    assert await c.json_call("sys", "usr", SCHEMA, timeout_ms=600, name="travel_request") == {"city": "pune"}
    body = seen[0]
    assert body["url"] == "http://llm.test/v1/chat/completions" and body["auth"] == "Bearer test-key"
    assert body["model"] == "local-model"
    assert body["response_format"]["json_schema"] == {
        "name": "travel_request",
        "strict": True,
        "schema": SCHEMA,
    }
    assert [m["role"] for m in body["messages"]] == ["system", "user"]


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500, json={}),
        httpx.Response(200, json={"choices": [{"finish_reason": "length", "message": {"content": "{"}}]}),
        httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"refusal": "no"}}]}),
        httpx.Response(200, text="<html>"),
    ],
)
async def test_openai_failures_give_none(response: httpx.Response) -> None:
    c = openai_client(lambda _: response)
    assert await c.json_call("s", "u", SCHEMA, timeout_ms=600) is None


def test_openai_needs_a_model() -> None:
    c = LLMClient(settings=settings(LLM_PROVIDER="openai", LLM_MODEL=""))
    assert not c.enabled
