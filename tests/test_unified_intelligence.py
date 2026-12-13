"""Exercise the command entry points with a scripted model and real durable runtime."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy import select

from jarvis.brain.jarvis_brain import JarvisBrain
from jarvis.config.settings import get_settings
from jarvis.database import core
from jarvis.database.models import User, WorkflowEvent
from jarvis.executor.executor import Executor
from jarvis.planner.planner import ExecutionPlan, PlanStep, load_plan, save_plan
from jarvis.providers.base import ChatResponse
from jarvis.security.approvals import approval_service
from jarvis.security.policy import policy_engine
from jarvis.server.auth import local_owner_principal
from jarvis.server.dependencies import set_brain
from jarvis.team.runtime import UnifiedOrchestrator
from jarvis.tools.base import Tool, ToolCategory, ToolMetadata, ToolResult

OWNER = local_owner_principal()


def message(content="", tool=None, args=None):
    calls = (
        [{"id": f"call_{tool}", "function": {"name": tool, "arguments": json.dumps(args or {})}}]
        if tool
        else []
    )
    return ChatResponse(content=content, provider="fixture", model="scripted", tool_calls=calls)


def task(number, worker, *, dependencies=None, tool=None, params=None):
    return {
        "id": number,
        "agent_id": worker,
        "description": f"Task {number} evidence",
        "depends_on": dependencies or [],
        "tool": tool,
        "params": params or {},
    }


class ScriptedRouter:
    def __init__(self):
        self.plans = {}
        self.workers = {}
        self.agent_calls = []
        self.syntheses = 0
        self.simple_calls = 0

    async def chat(self, messages, **kwargs):
        system = messages[0].content
        user = messages[1].content
        if system.startswith("You plan work"):
            key = next(key for key in self.plans if user.startswith(key))
            return message(
                json.dumps({"steps": self.plans[key], "reasoning": "Evidence-based DAG"})
            )
        if "Return one consolidated answer" in system:
            self.syntheses += 1
            return message("I combined the findings and checked the saved action records.")
        if system.startswith("You are JARVIS,"):
            if any(key in user for key in self.plans):
                return message(tool="compose_workflow")
            self.simple_calls += 1
            return message("Hello, I'm JARVIS.")
        agent = system.splitlines()[0].removeprefix("You are ").removesuffix(".")
        self.agent_calls.append((agent, user, kwargs.get("user_id")))
        if agent in self.workers:
            return await self.workers[agent](messages)
        if agent == "Reviewer Agent":
            return message(
                '{"approved":true,"score":0.9,"issues":[],"suggestions":[],"summary":"Re'
                'viewed evidence"}'
            )
        return message(f"{agent} finding from its authorized inputs.")


class ProbeTool(Tool):
    def __init__(self, name, output, *, writes=False):
        self._name = name
        self.output = output
        self.writes = writes
        self.calls = []

    @property
    def metadata(self):
        return ToolMetadata(
            self._name,
            "Fixture connector",
            ToolCategory.CUSTOM,
            side_effects="write_external" if self.writes else "read_external",
            idempotent=not self.writes,
        )

    async def execute(self, **params):
        self.calls.append(params)
        if callable(self.output):
            return await self.output()
        return ToolResult(success=True, output=self.output)


@pytest.fixture
async def runtime(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_SECRET_KEY", "unified-fixture-long-test-key")
    monkeypatch.setenv("JARVIS_DEPLOYMENT_PROFILE", "personal_prod")
    monkeypatch.setenv("JARVIS_AUTO_MIGRATE", "true")
    monkeypatch.setenv("JARVIS_FILE_ROOT", str(tmp_path))
    get_settings.cache_clear()
    policy_engine.resume_autonomous_execution()
    url = f"sqlite+aiosqlite:///{(tmp_path / 'intelligence.db').as_posix()}"
    engine = core.configure_database(url)
    brain = JarvisBrain()
    await brain.initialize()
    script = ScriptedRouter()
    monkeypatch.setattr(brain._router, "chat", script.chat)

    async def embed(texts):
        return [[0.0] * 384 for _ in texts]

    monkeypatch.setattr(brain.memory, "_embed_async", embed)
    set_brain(brain)
    yield brain, script, url
    await engine.dispose()
    get_settings.cache_clear()


def transport():
    from jarvis.server.app import create_app

    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()),
        base_url="http://testserver",
        headers={"X-API-Key": "unified-fixture-long-test-key"},
    )


async def run_chat(client, goal, channel="web"):
    response = await client.post("/api/chat", json={"message": goal, "channel": channel})
    assert response.status_code == 200, response.text
    return response.json()


async def inspect(client, plan_id):
    response = await client.get(f"/api/plans/{plan_id}/trace")
    assert response.status_code == 200, response.text
    return response.json()


async def events(channel):
    async with core.AsyncSessionLocal() as db:
        rows = (
            await db.scalars(select(WorkflowEvent).where(WorkflowEvent.type == "goal.received"))
        ).all()
    return [row for row in rows if row.payload["channel"] == channel]


@pytest.mark.asyncio
async def test_voice_research_planning_scheduling_and_approval(runtime):
    brain, script, _ = runtime
    script.plans["Research venues"] = [
        task(0, "Research Agent"),
        task(1, "Productivity Agent", dependencies=[0]),
        task(
            2,
            "Productivity Agent",
            dependencies=[1],
            tool="calendar_create_event",
            params={"summary": "Venue discussion"},
        ),
    ]
    calendar = ProbeTool("calendar_create_event", {"event_id": "event-1"}, writes=True)
    brain.tools.register(calendar)
    research = ProbeTool("web_search", {"source": "fixture venue guide"})
    brain.tools.register(research)

    async def research_worker(messages):
        return (
            message("The venue guide recommends the library.")
            if len(messages) > 2
            else message(tool="web_search")
        )

    script.workers["Research Agent"] = research_worker
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from jarvis.voice.assistant import VoiceAssistant

    voice = VoiceAssistant()
    voice._brain = brain
    voice._recorder = SimpleNamespace(record_until_silence=AsyncMock(return_value=b"\0" * 16000))
    voice._stt = SimpleNamespace(
        transcribe_bytes=AsyncMock(
            return_value="Research venues and schedule a venue discussion",
        )
    )
    voice._tts = SimpleNamespace(speak=AsyncMock())
    result = await voice.listen_and_respond()
    assert result["text"] == "Research venues and schedule a venue discussion"
    voice._tts.speak.assert_awaited_once_with(result["response"])
    voice_events = await events("voice")
    assert len(voice_events) == 1
    async with transport() as client:
        plan = (await inspect(client, voice_events[0].workflow_id))["plan"]
        assert plan["status"] == "awaiting_approval"
        assert research.calls == [{}]
        assert calendar.calls == []
        assert [a[0] for a in script.agent_calls].count("Productivity Agent") == 1
        trace = await inspect(client, plan["id"])
        assert {"intent.resolved", "planner.plan_created", "approval.required"} <= {
            e["type"] for e in trace["events"]
        }
        approval = plan["steps"][2]["approval_id"]
        assert (await client.post(f"/api/trust/approvals/{approval}/approve")).status_code == 200
        resumed = await client.post(f"/api/plans/{plan['id']}/resume")
        assert resumed.json()["status"] == "completed"
        assert resumed.json()["steps"][2]["verification_status"] == "unverified"
        assert calendar.calls == [{"summary": "Venue discussion"}]
        assert script.syntheses == 1
        assert (
            resumed.json()["response"]["content"]
            == "I combined the findings and checked the saved action records."
        )


@pytest.mark.asyncio
async def test_repository_independent_agents_and_review(runtime):
    brain, script, _ = runtime
    script.plans["Analyze repository"] = [
        task(0, "Coding Agent"),
        task(1, "Research Agent"),
        task(2, "Reviewer Agent", dependencies=[0, 1]),
    ]
    ready = asyncio.Event()
    started = []

    async def parallel_worker(messages):
        started.append(messages[0].content.splitlines()[0])
        if len(started) == 2:
            ready.set()
        await asyncio.wait_for(ready.wait(), 2)
        return message(f"Independent evidence from {started[-1]}")

    script.workers["Research Agent"] = parallel_worker
    script.workers["Coding Agent"] = parallel_worker
    async with transport() as client:
        result = await run_chat(client, "Analyze repository structure and review your findings")
        assert result["plan"]["status"] == "completed"
        trace = await inspect(client, result["plan"]["id"])
    reviewer = next(
        a["protocol"] for a in trace["artifacts"] if a["protocol"]["recipient"] == "Reviewer Agent"
    )
    evidence = {a["id"] for a in trace["artifacts"] if a["output"]}
    assert len(reviewer["input_artifacts"]) == 2
    assert set(reviewer["input_artifacts"]) <= evidence
    assert len({a["id"] for a in trace["artifacts"]}) == len(trace["artifacts"]) == 6
    assert result["plan"]["steps"][2]["verification_status"] == "partially_verified"


@pytest.mark.asyncio
async def test_business_document_customer_and_analytics(runtime, tmp_path):
    brain, script, _ = runtime
    (tmp_path / "report.txt").write_text(
        "Purchase report for customer customer-a", encoding="utf-8"
    )
    from jarvis.support.service import support_service

    customer = await support_service.create_customer(
        organization_id=1,
        user_id=1,
        full_name="Fixture customer",
        email="customer@example.test",
    )
    script.plans["Analyze customer"] = [
        task(
            0, "Documentation Agent", tool="DocumentParserTool", params={"file_path": "report.txt"}
        ),
        task(1, "Knowledge Agent", tool="customer_orders", params={"customer_id": customer["id"]}),
        task(2, "Analytics Agent", dependencies=[0, 1]),
    ]

    async def analytics(messages):
        if len(messages) > 2:
            assert '"row_count": 2' in messages[-1].content
            return message("The imported dataset contains two orders.")
        assert "Purchase report" in messages[1].content
        return message(
            tool="analyze_csv",
            args={"csv_text": "order,total\na,25\nb,38", "question": "count orders"},
        )

    script.workers["Analytics Agent"] = analytics
    async with transport() as client:
        result = await run_chat(client, "Analyze customer order volumes from the report")
        assert result["plan"]["status"] == "completed"
        trace = await inspect(client, result["plan"]["id"])
    assert {t["tool"] for t in trace["tool_calls"]} == {
        "DocumentParserTool",
        "customer_orders",
        "analyze_csv",
    }


@pytest.mark.asyncio
async def test_artifact_memory_reused_by_another_capability(runtime):
    brain, script, _ = runtime
    script.plans["Discover lighthouse protocol"] = [task(0, "Research Agent")]
    script.plans["Use lighthouse protocol"] = [task(0, "Productivity Agent")]

    async def research(_):
        return message("lighthouse protocol")

    script.workers["Research Agent"] = research
    async with core.AsyncSessionLocal() as db:
        db.add(
            User(
                id=1,
                username="owner",
                organization_id=1,
                role="admin",
                memory_retention_enabled=True,
            )
        )
        await db.commit()
    async with transport() as client:
        first = await run_chat(client, "Discover lighthouse protocol")
        plan_id = first["plan"]["id"]
        artifact = next(a for a in (await inspect(client, plan_id))["artifacts"] if a["output"])
        saved = await client.post(f"/api/plans/{plan_id}/artifacts/{artifact['id']}/remember")
        assert saved.json()["memory_ids"]
        await run_chat(client, "Use lighthouse protocol")
    prompt = next(entry[1] for entry in script.agent_calls if entry[0] == "Productivity Agent")
    assert saved.json()["memory_ids"][0] in prompt
    assert '"text": "lighthouse protocol"' in prompt


@pytest.mark.asyncio
async def test_worker_failure_retries_once_and_deduplicates_event(runtime):
    _, script, _ = runtime
    script.plans["Retry research"] = [task(0, "Research Agent")]
    attempts = 0

    async def research(_):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise ConnectionError("Synthetic provider interruption")
        return message("Research recovered.")

    script.workers["Research Agent"] = research
    async with transport() as client:
        result = await run_chat(client, "Retry research")
        plan_id = result["plan"]["id"]
        trace = await inspect(client, plan_id)
        assert attempts == 2 and result["plan"]["status"] == "completed"
        assert [e["type"] for e in trace["events"]].count("workflow.replanned") == 1
        replay = await client.post(f"/api/plans/{plan_id}/resume")
        assert replay.json()["response"] == result["plan"]["response"]
        assert script.syntheses == 1


@pytest.mark.asyncio
async def test_restart_and_approval_replay_across_workflows(runtime):
    brain, script, url = runtime
    writes = ProbeTool("fixture_write", {}, writes=True)
    brain.tools.register(writes)
    plan = ExecutionPlan(
        "Restart with unfinished work",
        user_id=1,
        organization_id=1,
        metadata={"runtime": True},
        steps=[PlanStep(0, "Write", "fixture_write")],
    )
    await save_plan(plan)
    first = await brain.execute_workflow(plan, OWNER)
    assert first.plan["status"] == "awaiting_approval"
    approval = first.plan["steps"][0]["approval_id"]
    await approval_service.decide(approval, decider_user_id=1, decider_role="admin", approve=True)
    await core.engine.dispose()
    reconnected = core.configure_database(url)
    try:
        executor = Executor(brain.tools, brain._verifier)
        brain._orchestrator = UnifiedOrchestrator(brain.router, brain.tools, executor)
        loaded = await load_plan(plan.plan_id)
        assert loaded.steps[0].approval_id == approval
        finished = await brain.execute_workflow(loaded, OWNER)
        assert finished.plan["status"] == "completed"
        assert len(writes.calls) == 1
        assert (await brain.execute_workflow(loaded, OWNER)).plan["status"] == "completed"
        assert len(writes.calls) == 1
    finally:
        await reconnected.dispose()


@pytest.mark.asyncio
async def test_delegation_cannot_execute_protected_actions(runtime):
    brain, script, _ = runtime
    script.plans["Delegate repository"] = [task(0, "Research Agent")]
    protected = ProbeTool("write_file", {}, writes=True)
    brain.tools.register(protected)

    async def research(messages):
        if len(messages) > 2:
            assert "could not write" in messages[-1].content
            return message("Protected change is a proposal.")
        return message(
            tool="request_assistance", args={"agent": "Coding Agent", "objective": "Write a file"}
        )

    async def coding(messages):
        if len(messages) > 2:
            assert "unavailable" in messages[-1].content
            return message("I could not write the file.")
        return message(tool="write_file", args={"path": "out.txt", "content": "unsafe"})

    script.workers["Research Agent"] = research
    script.workers["Coding Agent"] = coding
    async with transport() as client:
        result = await run_chat(client, "Delegate repository change")
        trace = await inspect(client, result["plan"]["id"])
    assert protected.calls == []
    assert any(a["protocol"]["parent_task_id"] for a in trace["artifacts"])
    assert script.syntheses == 1


@pytest.mark.asyncio
async def test_cancel_stops_pending_actions_and_hides_trace_from_other_users(runtime):
    brain, _, _ = runtime
    first_started, unblock = asyncio.Event(), asyncio.Event()

    async def wait():
        first_started.set()
        await unblock.wait()
        return ToolResult(success=True, output={"done": True})

    brain.tools.register(ProbeTool("fixture_wait", wait))
    pending = ProbeTool("fixture_pending", {})
    brain.tools.register(pending)
    plan = ExecutionPlan(
        "Cancel during a tool call",
        user_id=1,
        organization_id=1,
        metadata={"runtime": True},
        steps=[
            PlanStep(0, "Read", "fixture_wait"),
            PlanStep(1, "Pending", "fixture_pending", depends_on=[0]),
        ],
    )
    await save_plan(plan)
    async with transport() as client:
        execution = asyncio.create_task(client.post(f"/api/plans/{plan.plan_id}/execute"))
        await asyncio.wait_for(first_started.wait(), 4)
        cancel = await client.post(f"/api/plans/{plan.plan_id}/cancel")
        assert cancel.json()["status"] == "cancelling"
        unblock.set()
        finished = (await execution).json()
        assert finished["status"] == "cancelled"
        assert finished["steps"][1]["status"] == "cancelled"
        assert pending.calls == []
        from jarvis.security.manager import security_manager

        token = security_manager.create_access_token(
            user_id=2, username="other", role="admin", organization_id=1
        )
        outsider = await client.get(
            f"/api/plans/{plan.plan_id}/trace", headers={"Authorization": f"Bearer {token}"}
        )
        assert outsider.status_code == 404


@pytest.mark.asyncio
@pytest.mark.parametrize("channel", ["web", "desktop", "mobile", "voice", "telegram", "whatsapp"])
async def test_all_channels_use_one_authenticated_pipeline_for_simple_requests(runtime, channel):
    _, script, _ = runtime
    async with transport() as client:
        response = await run_chat(client, "Hello", channel)
        assert response["content"] == "Hello, I'm JARVIS."
        assert response["plan"] is None
        client.headers.clear()
        assert (
            await client.post("/api/chat", json={"message": "Hello", "channel": channel})
        ).status_code == 403
    assert script.simple_calls == 1 and not script.agent_calls
    assert len(await events(channel)) == 1


@pytest.mark.asyncio
async def test_proactive_event_opt_in_and_durable_due_job(runtime):
    from jarvis.personal.proactive import configure_subscription, observe
    from jarvis.personal.service import personal_service

    assert not await observe("calendar.changed", "evt-1", 1, 1, "Meeting moved")
    await configure_subscription(OWNER, "calendar.changed", True)
    assert await observe("calendar.changed", "evt-1", 1, 1, "Meeting moved")
    assert not await observe("calendar.changed", "evt-1", 1, 1, "Duplicate")
    assert len(await personal_service.process_due_jobs(now=datetime.now(UTC))) == 1
    assert await personal_service.process_due_jobs(now=datetime.now(UTC)) == []
    async with transport() as client:
        result = await client.get("/api/personal/notifications")
        notifications = result.json()["notifications"]
    assert len(notifications) == 1 and "Meeting moved" in notifications[0]["content"]
