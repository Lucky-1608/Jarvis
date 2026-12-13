"""Specialist discovery and owner-scoped workflow activity."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from jarvis.database import core
from jarvis.database.models import ExecutionPlanRecord, WorkflowEvent
from jarvis.server.auth import AuthPrincipal, get_current_principal
from jarvis.server.dependencies import get_brain
from jarvis.server.routes.workflows import authorized_plan
from jarvis.team.orchestrator import MultiAgentOrchestrator
from jarvis.team.registry import team_registry
from jarvis.team.sub_agent import make_agent_id

router = APIRouter()


async def _history(
    principal: AuthPrincipal,
    name: str | None = None,
    limit: int = 256,
) -> list[dict[str, Any]]:
    query = (
        select(WorkflowEvent, ExecutionPlanRecord.lease_until)
        .join(ExecutionPlanRecord, ExecutionPlanRecord.id == WorkflowEvent.workflow_id)
        .where(
            ExecutionPlanRecord.user_id == principal.user_id,
            ExecutionPlanRecord.organization_id == principal.organization_id,
            WorkflowEvent.type.in_(("agent.started", "agent.completed", "agent.failed")),
        )
    )
    if name:
        query = query.where(WorkflowEvent.payload["agent_id"].as_string() == name)
    async with core.AsyncSessionLocal() as db:
        rows = (await db.execute(query.order_by(WorkflowEvent.id.desc()).limit(limit))).all()
    history: list[dict[str, Any]] = []
    for event, lease in rows:
        status = event.type.split(".")[-1]
        if status == "started":
            status = (
                "running" if lease and lease.replace(tzinfo=UTC) > datetime.now(UTC) else "unknown"
            )
        history.append(
            {
                "event_id": event.id,
                "plan_id": event.workflow_id,
                "type": event.type,
                "name": event.payload.get("agent_id"),
                "status": status,
                "timestamp": event.created_at,
            }
        )
    return history


async def _get_system_agents(principal: AuthPrincipal) -> list[dict[str, Any]]:
    latest = {e["name"]: e for e in reversed(await _history(principal))}

    system_agents = [
        {
            "id": "sys_orchestrator",
            "name": "Master Orchestrator",
            "type": "SystemAgent",
            "persona": (
                "Coordinates goal decomposition, specialist delegation, reviewer loops, and "
                "verification."
            ),
            "status": "unknown",
            "created_at": None,
            "task": None,
        },
        {
            "id": "sys_planner",
            "name": "Planner",
            "type": "SystemAgent",
            "persona": "Decomposes natural-language goals into validated, editable DAG plans.",
            "status": "unknown",
            "created_at": None,
            "task": None,
        },
        {
            "id": "sys_executor",
            "name": "Executor",
            "type": "SystemAgent",
            "persona": (
                "Executes DAG plan steps with parallel waves, policy enforcement, retries, "
                "and DB checkpoints."
            ),
            "status": "unknown",
            "created_at": None,
            "task": None,
        },
        {
            "id": "sys_policy",
            "name": "Policy Enforcement Service",
            "type": "SystemAgent",
            "persona": (
                "Deterministically classifies risk, enforces durable approvals, and "
                "prevents prompt-injection escalation."
            ),
            "status": "unknown",
            "created_at": None,
            "task": None,
        },
    ]

    for agent_name in team_registry.list_agents():
        agent_class = team_registry.get_agent(agent_name)
        if agent_class:
            persona_preview = (
                agent_class.persona[:197] + "..."
                if len(agent_class.persona) > 200
                else agent_class.persona
            )
            system_agents.append(
                {
                    "id": make_agent_id(agent_class.name),
                    "name": agent_class.name,
                    "type": "SystemAgent",
                    "persona": persona_preview,
                    "status": latest.get(agent_name, {}).get("status", "unknown"),
                    "created_at": None,
                    "task": latest.get(agent_name, {}).get("plan_id"),
                }
            )
    return system_agents


class SpawnAgentRequest(BaseModel):
    name: str = Field(default="Research Agent", min_length=1, max_length=100)
    persona: str = Field(default="", max_length=4000)
    task: str = Field(min_length=1, max_length=12000)


@router.get("/agents/definitions")
async def list_agent_definitions(
    principal: AuthPrincipal = Depends(get_current_principal),
    capability: str | None = Query(None, min_length=1, max_length=100),
):
    defs = team_registry.list_definitions()
    if capability:
        matches = {c.name for c in team_registry.find_by_capability(capability)}
        defs = [d for d in defs if d["name"] in matches]
    latest = {e["name"]: e for e in reversed(await _history(principal))}
    for item in defs:
        item["last_execution"] = latest.get(item["name"])
        item["health"] = latest.get(item["name"], {}).get("status", "unknown")
    return {"count": len(defs), "definitions": defs}


@router.get("/agents/roles")
async def list_logical_roles(principal: AuthPrincipal = Depends(get_current_principal)):
    roles = team_registry.list_logical_roles()
    return {
        "count": len(roles),
        "historical_target_count": sum(1 for r in roles if str(r.get("code", "")).startswith("A")),
        "roles": roles,
    }


@router.get("/agents/roles/{role_ref}")
async def resolve_logical_role(
    role_ref: str, principal: AuthPrincipal = Depends(get_current_principal)
):
    entry = team_registry.resolve_role(role_ref)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"Role '{role_ref}' not found")
    return entry


@router.get("/agents/handoffs")
async def list_agent_handoffs(
    plan_id: str | None = None,
    limit: int = 50,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    if plan_id is None:
        return {"count": 0, "handoffs": []}
    await authorized_plan(plan_id, principal)
    handoffs = await MultiAgentOrchestrator.list_handoffs(plan_id=plan_id, limit=limit)
    return {"count": len(handoffs), "handoffs": handoffs}


@router.get("/agents/{agent_id}/history")
async def agent_history(
    agent_id: str,
    limit: int = Query(25, ge=1, le=100),
    principal: AuthPrincipal = Depends(get_current_principal),
):
    cls = team_registry.get_agent(agent_id)
    if not cls:
        raise HTTPException(404, "Unknown agent")
    return {
        "agent_id": make_agent_id(cls.name),
        "events": await _history(principal, cls.name, limit),
    }


@router.post("/agents/spawn")
async def spawn_agent(
    req: SpawnAgentRequest,
    request: Request,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    if not req.task.strip():
        raise HTTPException(422, "Provide a goal for JARVIS")
    cls = team_registry.get_agent(req.name)
    if not cls:
        raise HTTPException(422, "Unknown specialist")
    if "*" not in principal.scopes and set(cls.required_permissions) - set(principal.scopes):
        raise HTTPException(403, "Missing specialist permission")
    result = await get_brain().run_specialist(
        req.task,
        cls.name,
        principal,
        request.state.correlation_id,
    )
    return {
        "success": not result.plan or result.plan["status"] == "completed",
        "result": result.content,
        "provider": result.provider,
        "model": result.model,
        "plan": result.plan,
        "tool_calls": result.tool_results,
    }


@router.get("/agents")
async def list_agents(principal: AuthPrincipal = Depends(get_current_principal)):
    all_agents = await _get_system_agents(principal)
    return {"count": len(all_agents), "agents": all_agents}


@router.get("/agents/stats")
async def agent_stats(principal: AuthPrincipal = Depends(get_current_principal)):
    all_agents = await _get_system_agents(principal)
    return {
        "registered": len(team_registry.list_agents()),
        "total": len(all_agents),
        "running": sum(1 for a in all_agents if a.get("status") == "running"),
        "completed": sum(1 for a in all_agents if a.get("status") == "completed"),
        "idle": sum(1 for a in all_agents if a.get("status") == "idle"),
        "logical_roles_mapped": len(team_registry.list_logical_roles()),
    }
