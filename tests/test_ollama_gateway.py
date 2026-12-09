"""Unit tests for the Oracle-hosted OpenAI-compatible Ollama gateway provider."""

from __future__ import annotations

import base64
import json
from typing import Any

import httpx
import pytest

from jarvis.config.settings import get_settings
from jarvis.providers.base import AIProvider, ChatResponse, Message, ProviderHealth, StreamChunk
from jarvis.providers.ollama_gateway import (
    OllamaGatewayProvider,
    normalize_gateway_base_url,
    redact_secrets,
)
from jarvis.router.ai_router import PROVIDER_REGISTRY, AIRouter
from jarvis.vision.analyzer import VisionAnalyzer

GATEWAY_URL = "https://jarvis-ollama-in.duckdns.org/v1"
GATEWAY_MODEL = "qwen3.6:35b"
GATEWAY_SECRET = "super-secret-oracle-gateway-token-987654"
TINY_PNG_B64 = base64.b64encode(
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
    b"\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
).decode("ascii")


class StubProvider(AIProvider):
    """Minimal in-memory provider for testing routing, overrides, and fallback."""

    def __init__(self, name: str, reply: str = "fallback ok", fail: bool = False) -> None:
        super().__init__()
        self.name = name
        self._reply = reply
        self._fail = fail
        self.calls: list[dict[str, Any]] = []

    async def chat(
        self,
        messages: list[Message],
        *,
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        tools: list[dict[str, Any]] | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> ChatResponse:
        self.calls.append({"messages": messages, "model": model, "tools": tools})
        if self._fail:
            raise ConnectionError(f"{self.name} unavailable")
        return ChatResponse(
            content=self._reply,
            model=model or f"{self.name}-model",
            provider=self.name,
            usage={"prompt_tokens": 10, "completion_tokens": 5},
        )

    async def chat_stream(
        self,
        messages: list[Message],
        *,
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ):
        self.calls.append({"messages": messages, "model": model, "stream": True})
        if self._fail:
            raise ConnectionError(f"{self.name} stream unavailable")
        yield StreamChunk(content=self._reply, model=model or self.name, provider=self.name)
        yield StreamChunk(done=True, model=model or self.name, provider=self.name)

    async def health_check(self) -> ProviderHealth:
        return ProviderHealth(name=self.name, available=not self._fail, model=self.name)


@pytest.fixture
def isolated_env(tmp_path, monkeypatch):
    """Isolate settings from local .env files and clear cached settings."""
    monkeypatch.chdir(tmp_path)
    for var in (
        "OLLAMA_BASE_URL",
        "OLLAMA_MODEL",
        "OLLAMA_API_KEY",
        "OLLAMA_MAX_TOKENS",
        "OLLAMA_MAX_CONTEXT_TOKENS",
        "OLLAMA_MAX_RETRIES",
        "AI_PRIMARY_PROVIDER",
        "AI_FALLBACK_PROVIDERS",
        "VISION_PROVIDER",
        "VISION_MODEL",
    ):
        monkeypatch.delenv(var, raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _configure_gateway(monkeypatch, *, base_url: str = GATEWAY_URL) -> None:
    monkeypatch.setenv("OLLAMA_BASE_URL", base_url)
    monkeypatch.setenv("OLLAMA_MODEL", GATEWAY_MODEL)
    monkeypatch.setenv("OLLAMA_API_KEY", GATEWAY_SECRET)
    get_settings.cache_clear()


def test_ollama_gateway_registered_separately_from_ollama_cloud():
    assert "ollama_gateway" in PROVIDER_REGISTRY
    assert "ollama_cloud" in PROVIDER_REGISTRY
    assert PROVIDER_REGISTRY["ollama_gateway"] is not PROVIDER_REGISTRY["ollama_cloud"]


def test_primary_selection_when_all_three_settings_present(isolated_env, monkeypatch):
    _configure_gateway(monkeypatch)
    settings = get_settings()
    assert settings.ollama_gateway.is_configured is True
    assert settings.effective_ai_primary_provider == "ollama_gateway"
    assert settings.effective_ai_fallback_providers[0] == "ollama_cloud"
    assert settings.effective_vision_provider == "ollama_gateway"
    assert settings.effective_vision_model == GATEWAY_MODEL

    router = AIRouter()
    assert router.primary.name == "ollama_gateway"
    assert router.fallbacks[0].name == "ollama_cloud"


@pytest.mark.parametrize("missing_var", ["OLLAMA_BASE_URL", "OLLAMA_MODEL", "OLLAMA_API_KEY"])
def test_missing_config_keeps_existing_default(isolated_env, monkeypatch, missing_var):
    _configure_gateway(monkeypatch)
    monkeypatch.delenv(missing_var)
    get_settings.cache_clear()

    settings = get_settings()
    assert settings.ollama_gateway.is_configured is False
    assert settings.effective_ai_primary_provider == "ollama_cloud"
    assert settings.effective_vision_provider == "ollama_cloud"

    # Even if AI_PRIMARY_PROVIDER=auto / VISION_PROVIDER=auto without gateway config,
    # never resolve to literal "auto"
    monkeypatch.setenv("AI_PRIMARY_PROVIDER", "auto")
    monkeypatch.setenv("VISION_PROVIDER", "auto")
    get_settings.cache_clear()
    settings = get_settings()
    assert settings.effective_ai_primary_provider == "ollama_cloud"
    assert settings.effective_vision_provider == "ollama_cloud"


@pytest.mark.asyncio
async def test_explicit_provider_overrides_preserved(isolated_env, monkeypatch):
    _configure_gateway(monkeypatch)
    monkeypatch.setenv("AI_PRIMARY_PROVIDER", "groq")
    monkeypatch.setenv("VISION_PROVIDER", "ollama_cloud")
    get_settings.cache_clear()

    settings = get_settings()
    assert settings.effective_ai_primary_provider == "groq"
    assert settings.effective_vision_provider == "ollama_cloud"

    # Also test per-request explicit provider override when ollama_gateway is primary
    monkeypatch.delenv("AI_PRIMARY_PROVIDER")
    get_settings.cache_clear()
    router = AIRouter()
    assert router.primary.name == "ollama_gateway"

    stub_groq = StubProvider("groq", reply="from groq")
    router._providers["groq"] = stub_groq
    response = await router.chat([Message(role="user", content="hi")], provider="groq")
    assert response.provider == "groq"
    assert response.content == "from groq"


@pytest.mark.parametrize(
    "raw_url",
    [
        "https://jarvis-ollama-in.duckdns.org/v1",
        "https://jarvis-ollama-in.duckdns.org/v1/",
        "https://jarvis-ollama-in.duckdns.org",
    ],
)
@pytest.mark.asyncio
async def test_url_normalization_and_bearer_header(isolated_env, monkeypatch, raw_url):
    assert normalize_gateway_base_url(raw_url) == "https://jarvis-ollama-in.duckdns.org/v1"
    _configure_gateway(monkeypatch, base_url=raw_url)
    seen_requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append(request)
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": GATEWAY_MODEL}]})
        if request.url.path == "/v1/chat/completions":
            body = json.loads(request.content)
            assert body["model"] == GATEWAY_MODEL
            # Modest output cap for CPU VM (caller requested 4096, capped to 1024)
            assert body["max_tokens"] == 1024
            return httpx.Response(
                200,
                json={
                    "model": GATEWAY_MODEL,
                    "choices": [
                        {"message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}
                    ],
                    "usage": {"prompt_tokens": 12, "completion_tokens": 2},
                },
            )
        return httpx.Response(404, json={"error": "unexpected path"})

    provider = OllamaGatewayProvider(transport=httpx.MockTransport(handler))
    health = await provider.health_check()
    assert health.available is True

    reply = await provider.chat([Message(role="user", content="ping")], max_tokens=4096)
    assert reply.provider == "ollama_gateway"
    assert reply.content == "ok"

    assert len(seen_requests) == 2
    assert str(seen_requests[0].url) == "https://jarvis-ollama-in.duckdns.org/v1/models"
    assert str(seen_requests[1].url) == "https://jarvis-ollama-in.duckdns.org/v1/chat/completions"
    for req in seen_requests:
        assert "/v1/v1" not in str(req.url)
        assert "/api/" not in str(req.url)
        assert req.headers["Authorization"] == f"Bearer {GATEWAY_SECRET}"


@pytest.mark.asyncio
async def test_non_https_gateway_url_rejected_without_sending_key(isolated_env, monkeypatch):
    _configure_gateway(monkeypatch, base_url="http://jarvis-ollama-in.duckdns.org/v1")
    requests_sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests_sent.append(request)
        return httpx.Response(200, json={})

    provider = OllamaGatewayProvider(transport=httpx.MockTransport(handler))
    with pytest.raises(ConnectionError, match="HTTPS"):
        await provider.chat([Message(role="user", content="hi")])
    assert not requests_sent


@pytest.mark.asyncio
async def test_fallback_when_gateway_unreachable_or_unsupported(isolated_env, monkeypatch):
    _configure_gateway(monkeypatch)
    monkeypatch.setenv("OLLAMA_MAX_RETRIES", "1")
    get_settings.cache_clear()

    def failing_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("gateway unreachable", request=request)

    router = AIRouter()
    router._providers["ollama_gateway"] = OllamaGatewayProvider(
        transport=httpx.MockTransport(failing_handler)
    )
    fallback_stub = StubProvider("ollama_cloud", reply="served by fallback")
    router._providers["ollama_cloud"] = fallback_stub

    response = await router.chat([Message(role="user", content="hello")])
    assert response.provider == "ollama_cloud"
    assert response.content == "served by fallback"

    # Also verify 422 (unsupported request) triggers fallback cleanly
    def unsupported_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(422, json={"error": "unsupported feature"})

    router._providers["ollama_gateway"] = OllamaGatewayProvider(
        transport=httpx.MockTransport(unsupported_handler)
    )
    response2 = await router.chat([Message(role="user", content="hello again")])
    assert response2.provider == "ollama_cloud"


@pytest.mark.asyncio
async def test_screenshot_vision_input_and_fallback(isolated_env, monkeypatch):
    _configure_gateway(monkeypatch)
    captured_payload: dict[str, Any] = {}

    def vision_handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured_payload
        captured_payload = json.loads(request.content)
        vision_json = json.dumps({
            "summary": "A 1x1 synthetic test image",
            "elements": [],
            "application": "Test",
            "errors_detected": [],
            "recommended_actions": [],
            "confidence": 0.99,
        })
        return httpx.Response(
            200,
            json={
                "model": GATEWAY_MODEL,
                "choices": [{"message": {"role": "assistant", "content": vision_json}}],
                "usage": {"prompt_tokens": 50, "completion_tokens": 25},
            },
        )

    router = AIRouter()
    router._providers["ollama_gateway"] = OllamaGatewayProvider(
        transport=httpx.MockTransport(vision_handler)
    )

    analyzer = VisionAnalyzer(router=router)
    result = await analyzer.analyze_screenshot(TINY_PNG_B64, query="What is in this screenshot?")
    assert result.provider == "ollama_gateway"
    assert result.summary == "A 1x1 synthetic test image"
    assert result.confidence == pytest.approx(0.99)

    user_msg = captured_payload["messages"][1]
    assert isinstance(user_msg["content"], list)
    assert user_msg["content"][0]["type"] == "image_url"
    assert user_msg["content"][0]["image_url"]["url"].startswith("data:image/png;base64,")

    # Verify fallback to existing vision provider when gateway fails
    def failing_vision(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": "vision unsupported"})

    router._providers["ollama_gateway"] = OllamaGatewayProvider(
        transport=httpx.MockTransport(failing_vision)
    )
    router._providers["ollama_cloud"] = StubProvider(
        "ollama_cloud",
        reply=json.dumps({"summary": "Fallback vision ok", "confidence": 0.8}),
    )
    fallback_result = await analyzer.analyze_screenshot(TINY_PNG_B64, query="Describe")
    assert fallback_result.provider == "ollama_cloud"
    assert fallback_result.summary == "Fallback vision ok"


@pytest.mark.asyncio
async def test_tool_call_parsing_string_and_dict_arguments(isolated_env, monkeypatch):
    _configure_gateway(monkeypatch)

    def tool_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "model": GATEWAY_MODEL,
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "call_1",
                                    "type": "function",
                                    "function": {
                                        "name": "get_datetime",
                                        "arguments": {"timezone": "UTC"},
                                    },
                                },
                                {
                                    "id": "call_2",
                                    "type": "function",
                                    "function": {
                                        "name": "system_info",
                                        "arguments": '{"verbose": false}',
                                    },
                                },
                            ],
                        },
                        "finish_reason": "tool_calls",
                    }
                ],
                "usage": {"prompt_tokens": 30, "completion_tokens": 18},
            },
        )

    provider = OllamaGatewayProvider(transport=httpx.MockTransport(tool_handler))
    response = await provider.chat([Message(role="user", content="What time is it?")])
    assert response.provider == "ollama_gateway"
    assert response.content == ""
    assert response.tool_calls is not None
    assert len(response.tool_calls) == 2
    assert response.tool_calls[0]["function"]["name"] == "get_datetime"
    assert json.loads(response.tool_calls[0]["function"]["arguments"]) == {"timezone": "UTC"}
    assert response.tool_calls[1]["function"]["name"] == "system_info"
    assert json.loads(response.tool_calls[1]["function"]["arguments"]) == {"verbose": False}


