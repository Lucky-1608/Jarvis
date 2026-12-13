"""
Jarvis OS — Autonomous Execution Plans, Workflows & Multi-Agent Collaboration API.

Preserves `/api/workflows*` backward compatibility and adds durable DB-backed
`/api/plans*` endpoints (create, list, inspect, edit steps, execute, resume,
cancel, rerun, and multi-agent collaborate).
"""

from __future__ import annotations

import secrets
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictInt
from sqlalchemy import select

from jarvis.database import core
from jarvis.database.models import AgentHandoffRecord, ToolCallRecord, WorkflowEvent
from jarvis.memory.memory_manager import MemoryType
from jarvis.planner.planner import (
    MAX_PLAN_STEPS,
    ExecutionPlan,
    PlanStep,
    list_plans,
    load_plan,
    save_plan,
)
from jarvis.security.approvals import approval_service
from jarvis.server.auth import AuthPrincipal, get_current_principal, workspace_owner
from jarvis.server.dependencies import get_brain
from jarvis.server.routes.trust import authorize_decision
from jarvis.team.registry import team_registry
from jarvis.team.runtime import WorkflowBusy, owned_by

router = APIRouter()


class CreatePlanRequest(BaseModel):
    goal: str = Field(..., min_length=3, max_length=2000)
    auto_execute: bool = Field(default=False)


