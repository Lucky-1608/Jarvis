"""Comprehensive tests for Jarvis OS production engineering upgrades (Phases 1–18)."""

from __future__ import annotations

import pytest

from jarvis.brain.jarvis_brain import JarvisBrain
from jarvis.config.settings import get_settings
from jarvis.database import core
from jarvis.memory.digital_twin import digital_twin_service
from jarvis.memory.experience import experience_engine
from jarvis.memory.memory_manager import MemoryManager
from jarvis.memory.time_travel import time_travel_memory
from jarvis.monitoring.observability import (
    observability_service,
    self_evaluation_engine,
    self_healing_service,
)
from jarvis.personal.trackers import personal_trackers
from jarvis.planner.planner import ExecutionPlan, PlanStep
from jarvis.plugins.sdk import PluginManifest, plugin_sdk, sync_plugin_manifests_from_package
from jarvis.providers.base import (
    AIProvider,
    BudgetExceededError,
    ChatResponse,
    Message,
    ProviderCapabilities,
    ProviderHealth,
    StreamChunk,
)
from jarvis.router.ai_router import AIRouter
from jarvis.security.policy import policy_engine
from jarvis.server.auth import local_owner_principal
from jarvis.team import team_registry
from jarvis.voice.assistant import VoiceState, VoiceStateMachine


