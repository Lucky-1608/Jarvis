"""Tests for Phase C: 5-role model router, micro-USD BudgetGuard & Azure Speech adapter."""

from __future__ import annotations

import httpx
import pytest

from jarvis.providers.azure_speech import AzureSpeechAdapter
from jarvis.providers.base import AIProvider, BudgetExceededError, ChatResponse, Message
from jarvis.router.ai_router import AIRouter
from jarvis.router.role_catalog import BudgetGuard, ModelRole, RoleCatalog, RoleEndpoint


class _StubProvider(AIProvider):
    def __init__(self, name: str, reply: str = "ok") -> None:
        super().__init__()
        self._name = name
        self._reply = reply
        self.calls: list[dict] = []

    @property
    def name(self) -> str:
        return self._name

    async def chat(self, messages, **kwargs) -> ChatResponse:
        self.calls.append({"messages": messages, "kwargs": kwargs})
        return ChatResponse(
            content=self._reply,
            model=kwargs.get("model") or f"{self._name}-default",
            provider=self._name,
            usage={"prompt_tokens": 1000, "completion_tokens": 500, "total_tokens": 1500},
        )

    async def chat_stream(self, messages, **kwargs):
        yield  # pragma: no cover

    async def health_check(self):
        return None  # pragma: no cover


def test_role_catalog_env_overrides_and_micro_usd_estimation(monkeypatch):
    monkeypatch.setenv("JARVIS_ROLE_DECIDE", "groq:llama-3.1-8b-instant")
    monkeypatch.setenv("JARVIS_ROLE_BRAIN", "openai_compat:gpt-4.1")
    catalog = RoleCatalog()

    decide = catalog.resolve(ModelRole.DECIDE)
    assert decide.provider == "groq"
    assert decide.model == "llama-3.1-8b-instant"

    brain = catalog.resolve("brain")
    assert brain.provider == "openai_compat"
    assert brain.model == "gpt-4.1"
    # 1000 prompt @ 500 + 1000 completion @ 1500 = 2000 micro-USD
    assert brain.estimate_micro_usd(1000, 1000) == 2000


def test_budget_guard_enforces_session_and_user_caps():
    guard = BudgetGuard(max_session_micro_usd=1000, max_user_daily_micro_usd=1500)
    guard.check_budget(session_id="s1", user_id=1, estimated_micro_usd=600)
    guard.record_spend(600, session_id="s1", user_id=1)

    snap = guard.snapshot(session_id="s1", user_id=1)
    assert snap["session_spent_micro_usd"] == 600
    assert snap["session_remaining_micro_usd"] == 400

    # Exceeding session cap raises BudgetExceededError
    with pytest.raises(BudgetExceededError, match="Session budget cap"):
        guard.check_budget(session_id="s1", user_id=1, estimated_micro_usd=500)

    # Different session shares user daily cap
    guard.record_spend(900, session_id="s2", user_id=1)
    with pytest.raises(BudgetExceededError, match="Daily user budget cap"):
        guard.check_budget(session_id="s3", user_id=1, estimated_micro_usd=100)


@pytest.mark.asyncio
async def test_ai_router_chat_for_role_routes_and_charges_budget():
    router = AIRouter()
    fast_stub = _StubProvider("groq", reply="allow")
    router._providers["groq"] = fast_stub
    router._budget_guard = BudgetGuard(max_session_micro_usd=500, max_user_daily_micro_usd=5000)
    router.set_role_endpoint(
        RoleEndpoint(
            role=ModelRole.DECIDE,
            provider="groq",
            model="llama-fast",
            capability="fast",
            prompt_micro_usd_per_1k=200,
            completion_micro_usd_per_1k=400,
        )
    )

    resp = await router.chat_for_role(
        ModelRole.DECIDE,
        [Message(role="user", content="Is this action safe?")],
        session_id="sess_role_1",
        user_id=7,
    )
    assert resp.content == "allow"
    assert fast_stub.calls[0]["kwargs"]["model"] == "llama-fast"
    # 1000 prompt @ 200 + 500 completion @ 400 = 400 micro-USD charged
    status = router.get_budget_status(session_id="sess_role_1", user_id=7)
    assert status["session_spent_micro_usd"] == 400

    # Second call should still pass pre-check (400 <= 500), then third call hits cap (800 > 500)
    await router.chat_for_role(
        ModelRole.DECIDE,
        [Message(role="user", content="Check again")],
        session_id="sess_role_1",
        user_id=7,
    )
    with pytest.raises(BudgetExceededError):
        await router.chat_for_role(
            ModelRole.DECIDE,
            [Message(role="user", content="One too many")],
            session_id="sess_role_1",
            user_id=7,
        )


@pytest.mark.asyncio
async def test_azure_speech_adapter_degrades_and_calls_rest():
    unconfigured = AzureSpeechAdapter(
        openai_endpoint="", openai_api_key="", speech_key="", speech_region=""
    )
    assert not unconfigured.available
    with pytest.raises(RuntimeError, match="not configured"):
        await unconfigured.transcribe(b"RIFF....")

    def _handler(request: httpx.Request) -> httpx.Response:
        if "audio/transcriptions" in str(request.url):
            assert request.headers.get("api-key") == "test-key"
            return httpx.Response(200, json={"text": "open notepad"})
        if "tts.speech.microsoft.com" in str(request.url):
            assert request.headers.get("Ocp-Apim-Subscription-Key") == "speech-key"
            assert b"Hello Jarvis" in request.content
            return httpx.Response(200, content=b"ID3-fake-mp3")
        return httpx.Response(404)

    transport = httpx.MockTransport(_handler)
    adapter = AzureSpeechAdapter(
        openai_endpoint="https://jarvis-east.openai.azure.com",
        openai_api_key="test-key",
        whisper_deployment="whisper-1",
        speech_key="speech-key",
        speech_region="centralindia",
    )
    assert adapter.stt_available and adapter.tts_available
    async with httpx.AsyncClient(transport=transport) as client:
        transcript = await adapter.transcribe(b"RIFF0000", client=client)
        assert transcript == "open notepad"
        mp3 = await adapter.synthesize("Hello Jarvis", client=client)
        assert mp3 == b"ID3-fake-mp3"