@pytest.mark.asyncio
async def test_secret_redaction_on_auth_and_transport_errors(isolated_env, monkeypatch):
    _configure_gateway(monkeypatch)
    monkeypatch.setenv("OLLAMA_MAX_RETRIES", "1")
    get_settings.cache_clear()

    def auth_error_handler(request: httpx.Request) -> httpx.Response:
        # Simulate a leaky upstream error that echoes the secret and Bearer header
        return httpx.Response(
            401,
            text=f"Unauthorized for Bearer {GATEWAY_SECRET} (key={GATEWAY_SECRET})",
        )

    provider = OllamaGatewayProvider(transport=httpx.MockTransport(auth_error_handler))
    with pytest.raises(ConnectionError) as exc_info:
        await provider.chat([Message(role="user", content="hello")])

    err_msg = str(exc_info.value)
    assert "401" in err_msg
    assert "OLLAMA_API_KEY" in err_msg
    assert GATEWAY_SECRET not in err_msg

    health = await provider.health_check()
    assert health.available is False
    assert "401" in (health.error or "")
    assert GATEWAY_SECRET not in (health.error or "")

    redacted = redact_secrets(
        f"Authorization: Bearer {GATEWAY_SECRET} failed with {GATEWAY_SECRET}",
        (GATEWAY_SECRET,),
    )
    assert GATEWAY_SECRET not in redacted
    assert "[REDACTED]" in redacted