class ToolPlanStep(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: StrictInt = Field(ge=0, le=2**31 - 1)
    description: str = Field(min_length=1, max_length=500)
    tool_name: str = Field(min_length=1, max_length=120)
    tool_params: dict[str, Any] = Field(default_factory=dict)
    depends_on: list[StrictInt] = Field(default_factory=list, max_length=MAX_PLAN_STEPS)


class ToolPlanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    goal: str = Field(min_length=3, max_length=2000)
    steps: list[ToolPlanStep] = Field(min_length=1, max_length=MAX_PLAN_STEPS)


class EditPlanStepItem(BaseModel):
    id: int
    description: str
    agent_id: str = "master_orchestrator"
    tool_name: str | None = None
    tool_params: dict[str, Any] = Field(default_factory=dict)
    depends_on: list[int] = Field(default_factory=list)
    expected_output: str = ""
    timeout_s: float = 60.0
    max_retries: int = 1


class EditPlanRequest(BaseModel):
    goal: str | None = None
    reasoning: str | None = None
    steps: list[EditPlanStepItem]


class ExecutePlanRequest(BaseModel):
    approval_map: dict[int, str] = Field(default_factory=dict)


class CollaborateRequest(BaseModel):
    arithmetic_tests: str | None = Field(default=None, min_length=1, max_length=2048)
    goal: str = Field(..., min_length=3, max_length=2000)
    specialist: str = Field(default="Research Agent")
    context: str = Field(default="", max_length=8000)
    max_review_turns: int = Field(default=2, ge=1, le=5)


async def authorized_plan(plan_id: str, principal: AuthPrincipal) -> ExecutionPlan:
    plan = await load_plan(plan_id)
    if plan is None or not owned_by(plan, principal):
        raise HTTPException(404, "Workflow not found")
    if plan.metadata.get("explicit_tools"):
        await workspace_owner(principal)
    return plan


@router.post("/plans")
async def create_plan(
    body: CreatePlanRequest,
    request: Request,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    brain = get_brain()
    plan = await brain._planner.create_plan(
        body.goal,
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        correlation_id=request.state.correlation_id,
        metadata={"runtime": True, "channel": "web"},
        allowed_tools={tool.name for tool in brain.tools.list_all()},
    )
    await brain._orchestrator.event(plan, "planner.plan_created", "plan:1", steps=len(plan.steps))
    if body.auto_execute:
        return (await brain.execute_workflow(plan, principal)).plan
    return plan.to_dict()


@router.post("/plans/tools", dependencies=[Depends(workspace_owner)])
async def create_tool_plan(
    body: ToolPlanRequest,
    request: Request,
    principal: AuthPrincipal = Depends(get_current_principal),
) -> dict[str, Any]:
    """Save an owner-authored DAG without dispatching tools or asking a model."""
    brain = get_brain()
    plan = ExecutionPlan(
        goal=body.goal,
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        correlation_id=request.state.correlation_id,
        metadata={"runtime": True, "channel": "web", "explicit_tools": True},
    )
    for item in body.steps:
        tool = brain.tools.get(item.tool_name)
        if tool is None:
            raise HTTPException(422, "Unknown or disabled tool")
        try:
            params = tool.metadata.validate_params(item.tool_params)
        except (ValueError, TypeError, OverflowError) as exc:
            raise HTTPException(422, f"Invalid arguments at step {item.id}") from exc
        plan.steps.append(
            PlanStep(item.id, item.description, tool.name, params, depends_on=item.depends_on)
        )
    try:
        plan.validate_dag()
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    brain._planner._annotate_risks(plan)
    await save_plan(plan)
    await brain._orchestrator.event(plan, "planner.plan_created", "plan:1", steps=len(plan.steps))
    return plan.to_dict()


@router.get("/plans")
async def get_plans(limit: int = 50, principal: AuthPrincipal = Depends(get_current_principal)):
    items = await list_plans(
        user_id=principal.user_id, organization_id=principal.organization_id, limit=limit
    )
    return {"count": len(items), "plans": items}


@router.get("/plans/{plan_id}")
async def get_plan(plan_id: str, principal: AuthPrincipal = Depends(get_current_principal)):
    return (await authorized_plan(plan_id, principal)).to_dict()


@router.put("/plans/{plan_id}")
async def edit_plan(
    plan_id: str,
    body: EditPlanRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    brain = get_brain()
    plan = await authorized_plan(plan_id, principal)
    token = None
    try:
        token = await brain._orchestrator.claim(plan)
        plan = await authorized_plan(plan_id, principal)
        if plan.status != "pending" or any(s.attempts or s.approval_id for s in plan.steps):
            raise HTTPException(409, "Only a pending, unstarted plan can be edited")
        if plan.metadata.get("explicit_tools"):
            await workspace_owner(principal)
            if any(not s.tool_name or s.agent_id != "master_orchestrator" for s in body.steps):
                raise HTTPException(422, "Tool plans require registered tools only")
            for item in body.steps:
                tool = brain.tools.get(item.tool_name)
                if tool is None:
                    raise HTTPException(422, "Unknown or disabled tool")
                item.tool_params = tool.metadata.validate_params(item.tool_params)
        plan.steps = [
            PlanStep(
                s.id,
                s.description,
                s.tool_name,
                s.tool_params,
                depends_on=s.depends_on,
                agent_id=s.agent_id,
                expected_output=s.expected_output,
            )
            for s in body.steps
        ]
        if not 1 <= len(plan.steps) <= MAX_PLAN_STEPS:
            raise ValueError("Workflow size exceeds its execution budget")
        for step in plan.steps:
            if step.tool_name and step.tool_name not in brain.tools:
                raise ValueError(f"Unknown tool {step.tool_name}")
            if (
                not step.tool_name
                and step.agent_id != "master_orchestrator"
                and not team_registry.get_agent(step.agent_id)
            ):
                raise ValueError(f"Unknown capability {step.agent_id}")
        plan.goal = body.goal or plan.goal
        if body.reasoning is not None:
            plan.reasoning = body.reasoning
        plan.version += 1
        plan.validate_dag()
        brain._planner._annotate_risks(plan)
        await save_plan(plan)
        await brain._orchestrator.event(
            plan, "workflow.replanned", f"edit:{plan.version}", version=plan.version
        )
        return plan.to_dict()
    except WorkflowBusy as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    finally:
        if token is not None:
            await brain._orchestrator.release(plan, token)


@router.post("/plans/{plan_id}/execute")
@router.post("/plans/{plan_id}/resume")
async def execute_plan_route(
    plan_id: str,
    body: ExecutePlanRequest | None = None,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    plan = await authorized_plan(plan_id, principal)
    # The gateway consumes only the approval attached to the saved task.
    if body and any(
        (step := plan.step_by_id(step_id)) is None or step.approval_id != approval
        for step_id, approval in body.approval_map.items()
    ):
        raise HTTPException(409, "Approval does not match the saved workflow task")
    try:
        return (await get_brain().execute_workflow(plan, principal, resume=True)).plan
    except WorkflowBusy as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/plans/{plan_id}/pause")
async def pause_plan_route(plan_id: str, principal: AuthPrincipal = Depends(get_current_principal)):
    plan = await authorized_plan(plan_id, principal)
    paused = await get_brain()._orchestrator.pause(plan)
    return paused.to_dict()


@router.post("/workflows/{plan_id}/cancel")
@router.post("/plans/{plan_id}/cancel")
async def cancel_plan_route(
    plan_id: str, principal: AuthPrincipal = Depends(get_current_principal)
):
    plan = await authorized_plan(plan_id, principal)
    brain = get_brain()
    await brain._orchestrator.cancel(plan)
    try:
        return (await brain.execute_workflow(plan, principal)).plan
    except WorkflowBusy:
        return {**plan.to_dict(), "status": "cancelling"}


@router.post("/plans/{plan_id}/rerun")
async def rerun_plan_route(plan_id: str, principal: AuthPrincipal = Depends(get_current_principal)):
    original = await authorized_plan(plan_id, principal)
    brain = get_brain()
    plan = ExecutionPlan(
        goal=original.goal,
        reasoning=original.reasoning,
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        correlation_id=secrets.token_hex(12),
        metadata={
            "runtime": True,
            "channel": original.metadata.get("channel", "web"),
            "explicit_tools": original.metadata.get("explicit_tools", False),
        },
        steps=[
            PlanStep(
                s.id,
                s.description,
                s.tool_name,
                s.tool_params,
                depends_on=s.depends_on,
                agent_id=s.agent_id,
                expected_output=s.expected_output,
            )
            for s in original.steps
        ],
    )
    brain._planner._annotate_risks(plan)
    await save_plan(plan)
    return (await brain.execute_workflow(plan, principal)).plan


@router.post("/plans/collaborate")
async def collaborate_route(
    body: CollaborateRequest,
    request: Request,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    specialist = team_registry.get_agent(body.specialist)
    if not specialist or specialist.name == "Reviewer Agent" or not body.goal.strip():
        raise HTTPException(422, "Choose a worker separate from the reviewer and provide a goal")
    extra = {}
    if body.arithmetic_tests:
        from jarvis.engineering.arithmetic import examples

        if specialist.name != "Coding Agent":
            raise HTTPException(422, "Arithmetic examples require the Coding Agent")
        try:
            examples(body.arithmetic_tests)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        extra["arithmetic_tests"] = body.arithmetic_tests
    result = await get_brain().run_specialist(
        (body.goal + "\n" + body.context).strip(),
        body.specialist,
        principal,
        request.state.correlation_id,
        review=True,
        max_review_turns=body.max_review_turns,
        **extra,
    )
    return {
        "final_output": result.content,
        "status": (result.plan or {}).get("status", "completed"),
        "plan_id": (result.plan or {}).get("id"),
        "plan": result.plan,
    }


@router.get("/workflows")
async def list_workflows(principal: AuthPrincipal = Depends(get_current_principal)):
    data = await get_plans(principal=principal)
    return {"count": data["count"], "workflows": data["plans"]}


@router.get("/workflows/stats")
async def workflow_stats(principal: AuthPrincipal = Depends(get_current_principal)):
    data = await list_workflows(principal)
    plans = data["workflows"]
    return {
        "total": len(plans),
        **{
            status: sum(p["status"] == status for p in plans)
            for status in ("completed", "running", "awaiting_approval", "failed")
        },
    }


@router.post("/workflows/{plan_id}/approve")
async def approve_workflow(plan_id: str, principal: AuthPrincipal = Depends(get_current_principal)):
    plan = await authorized_plan(plan_id, principal)
    pending = [
        s.approval_id for s in plan.steps if s.status.value == "awaiting_approval" and s.approval_id
    ]
    if len(pending) != 1:
        raise HTTPException(409, "Select the specific action to approve")
    await authorize_decision(pending[0], principal)
    try:
        await approval_service.decide(
            pending[0], decider_user_id=principal.user_id, decider_role=principal.role, approve=True
        )
    except (ValueError, PermissionError) as exc:
        raise HTTPException(409, str(exc)) from exc
    return await execute_plan_route(plan_id, principal=principal)


@router.get("/plans/{plan_id}/trace")
async def workflow_trace(
    plan_id: str, after: int = 0, principal: AuthPrincipal = Depends(get_current_principal)
):
    plan = await authorized_plan(plan_id, principal)
    async with core.AsyncSessionLocal() as db:
        events = (
            await db.scalars(
                select(WorkflowEvent)
                .where(
                    WorkflowEvent.workflow_id == plan_id,
                    WorkflowEvent.id > after,
                )
                .order_by(WorkflowEvent.id)
                .limit(180)
            )
        ).all()
        handoffs = (
            await db.scalars(
                select(AgentHandoffRecord)
                .where(
                    AgentHandoffRecord.plan_id == plan_id,
                )
                .order_by(AgentHandoffRecord.created_at)
                .limit(90)
            )
        ).all()
        calls = (
            await db.scalars(
                select(ToolCallRecord)
                .where(ToolCallRecord.plan_id == plan_id)
                .order_by(ToolCallRecord.created_at)
                .limit(200)
            )
        ).all()
    return {
        "plan": plan.to_dict(),
        "events": [{"id": e.id, "type": e.type, "data": e.payload} for e in events],
        "artifacts": [{"id": h.id, "status": h.status, **h.artifact} for h in handoffs],
        "tool_calls": [
            {
                "id": call.id,
                "tool": call.tool_name,
                "task_id": call.step_id,
                "status": call.status,
                "parameters": call.redacted_args,
                "result": call.output_summary,
                "error": call.error,
            }
            for call in calls
        ],
    }


@router.post("/plans/{plan_id}/artifacts/{artifact_id}/remember")
async def remember_artifact(
    plan_id: str,
    artifact_id: str,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    plan = await authorized_plan(plan_id, principal)
    async with core.AsyncSessionLocal() as db:
        artifact = await db.get(AgentHandoffRecord, artifact_id)
    if not artifact or artifact.plan_id != plan_id or artifact.status != "completed":
        raise HTTPException(404, "Completed artifact not found")
    output = (artifact.artifact.get("output") or {}).get("content")
    if not output:
        raise HTTPException(422, "Artifact has no text to remember")
    brain = get_brain()
    try:
        ids = await brain.memory.store(
            output[:4000],
            memory_type=MemoryType.SEMANTIC,
            user_id=principal.user_id,
            organization_id=principal.organization_id,
            metadata={
                "workflow_id": plan_id,
                "artifact_id": artifact_id,
                "confirmed_by": principal.user_id,
                "source_agent": artifact.from_agent,
            },
            source_trust="user_confirmed_artifact",
            chunk=False,
        )
    except PermissionError as exc:
        raise HTTPException(422, str(exc)) from exc
    if ids:
        await brain._orchestrator.event(
            plan, "memory.updated", f"memory:{artifact_id}", memory_ids=ids
        )
    return {"memory_ids": ids}
