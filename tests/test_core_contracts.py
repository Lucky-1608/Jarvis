"""Codex regression checks for the shared graph and specialist boundary."""

import asyncio
import json
from typing import Any

import pytest
from test_unified_intelligence import OWNER, ProbeTool, inspect, message, transport
from test_unified_intelligence import runtime as shared_runtime

from jarvis.planner.planner import ExecutionPlan, PlanStep, load_plan, save_plan
from jarvis.team.registry import TeamRegistry, team_registry
from jarvis.team.sub_agent import SubAgent
from jarvis.tools.base import ToolResult
from jarvis.tools.builtin.domain_workflow_tools import get_domain_workflow_tools

runtime = shared_runtime


def test_all_definitions_have_contract_and_no_collisions() -> None:
    definitions = team_registry.list_definitions()
    assert len({a["agent_id"] for a in definitions}) == len(definitions)
    assert len(team_registry.list_logical_roles()) == 57
    for item in definitions:
        assert item["history_url"] and item["verification_strategy"]
        assert item["supports_cancellation"] and item["retry_policy"]["max_retries"] <= 1
        assert item["responsibility"] and item["capabilities"]
        assert "system_instructions" not in item
    registry = TeamRegistry()

    class First(SubAgent):
        name = "Test / Role"

    class Second(SubAgent):
        name = "Test Role"

    class Bad(SubAgent):
        name = "Unbounded"
        timeout_s = float("inf")

    registry.register(First)
    with pytest.raises(ValueError):
        registry.register(Second)
    with pytest.raises(ValueError):
        registry.register(Bad)


async def test_named_dispatch_domain_tool_and_history(runtime: Any) -> None:
    brain, script, _ = runtime
    for tool in get_domain_workflow_tools():
        assert type(brain.tools.get(tool.name)) is type(tool)
    name = "Data Science Agent"

    async def analyze(messages: list[Any]) -> Any:
        if messages[-1].role == "tool":
            assert '"mean": 3' in messages[-1].content
            return message("Computed mean 3")
        return message(tool="analyze_dataset", args={"input": {"values": [1, 2, 3, 4, 5]}})

    script.workers[name] = analyze
    async with transport() as client:
        assert (await client.get("/api/agents/stats")).json()["running"] == 0
        assert (
            await client.post("/api/agents/spawn", json={"task": "goal", "name": "missing"})
        ).status_code == 422
        result = (
            await client.post("/api/agents/spawn", json={"task": "Analyze", "name": "A37"})
        ).json()
        assert result["success"] and script.agent_calls[0][0] == name
        trace = await inspect(client, result["plan"]["id"])
        assert any(
            c["tool"] == "analyze_dataset" and c["status"] == "success" for c in trace["tool_calls"]
        )
        assert trace["plan"]["verification"] == "unverified"
        found = (await client.get("/api/agents/definitions?capability=dataset_analysis")).json()
        agent = found["definitions"][0]
        assert agent["health"] == "completed"
        events = (await client.get(agent["history_url"])).json()["events"]
        assert [e["type"] for e in events] == ["agent.completed", "agent.started"]


async def test_failed_domain_action_and_rejected_review_cannot_complete(runtime: Any) -> None:
    _, script, _ = runtime

    async def bad(messages: list[Any]) -> Any:
        if messages[-1].role == "tool":
            return message("No result")
        return message(tool="analyze_dataset", args={"input": {"values": []}})

    async def reject(_: Any) -> Any:
        return message(
            json.dumps(
                {
                    "approved": False,
                    "score": 0.1,
                    "issues": ["missing"],
                    "summary": "Insufficient evidence",
                    "suggestions": [],
                }
            )
        )

    script.workers["Data Science Agent"] = bad
    script.workers["Reviewer Agent"] = reject
    async with transport() as client:
        denied = await client.post("/api/agents/spawn", json={"name": "A37", "task": "compute"})
        assert denied.json()["success"] is False
        res = await client.post("/api/plans/collaborate", json={"goal": "Check the data"})
        assert res.json()["status"] == "failed"
        assert res.json()["plan"]["steps"][-1]["verification_status"] == "failed_verification"
        assert res.json()["plan"]["version"] == 2
        assert sum(a[0] == "Reviewer Agent" for a in script.agent_calls) == 2


async def test_reviewer_revision_keeps_evidence_and_honors_limit(runtime: Any) -> None:
    _, script, _ = runtime
    reviews = 0

    async def critique(_: Any) -> Any:
        nonlocal reviews
        reviews += 1
        return message(
            json.dumps(
                {
                    "approved": reviews == 2,
                    "score": 0.8,
                    "issues": ["include sources"] if reviews == 1 else [],
                    "summary": "Review finished",
                    "suggestions": [],
                }
            )
        )

    script.workers["Reviewer Agent"] = critique
    async with transport() as client:
        path = "/api/plans/collaborate"
        body = {"goal": "Evaluate the repository", "max_review_turns": 2}
        assert (await client.post(path, json={**body, "specialist": "A34"})).status_code == 422
        response = (await client.post(path, json=body)).json()
        assert response["status"] == "completed" and reviews == 2
        trace = await inspect(client, response["plan_id"])
        assert trace["plan"]["version"] == 2
        assert trace["plan"]["verification"] == "unverified"
        assert any(e["type"] == "workflow.replanned" for e in trace["events"])
        assert any(e["type"] == "agent.failed" for e in trace["events"])
        requests = [
            a["protocol"]
            for a in trace["artifacts"]
            if a["protocol"]["recipient"] == "Research Agent"
        ]
        assert len(requests) == 2 and len(requests[1]["input_artifacts"]) == 2


async def test_pause_survives_wave_and_can_resume_or_cancel(runtime: Any) -> None:
    brain, _, _ = runtime
    started, release = asyncio.Event(), asyncio.Event()

    async def block() -> ToolResult:
        started.set()
        await release.wait()
        return ToolResult(success=True, output={"value": 1})

    first, second = ProbeTool("hold", block), ProbeTool("next_read", {"ok": True})
    brain.tools.register_many([first, second])
    async with transport() as client:
        for action in ("resume", "cancel"):
            started.clear()
            release.clear()
            plan = ExecutionPlan(
                goal="Pause between waves",
                user_id=1,
                organization_id=1,
                metadata={"runtime": True},
                steps=[
                    PlanStep(0, "First", "hold"),
                    PlanStep(1, "Next", "next_read", depends_on=[0]),
                ],
            )
            await save_plan(plan)
            pending = asyncio.create_task(brain.execute_workflow(plan, OWNER))
            await asyncio.wait_for(started.wait(), 5)
            path = "/api/plans/" + plan.plan_id
            try:
                assert (await client.post(path + "/pause")).json()["status"] == "paused"
            finally:
                release.set()
            assert (await pending).plan["status"] == "paused"
            saved = await load_plan(plan.plan_id)
            assert saved is not None and saved.steps[0].status.value == "completed"
            result = (await client.post(path + "/" + action)).json()
            assert result["status"] == ("completed" if action == "resume" else "cancelled")
    assert len(first.calls) == 2 and len(second.calls) == 1


def test_invalid_graph_and_private_reasoning() -> None:
    invalid: list[list[int]] = [[0, 0], [True], [2], [1]]
    for deps in invalid:
        plan = ExecutionPlan(
            "goal", steps=[PlanStep(0, "step"), PlanStep(1, "step", depends_on=deps)]
        )
        with pytest.raises(ValueError):
            plan.validate_dag()
    assert "private" not in str(ExecutionPlan("goal", reasoning="private").to_dict())