@pytest.mark.asyncio
async def test_modest_context_trimming_for_cpu_vm(isolated_env, monkeypatch):
    _configure_gateway(monkeypatch)
    monkeypatch.setenv("OLLAMA_MAX_CONTEXT_TOKENS", "512")
    get_settings.cache_clear()
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured
        captured = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "model": GATEWAY_MODEL,
                "choices": [{"message": {"role": "assistant", "content": "trimmed ok"}}],
            },
        )

    provider = OllamaGatewayProvider(transport=httpx.MockTransport(handler))
    messages = [Message(role="system", content="You are Jarvis.")]
    for i in range(15):
        messages.append(Message(role="user", content=f"turn {i} " + ("x" * 400)))
    messages.append(Message(role="user", content="final question"))

    await provider.chat(messages)
    sent_messages = captured["messages"]
    assert sent_messages[0]["role"] == "system"
    assert sent_messages[-1]["content"] == "final question"
    assert len(sent_messages) < len(messages)


@pytest.mark.asyncio
async def test_streaming_sse_and_no_midstream_fallback(isolated_env, monkeypatch):
    _configure_gateway(monkeypatch)

    sse_body = (
        'data: {"model": "qwen3.6:35b", "choices": [{"delta": {"content": "Hello "}}]}\n\n'
        'data: {"model": "qwen3.6:35b", "choices": [{"delta": {"content": "world"}}]}\n\n'
        "data: [DONE]\n\n"
    )

    def stream_handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/chat/completions"
        assert request.headers["Authorization"] == f"Bearer {GATEWAY_SECRET}"
        return httpx.Response(200, text=sse_body, headers={"Content-Type": "text/event-stream"})

    router = AIRouter()
    router._providers["ollama_gateway"] = OllamaGatewayProvider(
        transport=httpx.MockTransport(stream_handler)
    )
    chunks = []
    async for chunk in router.chat_stream([Message(role="user", content="say hi")]):
        chunks.append(chunk)

    assert "".join(c.content for c in chunks) == "Hello world"
    assert chunks[-1].done is True
    assert all(c.provider == "ollama_gateway" for c in chunks)


