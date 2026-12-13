"""Universal model gateway contracts: routing, streaming, resilience, validation."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest

from jarvis.config.settings import get_settings
from jarvis.events.bus import EventTypes, get_event_bus
from jarvis.providers.base import (
    AIProvider,
    ChatResponse,
    Message,
    ProviderCapabilities,
    ProviderHealth,
    ProviderStreamError,
    RequestCancelledError,
    StreamChunk,
)
from jarvis.providers.openai_compat import OpenAICompatibleProvider
from jarvis.providers.sse import stream_ollama_ndjson, stream_openai_sse
from jarvis.providers.structured import (
    UnsupportedSchemaError,
    json_schema_response_format,
    validate_structured,
)
from jarvis.router.ai_router import (
    AIRouter,
    _parse_prices,
    _parse_rpm_overrides,
    capability_for_task,
)

USAGE = {"prompt_tokens": 1000, "completion_tokens": 500, "total_tokens": 1500}


class FakeProvider(AIProvider):
    """Deterministic provider that records calls and can fail on demand."""

    def __init__(
        self,
        name: str,
        *,
        reply: str = "ok",
        model: str = "fake-model-1",
        usage: dict[str, int] | None = None,
        fail: Exception | None = None,
        stream_texts: tuple[str, ...] = (),
        fail_after_first: Exception | None = None,
        on_first_chunk: Any = None,
        capabilities: ProviderCapabilities | None = None,
    ) -> None:
        super().__init__()
        self.name = name
        self.capabilities = capabilities or ProviderCapabilities()
        self.reply = reply
        self.model = model
        self.usage = usage or {}
        self.fail = fail
        self.stream_texts = stream_texts
        self.fail_after_first = fail_after_first
        self.on_first_chunk = on_first_chunk
        self.chat_calls = 0
        self.stream_calls = 0
        self.last_kwargs: dict[str, Any] = {}
        self.closed = False

    async def chat(self, messages: list[Message], **kwargs: Any) -> ChatResponse:
        self.chat_calls += 1
        self.last_kwargs = kwargs
        if self.fail:
            raise self.fail
        return ChatResponse(
            content=self.reply,
            model=self.model,
            provider=self.name,
            usage=self.usage,
            latency_ms=1.0,
        )

    async def chat_stream(
        self,
        messages: list[Message],
        *,
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        tools: list[dict[str, Any]] | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> AsyncIterator[StreamChunk]:
        self.stream_calls += 1
        self.last_kwargs = {
            "model": model,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "tools": tools,
            "response_format": response_format,
        }
        if self.fail:
            raise self.fail
        try:
            for index, text in enumerate(self.stream_texts):
                if index == 0 and self.on_first_chunk is not None:
                    self.on_first_chunk()
                yield StreamChunk(content=text, model=self.model, provider=self.name)
                if index == 0 and self.fail_after_first is not None:
                    raise self.fail_after_first
            yield StreamChunk(
                type="done",
                done=True,
                model=self.model,
                provider=self.name,
                usage=self.usage,
                finish_reason="stop",
            )
        finally:
            self.closed = True

    async def health_check(self) -> ProviderHealth:
        return ProviderHealth(name=self.name, available=self.fail is None, model=self.model)


def build_router(
    primary: AIProvider, fallback: AIProvider | None = None
) -> AIRouter:
    router = AIRouter()
    router._primary_name = primary.name
    router._fallback_names = [fallback.name] if fallback else []
    router.register_provider(primary.name, primary, primary.capabilities)
    if fallback is not None:
        router.register_provider(fallback.name, fallback, fallback.capabilities)
    return router


async def collect(chunks: AsyncIterator[StreamChunk]) -> list[StreamChunk]:
    return [chunk async for chunk in chunks]


@pytest.fixture(autouse=True)
def _clear_settings_cache():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


# ---------------------------------------------------------------------------
# Routing and fallback
# ---------------------------------------------------------------------------


async def test_fallback_reports_served_provider_and_usage() -> None:
    primary = FakeProvider("gw_primary", fail=ConnectionError("401 invalid credentials"))
    fallback = FakeProvider("gw_fallback", reply="served", model="fallback-model", usage=USAGE)
    router = build_router(primary, fallback)

    response = await router.chat([Message(role="user", content="hi")])

    assert response.provider == "gw_fallback"
    assert response.model == "fallback-model"
    assert response.content == "served"
    assert primary.chat_calls == 1
    assert fallback.chat_calls == 1
    assert router.get_metrics()["gw_fallback"]["tokens"] == 1500
    assert router.get_budget_status()["daily_tokens"] == 1500


async def test_circuit_breaker_stops_calling_dead_provider() -> None:
    primary = FakeProvider("gw_dead", fail=ConnectionError("down"))
    fallback = FakeProvider("gw_healthy", reply="alive")
    router = build_router(primary, fallback)

    for _ in range(4):
        response = await router.chat([Message(role="user", content="hi")])
        assert response.provider == "gw_healthy"

    assert primary.chat_calls == 3
    assert router.get_metrics()["gw_dead"]["circuit_breaker"]["state"] == "open"


async def test_configurable_rpm_cap_schedules_requests() -> None:
    primary = FakeProvider("gw_limited")
    fallback = FakeProvider("gw_overflow", reply="overflow")
    router = build_router(primary, fallback)
    router._rate_limiters["gw_limited"] = type(
        router._rate_limiters["gw_limited"]
    )(max_rpm=1)

    first = await router.chat([Message(role="user", content="one")])
    second = await router.chat([Message(role="user", content="two")])

    assert first.provider == "gw_limited"
    assert second.provider == "gw_overflow"
    assert primary.chat_calls == 1
    assert router.get_budget_status()["provider_rpm_limits"]["gw_limited"] == 1


def test_rpm_and_price_configuration_parsing() -> None:
    assert _parse_rpm_overrides("groq=30, openrouter=40,broken,zero=0") == {
        "groq": 30,
        "openrouter": 40,
    }
    assert _parse_prices(
        '{"groq": {"prompt": 0.0001, "completion": 0.0002}, "bad": {"prompt": -1}}'
    ) == {"groq": {"prompt": 0.0001, "completion": 0.0002}}
    assert _parse_prices("not json") == {}


async def test_cost_is_reported_only_from_configured_prices() -> None:
    provider = FakeProvider("gw_priced", usage=USAGE)
    router = build_router(provider)

    await router.chat([Message(role="user", content="hi")])
    assert router.get_budget_status()["daily_cost_usd"] == 0.0
    assert router.get_budget_status()["cost_basis"] == "not_configured"

    provider2 = FakeProvider("gw_priced2", usage=USAGE)
    router2 = build_router(provider2)
    router2._prices = {"gw_priced2": {"prompt": 0.5, "completion": 1.0}}

    await router2.chat([Message(role="user", content="hi")])

    status = router2.get_budget_status()
    assert status["daily_cost_usd"] == pytest.approx(1.0)
    assert status["cost_basis"] == "operator_configured_per_1k_tokens"


async def test_task_based_routing_selects_vision_capable_provider() -> None:
    text_only = FakeProvider(
        "gw_text",
        capabilities=ProviderCapabilities(vision=False, coding=True),
    )
    vision = FakeProvider(
        "gw_vision",
        reply="described",
        capabilities=ProviderCapabilities(vision=True, coding=False),
    )
    router = build_router(text_only, vision)

    response = await router.chat([Message(role="user", content="describe")], task="vision")

    assert response.provider == "gw_vision"
    assert text_only.chat_calls == 0
    assert capability_for_task("coding") == "coding"
    assert capability_for_task("unknown-task") == "chat"


async def test_structured_chat_validates_and_reports_identity() -> None:
    schema = {
        "type": "object",
        "properties": {"answer": {"type": "string"}},
        "required": ["answer"],
        "additionalProperties": False,
    }
    provider = FakeProvider("gw_json", reply='{"answer": "42"}')
    router = build_router(provider)

    value, response = await router.chat_structured(
        [Message(role="user", content="answer")], schema
    )

    assert value == {"answer": "42"}
    assert response.provider == "gw_json"
    assert provider.last_kwargs["response_format"]["type"] == "json_schema"


# ---------------------------------------------------------------------------
# Streaming contract
# ---------------------------------------------------------------------------


async def test_streaming_text_tool_calls_usage_and_identity() -> None:
    frames = [
        'data: {"model":"m1","choices":[{"delta":{"content":"Hi "}}]}',
        "",
        ": keep-alive",
        "data: not-json",
        'data:{"model":"m1","choices":[{"delta":{"content":"there"}}]}',
        (
            'data: {"model":"m1","choices":[{"delta":{"tool_calls":[{"index":0,'
            '"id":"call_7","function":{"name":"get_time","arguments":"{\\"tz\\":"}}]}}]}'
        ),
        (
            'data: {"model":"m1","choices":[{"delta":{"tool_calls":[{"index":0,'
            '"function":{"arguments":"\\"UTC\\"}"}}]},"finish_reason":"tool_calls"}],'
            '"usage":{"prompt_tokens":10,"completion_tokens":4}}'
        ),
    ]

    async def lines() -> AsyncIterator[str]:
        for frame in frames:
            yield frame

    chunks = await collect(stream_openai_sse(lines(), provider="p", model="fallback-model"))

    assert "".join(c.content for c in chunks if c.type == "text") == "Hi there"
    [tool_call] = [c for c in chunks if c.type == "tool_call"]
    assert tool_call.tool_calls is not None
    assert tool_call.tool_calls[0]["function"]["name"] == "get_time"
    assert json.loads(tool_call.tool_calls[0]["function"]["arguments"]) == {"tz": "UTC"}
    done = chunks[-1]
    assert done.done is True and done.type == "done"
    assert done.finish_reason == "tool_calls"
    assert done.usage == {"prompt_tokens": 10, "completion_tokens": 4}
    assert done.provider == "p"
    assert done.model == "m1"


async def test_streaming_error_payload_and_missing_done_marker() -> None:
    async def error_lines() -> AsyncIterator[str]:
        yield 'data: {"error":{"message":"quota exhausted"}}'

    with pytest.raises(ProviderStreamError, match="quota exhausted"):
        await collect(stream_openai_sse(error_lines(), provider="p", model="m"))

    async def truncated() -> AsyncIterator[str]:
        yield 'data: {"choices":[{"delta":{"content":"partial"}}]}'

    chunks = await collect(stream_openai_sse(truncated(), provider="p", model="m"))
    assert chunks[-1].type == "done"


async def test_ollama_ndjson_stream_tool_calls_and_usage() -> None:
    lines = [
        '{"model":"qwen","message":{"content":"Hello"},"done":false}',
        '{"model":"qwen","message":{"tool_calls":[{"function":{"name":"clock","arguments":{"zone":"UTC"}}}]},"done":false}',
        '{"model":"qwen","message":{"content":""},"done":true,"done_reason":"stop",'
        '"prompt_eval_count":7,"eval_count":3}',
    ]

    async def source() -> AsyncIterator[str]:
        for line in lines:
            yield line

    chunks = await collect(stream_ollama_ndjson(source(), provider="ollama", model="qwen"))
    assert chunks[0].content == "Hello"
    assert chunks[1].type == "tool_call"
    assert json.loads(chunks[1].tool_calls[0]["function"]["arguments"]) == {"zone": "UTC"}
    assert chunks[-1].usage == {
        "prompt_tokens": 7,
        "completion_tokens": 3,
        "total_tokens": 10,
    }


async def test_stream_fallback_before_first_token() -> None:
    primary = FakeProvider("gw_stream_dead", fail=ConnectionError("503"))
    fallback = FakeProvider("gw_stream_live", stream_texts=("Hello ", "world"), usage=USAGE)
    router = build_router(primary, fallback)

    chunks = await collect(router.chat_stream([Message(role="user", content="hi")]))

    assert "".join(c.content for c in chunks) == "Hello world"
    assert chunks[-1].provider == "gw_stream_live"
    assert chunks[-1].model == "fake-model-1"
    assert chunks[-1].usage == USAGE
    assert router.get_metrics()["gw_stream_live"]["tokens"] == 1500


async def test_midstream_failure_never_duplicates_output_or_falls_back() -> None:
    primary = FakeProvider(
        "gw_partial",
        stream_texts=("Hello", " world"),
        fail_after_first=ConnectionError("connection reset"),
    )
    fallback = FakeProvider("gw_duplicate", stream_texts=("SHOULD NOT APPEAR",))
    router = build_router(primary, fallback)

    seen: list[str] = []
    with pytest.raises(ConnectionError, match="connection reset"):
        async for chunk in router.chat_stream([Message(role="user", content="hi")]):
            seen.append(chunk.content)

    assert "".join(seen) == "Hello"
    assert fallback.stream_calls == 0


async def test_cancellation_event_stops_stream_and_closes_provider() -> None:
    cancel = asyncio.Event()
    primary = FakeProvider(
        "gw_cancel",
        stream_texts=("first", "second"),
        on_first_chunk=cancel.set,
    )
    router = build_router(primary)

    chunks = await collect(
        router.chat_stream([Message(role="user", content="long")], cancel=cancel)
    )

    assert [c.content for c in chunks if c.type == "text"] == ["first"]
    assert chunks[-1].type == "cancelled"
    assert chunks[-1].done is True
    assert primary.closed is True


async def test_cancelled_non_streaming_request_does_not_call_provider() -> None:
    cancel = asyncio.Event()
    cancel.set()
    provider = FakeProvider("gw_cancel_chat")
    router = build_router(provider)

    with pytest.raises(RequestCancelledError):
        await router.chat([Message(role="user", content="hi")], cancel=cancel)

    assert provider.chat_calls == 0


# ---------------------------------------------------------------------------
# Provider adapter policy, identity and discovery
# ---------------------------------------------------------------------------


async def test_auth_failure_does_not_rotate_second_key() -> None:
    seen_keys: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_keys.append(request.headers.get("Authorization", ""))
        return httpx.Response(
            401,
            text=f"invalid key for {request.headers.get('Authorization', '')}",
        )

    provider = OpenAICompatibleProvider(
        name="compat_tested",
        base_url="https://example.test/v1",
        api_keys="key-one,key-two",
        model="test-model",
        max_retries=1,
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(ConnectionError) as exc_info:
        await provider.chat([Message(role="user", content="hi")], model="test-model")

    assert len(seen_keys) == 1
    assert seen_keys[0] == "Bearer key-one"
    assert "key-one" not in str(exc_info.value)
    assert "key-two" not in str(exc_info.value)


def test_structured_validation_subset_and_failures() -> None:
    schema = {
        "type": "object",
        "properties": {
            "title": {"type": "string", "minLength": 1},
            "score": {"type": "number", "minimum": 0, "maximum": 1},
            "tags": {"type": "array", "items": {"enum": ["a", "b"]}},
        },
        "required": ["title", "score"],
        "additionalProperties": False,
    }

    assert validate_structured(
        '{"title": "ok", "score": 0.5, "tags": ["a"]}', schema
    ) == {"title": "ok", "score": 0.5, "tags": ["a"]}

    with pytest.raises(Exception, match="missing required property 'title'"):
        validate_structured('{"score": 0.5}', schema)
    with pytest.raises(Exception, match="expected number"):
        validate_structured('{"title": "x", "score": "high"}', schema)
    with pytest.raises(Exception, match="unexpected property"):
        validate_structured('{"title": "x", "score": 0.1, "extra": 1}', schema)
    with pytest.raises(Exception, match="not valid JSON"):
        validate_structured("not json", schema)

    with pytest.raises(UnsupportedSchemaError):
        validate_structured("{}", {"type": "object", "patternProperties": {}})

    formatted = json_schema_response_format(schema, name="answer")
    assert formatted["json_schema"]["name"] == "answer"
    assert formatted["json_schema"]["strict"] is True


def test_capability_matrix_exposes_no_credentials() -> None:
    router = AIRouter()
    matrix = router.get_capability_matrix()

    assert matrix["providers"]
    for entry in matrix["providers"].values():
        assert "api_key" not in entry
        assert "api_keys" not in entry
        assert set(entry["capabilities"]) >= {"reasoning", "coding", "vision", "embeddings"}
    assert matrix["default_rpm"] >= 1


async def test_stream_completion_event_is_published() -> None:
    provider = FakeProvider("gw_event", stream_texts=("x",), usage=USAGE)
    router = build_router(provider)
    bus = get_event_bus()
    before = len(bus.get_history(EventTypes.PROVIDER_STREAM_COMPLETED))

    await collect(router.chat_stream([Message(role="user", content="hi")]))

    history = bus.get_history(EventTypes.PROVIDER_STREAM_COMPLETED)
    assert len(history) == before + 1
    assert history[-1].data["provider"] == "gw_event"
    assert history[-1].data["usage"] == USAGE
