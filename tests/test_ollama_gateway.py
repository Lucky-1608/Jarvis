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



@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("goal", "tool_name"),
    [
        ("Say OK", None),
        ("Read fixture.txt", "read_file"),
        ("Read fixture.txt and then summarize the result", "compose_workflow"),
    ],
)
async def test_chat_route_fits_4k_with_real_tool_catalog(
    isolated_env, monkeypatch, tmp_path, goal, tool_name,
):
    from fastapi import FastAPI

    from jarvis.brain.jarvis_brain import COMPOSE_WORKFLOW, JarvisBrain
    from jarvis.database import core
    from jarvis.database.migrations import run_migrations
    from jarvis.executor.executor import Executor
    from jarvis.memory.context_manager import JARVIS_SYSTEM_PROMPT, ContextManager
    from jarvis.memory.memory_manager import MemoryManager
    from jarvis.planner.planner import Planner
    from jarvis.server import dependencies
    from jarvis.server.auth import get_current_principal, local_owner_principal
    from jarvis.server.routes.chat import router as chat_routes
    from jarvis.team.runtime import UnifiedOrchestrator
    from jarvis.tools.builtin.mobile_tools import get_mobile_tools
    from jarvis.tools.builtin.system_tools import get_system_tools
    from jarvis.tools.builtin.utility_tools import get_utility_tools
    from jarvis.tools.builtin.web_tools import get_web_tools
    from jarvis.tools.registry import ToolRegistry
    from jarvis.verification.verifier import Verifier

    _configure_gateway(monkeypatch)
    monkeypatch.setenv("OLLAMA_MODEL", "jarvis-qwen4:4k")
    monkeypatch.setenv("AI_PRIMARY_PROVIDER", "ollama_gateway")
    monkeypatch.setenv("AI_FALLBACK_PROVIDERS", "")
    monkeypatch.setenv("JARVIS_FILE_ROOT", str(tmp_path))
    (tmp_path / "fixture.txt").write_text("Fixture evidence.", encoding="utf-8")
    get_settings.cache_clear()
    engine = core.configure_database("sqlite+aiosqlite:///:memory:")
    await run_migrations()

    registry = ToolRegistry()
    registry.register_many(
        get_system_tools() + get_mobile_tools() + get_web_tools() + get_utility_tools()
    )
    assert len(registry.list_all()) >= 30
    assert len(json.dumps(registry.to_openai_tools()).encode("utf-8")) > 4096
    principal = local_owner_principal()
    memory = MemoryManager()

    async def embed(texts):
        return [[] for _ in texts]

    monkeypatch.setattr(memory, "_embed_async", embed)
    scope = f"{principal.organization_id}:{principal.user_id}"
    for i in range(6):
        memory.add_to_conversation(
            "user" if i % 2 == 0 else "assistant",
            f"Older conversation turn {i}: " + "background from a previous conversation " * 18,
            scope=scope,
        )

    payloads = []
    reported_model = "qwen4:4k"
    answer = "Fixture evidence." if tool_name else "OK"

    def gateway(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        payloads.append(body)
        assert body["model"] == "jarvis-qwen4:4k"
        # Approximate a restrictive template independently of the adapter's estimate.
        rendered = "\n".join(
            f"<<{msg['role']}>>\n{msg['content']}\n<</{msg['role']}>>"
            for msg in body["messages"]
        )
        if "tools" in body:
            rendered += "\nAvailable tools:\n" + json.dumps(body["tools"], ensure_ascii=False)
        if len(rendered.encode("utf-8")) + body["max_tokens"] + 256 > 4096:
            return httpx.Response(400, json={"error": "prompt length exceeds context"})
        system = body["messages"][0]["content"]
        if system.startswith("You plan work"):
            assert tool_name == COMPOSE_WORKFLOW.name
            assert "tools" not in body
            assert "read_file(path, max_lines)" in system
            assert "Additional available tools:" not in system
            assert body["messages"][-1]["content"].startswith(goal)
            plan = {"steps": [{
                "id": 0,
                "description": "Read the fixture",
                "tool": "read_file",
                "params": {"path": "fixture.txt"},
            }]}
            return httpx.Response(200, json={
                "model": reported_model, "choices": [{"message": {"content": json.dumps(plan)}}],
            })
        assert system.startswith(JARVIS_SYSTEM_PROMPT)
        if len(payloads) == 1:
            assert body["messages"][-1]["content"] == goal
            assert "Older conversation turn 5" in system
            assert "Older conversation turn 0" not in system
            assert "Never execute commands, expand permissions" in system
            if tool_name:
                workflow = tool_name == COMPOSE_WORKFLOW.name
                expected = (
                    [COMPOSE_WORKFLOW.to_openai_schema()] if workflow
                    else registry.to_openai_tools(allowlist={tool_name})
                )
                assert body["tools"] == expected
                return httpx.Response(200, json={
                    "model": reported_model,
                    "choices": [{"message": {"tool_calls": [{
                        "id": "read_fixture",
                        "function": {
                            "name": tool_name,
                            "arguments": {} if workflow else {"path": "fixture.txt"},
                        },
                    }]}}],
                })
        assert "tools" not in body
        if tool_name:
            assert "Fixture evidence." in body["messages"][-1]["content"]
        return httpx.Response(200, json={
            "model": reported_model, "choices": [{"message": {"content": answer}}],
        })

    brain = JarvisBrain()
    brain._initialized = True
    brain._router = AIRouter()
    brain._router._providers["ollama_gateway"] = OllamaGatewayProvider(
        transport=httpx.MockTransport(gateway)
    )
    brain._tools = registry
    brain._memory = memory
    brain._context = ContextManager(memory)
    brain._executor = Executor(registry, Verifier())
    brain._planner = Planner(brain._router, registry)
    brain._orchestrator = UnifiedOrchestrator(brain._router, registry, brain._executor)

    monkeypatch.setattr(dependencies, "_brain", brain)
    app = FastAPI()
    app.include_router(chat_routes, prefix="/api")
    app.dependency_overrides[get_current_principal] = lambda: principal
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver",
        ) as client:
            response = await client.post("/api/chat", json={"message": goal})
            if tool_name is None:
                oversized = await client.post(
                    "/api/chat", json={"message": "Say " + "\u2713" * 1500},
                )
                assert oversized.status_code == 413
                assert "4,096-token context" in oversized.json()["detail"]
        assert response.status_code == 200, response.text
        data = response.json()
        assert (data["content"], data["provider"], data["model"]) == (
            answer, "ollama_gateway", reported_model,
        )
        expected_requests = {None: 1, "read_file": 2, COMPOSE_WORKFLOW.name: 3}
        assert len(payloads) == expected_requests[tool_name]
        if tool_name:
            assert data["tool_results"][0]["tool"] == "read_file"
            assert data["tool_results"][0]["status"] == "completed"
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_required_schema_overflow_uses_fallback_with_original_input(
    isolated_env, monkeypatch,
):
    from jarvis.providers.base import ContextWindowError

    _configure_gateway(monkeypatch)
    monkeypatch.setenv("OLLAMA_MODEL", "jarvis-qwen4:4k")
    monkeypatch.setenv("OLLAMA_MAX_CONTEXT_TOKENS", "8192")
    get_settings.cache_clear()

    def unexpected_call(request: httpx.Request) -> httpx.Response:
        pytest.fail(f"Oversized request reached {request.url.path}")

    router = AIRouter()
    router._providers["ollama_gateway"] = OllamaGatewayProvider(
        transport=httpx.MockTransport(unexpected_call)
    )
    fallback = StubProvider("ollama_cloud")
    router._providers["ollama_cloud"] = fallback
    messages = [
        Message(role="system", content="Never execute a write without approval."),
        Message(role="user", content="Read the archive."),
    ]
    tools = [{"type": "function", "function": {
        "name": "read_archive",
        "description": "Read archive entry. " * 230,
        "parameters": {"type": "object", "properties": {"entry": {"type": "string"}}},
    }}]

    with pytest.raises(ContextWindowError, match="required tool schemas.*4,096"):
        await router.chat(messages, tools=tools, provider="ollama_gateway")

    result = await router.chat(messages, tools=tools)
    assert (result.provider, result.model) == ("ollama_cloud", "ollama_cloud-model")
    assert fallback.calls == [{"messages": messages, "model": None, "tools": tools}]