class _StreamingStubProvider(AIProvider):
    name = "stub_stream"
    capabilities = ProviderCapabilities(
        reasoning=True, coding=True, fast=True, streaming=True, local=False
    )

    def __init__(self, *, fail: bool = False, model_name: str = "stub-model-1") -> None:
        super().__init__()
        self._fail = fail
        self._default_model = model_name

    async def chat(self, messages, **kwargs):
        if self._fail:
            raise ConnectionError("Primary provider down")
        return ChatResponse(
            content="Fallback OK",
            model=self._default_model,
            provider=self.name,
            usage={"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
            latency_ms=12.5,
        )

    async def chat_stream(self, messages, **kwargs):
        if self._fail:
            raise ConnectionError("Stream down")
        for tok in ("Hello ", "streaming ", "Jarvis!"):
            yield StreamChunk(
                content=tok, done=False, provider=self.name, model=self._default_model
            )
        yield StreamChunk(content="", done=True, provider=self.name, model=self._default_model)

    async def health_check(self) -> ProviderHealth:
        return ProviderHealth(
            name=self.name, available=not self._fail, latency_ms=5.0, model=self._default_model
        )


@pytest.mark.asyncio
async def test_router_fallback_discovery_and_budget():
    router = AIRouter()
    router._providers.clear()
    router._primary_name = "primary_fail"
    router._fallback_names = ["secondary_ok"]
    router.register_provider("primary_fail", _StreamingStubProvider(fail=True, model_name="m1"))
    router.register_provider("secondary_ok", _StreamingStubProvider(fail=False, model_name="m2"))

    resp = await router.chat([Message(role="user", content="ping")], capability="coding")
    assert resp.content == "Fallback OK"
    assert resp.model == "m2"

    discovered = await router.discover_models()
    assert "secondary_ok" in discovered
    assert any(m["id"] == "m2" for m in discovered["secondary_ok"])

    # Enforce daily budget ceiling
    router._daily_cost_ceiling_usd = 0.0001
    router._daily_cost_usd = 0.0002
    with pytest.raises(BudgetExceededError):
        await router.chat([Message(role="user", content="over budget")])


@pytest.fixture
async def isolated_db(tmp_path, monkeypatch):
    """Bind database core to an isolated temporary SQLite database per async test."""
    monkeypatch.setenv("JARVIS_SECRET_KEY", "upgrade-test-secret-key-at-least-32b")
    monkeypatch.setenv("JARVIS_DEPLOYMENT_PROFILE", "personal_prod")
    monkeypatch.setenv("JARVIS_AUTO_MIGRATE", "true")
    monkeypatch.setenv("JARVIS_FILE_ROOT", str(tmp_path))
    get_settings.cache_clear()
    policy_engine.resume_autonomous_execution()
    url = f"sqlite+aiosqlite:///{(tmp_path / 'upgrade_test.db').as_posix()}"
    engine = core.configure_database(url)
    from jarvis.database.migrations import run_migrations

    await run_migrations()
    yield engine
    await engine.dispose()
    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_brain_true_token_streaming(isolated_db, monkeypatch):
    brain = JarvisBrain()
    await brain.initialize()
    stub = _StreamingStubProvider()
    brain._router._providers.clear()
    brain._router._primary_name = "stub_stream"
    brain._router._fallback_names = []
    brain._router.register_provider("stub_stream", stub)

    async def _fake_embed(texts):
        return [[0.0] * 384 for _ in texts]

    monkeypatch.setattr(brain.memory, "_embed_async", _fake_embed)

    chunks = []
    async for chunk in brain.process_stream(
        "Explain Python decorators simply", principal=local_owner_principal()
    ):
        if chunk.content:
            chunks.append(chunk.content)
    assert "".join(chunks) == "Hello streaming Jarvis!"


def test_56_role_agent_catalog_and_desktop_agent():
    roles = team_registry.list_logical_roles()
    a_codes = {r["code"] for r in roles if str(r.get("code", "")).startswith("A")}
    assert len(a_codes) == 56
    for i in range(1, 57):
        assert f"A{i:02d}" in a_codes

    assert team_registry.resolve_role("DESKTOP") is not None
    desktop_cls = team_registry.get_agent("Desktop Agent")
    assert desktop_cls is not None
    defn = desktop_cls().get_definition().to_dict()
    assert defn["supports_cancellation"] is True
    assert "input_schema" in defn and "output_schema" in defn

    # Safety notices on regulated domains
    for code in ("A25", "A36", "A50", "A51"):
        role = team_registry.resolve_role(code)
        assert role and role["safety_notice"]


@pytest.mark.asyncio
async def test_memory_advanced_experience_timetravel_and_twin(isolated_db, tmp_path):
    mm = MemoryManager()
    # Store & check TTL expiration
    expired_ids = await mm.store(
        "Temporary expired note", user_id=1, organization_id=1, ttl_seconds=1
    )
    assert expired_ids

    await mm.store("User prefers dark mode UI", category="preference", user_id=1, organization_id=1)
    await mm.store(
        "User prefers not dark mode UI", category="preference", user_id=1, organization_id=1
    )
    contradictions = await mm.detect_contradictions(
        "User prefers dark mode UI", user_id=1, organization_id=1, category="preference"
    )
    assert len(contradictions) >= 1

    exported = await mm.export_memories(user_id=1, organization_id=1, fmt="markdown")
    assert exported["format"] == "markdown"
    assert "Jarvis Scoped Memory Export" in exported["content"]

    # Experience Engine
    await experience_engine.record(
        kind="correction",
        subject="TypeScript imports",
        summary="Always run tsc --noEmit after editing TSX pages",
        outcome="corrected",
        user_id=1,
        organization_id=1,
    )
    guidance = await experience_engine.get_planning_guidance(
        "Fix TypeScript errors in TSX pages", user_id=1, organization_id=1
    )
    assert any("TypeScript" in g["subject"] for g in guidance)

    # Time-Travel Snapshots
    snap = await time_travel_memory.create_snapshot(
        user_id=1, organization_id=1, label="Phase19 Snapshot"
    )
    assert snap["version"] >= 1
    restored = await time_travel_memory.restore_snapshot(snap["id"], user_id=1, memory_manager=mm)
    assert restored["snapshot_id"] == snap["id"]

    # Digital Twin opt-in CRUD
    prof = await digital_twin_service.upsert_profile(
        user_id=1,
        organization_id=1,
        opt_in_enabled=True,
        display_name="Hrishikesh",
        coding_conventions={"python": "ruff-100"},
    )
    assert prof["opt_in_enabled"] is True
    assert prof["display_name"] == "Hrishikesh"


def test_voice_state_machine_and_plugin_sdk():
    sm = VoiceStateMachine()
    assert sm.state == VoiceState.IDLE
    sm.transition(VoiceState.LISTENING)
    sm.transition(VoiceState.TRANSCRIBING)
    sm.transition(VoiceState.PROCESSING)
    sm.transition(VoiceState.SPEAKING)
    sm.cancel_to_idle()
    assert sm.state == VoiceState.IDLE
    assert sm.interrupted is True

    manifests = sync_plugin_manifests_from_package()
    assert len(manifests) > 10
    connectors = plugin_sdk.get_connector_statuses()
    assert any(c["id"] == "github" for c in connectors)
    with pytest.raises(ValueError):
        plugin_sdk.register_manifest(
            PluginManifest(plugin_id="bad id!", name="Invalid", sdk_version="2.0.0")
        )


@pytest.mark.asyncio
async def test_watchers_trackers_observability_and_plan_pause(isolated_db):
    from jarvis.automation.watchers import watchers_service

    w = watchers_service.register(kind="file", target="pyproject.toml", label="PyProject")
    res = await watchers_service.check_watcher(w["id"])
    assert res["last_status"] == "ok"
    assert res["last_details"]["exists"] is True

    extracted = personal_trackers.extract_meeting_actions(
        "Alice will update the deployment guide.\nAction item: Verify native DLL build."
    )
    assert extracted["action_count"] == 2

    sys_metrics = observability_service.get_system_metrics()
    assert sys_metrics["cpu_count"] >= 1
    diag = await self_healing_service.diagnose()
    assert diag["database"]["healthy"] is True
    ev = await self_evaluation_engine.evaluate(user_id=1, organization_id=1)
    assert "tool_reliability" in ev

    # Verify plan pause status computation
    plan = ExecutionPlan(goal="Pause test", steps=[PlanStep(0, "Step 0")])
    plan.metadata["paused"] = True
    assert plan.compute_status() == "paused"


@pytest.mark.asyncio
async def test_vnexus_lifeos_wiring_selector_policy_and_connector(monkeypatch):
    from jarvis.plugins.v_nexus.plugin import VNEXUS_RESOURCES, VNexusApiCallTool
    from jarvis.router.tool_selector import ToolSelector
    from jarvis.tools.base import RiskLevel
    from jarvis.tools.registry import ToolRegistry

    # 1. Verify ToolSelector routes both 'LifeOS' and 'V-Nexus' prompts to v_nexus_api_call
    registry = ToolRegistry()
    tool = VNexusApiCallTool()
    registry.register(tool)
    selector = ToolSelector(AIRouter(), registry)
    assert "v_nexus_api_call" in await selector.select_tools("fetch my tasks from LifeOS")
    assert "v_nexus_api_call" in await selector.select_tools("show my V-Nexus goals")

    # 2. Verify PolicyEngine classifies GET as LOW and POST/DELETE as HIGH
    assert (
        policy_engine.classify_risk(tool, {"resource_type": "tasks", "method": "GET"})
        == RiskLevel.LOW
    )
    assert (
        policy_engine.classify_risk(tool, {"resource_type": "tasks", "method": "POST"})
        == RiskLevel.HIGH
    )
    assert (
        policy_engine.classify_risk(tool, {"resource_type": "tasks", "method": "DELETE"})
        == RiskLevel.HIGH
    )

    # 3. Verify Connector status reflects VNEXUS_PAT cleanly and lists full resource set
    expected_res = {"tasks", "notes", "goals", "habits", "finances", "teams", "ideas"}
    assert expected_res.issubset(set(VNEXUS_RESOURCES))
    monkeypatch.setenv("VNEXUS_PAT", "vnexus_sk_test_dummy")
    connectors = plugin_sdk.get_connector_statuses()
    vn = next((c for c in connectors if c["id"] == "v_nexus"), None)
    assert vn is not None and vn["configured"] is True