@pytest.mark.asyncio
async def test_brain_does_not_replay_started_tool_action(isolated_env, monkeypatch):
    _configure_gateway(monkeypatch)
    monkeypatch.setenv("JARVIS_DATABASE_URL", "sqlite+aiosqlite:///:memory:")
    from jarvis.brain.jarvis_brain import JarvisBrain
    from jarvis.executor.executor import Executor
    from jarvis.tools.base import Tool, ToolCategory, ToolMetadata, ToolResult
    from jarvis.tools.registry import ToolRegistry
    from jarvis.verification.verifier import Verifier

    call_count = 0

    class ReadOnlyCounterTool(Tool):
        @property
        def metadata(self) -> ToolMetadata:
            return ToolMetadata(
                name="read_clock",
                description="Read a clock value",
                category=ToolCategory.SYSTEM,
            )

        async def execute(self, **params: Any) -> ToolResult:
            nonlocal call_count
            call_count += 1
            return ToolResult(success=True, output={"now": "12:00"})

    class RepeatToolRouter:
        def __init__(self) -> None:
            self.step = 0

        async def chat(self, messages, **kwargs) -> ChatResponse:
            self.step += 1
            if self.step <= 2:
                # Model tries to invoke the exact same tool twice in a row
                return ChatResponse(
                    content="",
                    model=GATEWAY_MODEL,
                    provider="ollama_gateway",
                    tool_calls=[{
                        "id": f"call_{self.step}",
                        "type": "function",
                        "function": {"name": "read_clock", "arguments": "{}"},
                    }],
                )
            return ChatResponse(
                content="The time is 12:00.",
                model=GATEWAY_MODEL,
                provider="ollama_gateway",
            )

    from jarvis.database import core
    from jarvis.database.migrations import run_migrations
    from jarvis.memory.context_manager import ContextManager
    from jarvis.memory.memory_manager import MemoryManager
    from jarvis.planner.planner import Planner
    from jarvis.team.runtime import UnifiedOrchestrator

    core.configure_database("sqlite+aiosqlite:///:memory:")
    await run_migrations()

    async def embed(texts):
        return [[] for _ in texts]

    registry = ToolRegistry()
    registry.register(ReadOnlyCounterTool())

    brain = JarvisBrain()
    brain._initialized = True
    brain._router = RepeatToolRouter()
    brain._tools = registry
    brain._verifier = Verifier()
    brain._executor = Executor(registry, brain._verifier)
    brain._memory = MemoryManager()
    monkeypatch.setattr(brain._memory, "_embed_async", embed)
    brain._context = ContextManager(brain._memory)
    brain._planner = Planner(brain._router, registry)
    brain._orchestrator = UnifiedOrchestrator(brain._router, registry, brain._executor)
    monkeypatch.setattr(
        brain,
        "_preprocess_multimodal_input",
        lambda user_input: (user_input, user_input),
    )

    result = await brain.process("check clock")
    assert call_count == 1
    assert result.provider == "ollama_gateway"
    assert "12:00" in result.content

