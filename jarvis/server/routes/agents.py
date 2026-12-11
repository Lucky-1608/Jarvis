"""
Jarvis OS — Multi-Agent Studio & Registry API Routes.

- GET  /api/agents              — All registered agents + spawned sub-agents (URL-safe IDs)
- GET  /api/agents/definitions  — Standardized AgentDefinition schemas
- GET  /api/agents/roles        — Complete 48-logical-role mapping directory
- GET  /api/agents/handoffs     — Persisted agent-to-agent handoffs & artifacts
- GET  /api/agents/stats        — Real agent counts
- POST /api/agents/spawn        — Registry-aware bounded sub-agent execution
- POST /api/agents/{id}/wake
- POST /api/agents/{id}/terminate
"""

from __future__ import annotations


from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from jarvis.server.auth import AuthPrincipal, get_current_principal
from jarvis.server.dependencies import get_brain
from jarvis.team.orchestrator import MultiAgentOrchestrator
from jarvis.team.registry import team_registry
from jarvis.team.sub_agent import make_agent_id
from jarvis.server.routes.workflows import authorized_plan

router = APIRouter()


def _get_system_agents() -> list[dict]:
    brain = get_brain()
    tool_count = brain.tools.count if getattr(brain, "tools", None) else 0

    system_agents = [
        {
            "id": "sys_orchestrator",
            "name": "Master Orchestrator",
            "type": "SystemAgent",
            "persona": "Coordinates goal decomposition, specialist delegation, reviewer loops, and verification.",
            "status": "running",
            "created_at": None,
            "task": "Coordinating multi-agent runtime",
        },
        {
            "id": "sys_planner",
            "name": "Planner",
            "type": "SystemAgent",
            "persona": "Decomposes natural-language goals into validated, editable DAG plans.",
            "status": "running",
            "created_at": None,
            "task": "Ready for goal decomposition",
        },
        {
            "id": "sys_executor",
            "name": "Executor",
            "type": "SystemAgent",
            "persona": "Executes DAG plan steps with parallel waves, policy enforcement, retries, and DB checkpoints.",
            "status": "running",
            "created_at": None,
            "task": f"Ready to execute {tool_count} registered tools",
        },
        {
            "id": "sys_policy",
            "name": "Policy Enforcement Service",
            "type": "SystemAgent",
            "persona": "Deterministically classifies risk, enforces durable approvals, and prevents prompt-injection escalation.",
            "status": "running",
            "created_at": None,
            "task": "Guarding all protected tool calls",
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
                    "status": "idle",
                    "created_at": None,
                    "task": "Available in registry",
                }
            )
    return system_agents


class SpawnAgentRequest(BaseModel):
    name: str = "Research Agent"
    persona: str = ""
    task: str = ""


@router.get("/agents/definitions")
async def list_agent_definitions(principal: AuthPrincipal = Depends(get_current_principal)):
    defs = team_registry.list_definitions()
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
async def resolve_logical_role(role_ref: str, principal: AuthPrincipal = Depends(get_current_principal)):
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


@router.post("/agents/spawn")
async def spawn_agent(
    req: SpawnAgentRequest,
    request: Request,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    if not req.task.strip():
        raise HTTPException(422, "Provide a goal for JARVIS")
    result = await get_brain().process(
        req.task, principal=principal, correlation_id=request.state.correlation_id,
    )
    return {"success": not result.plan or result.plan["status"] == "completed",
            "result": result.content, "plan": result.plan, "tool_calls": result.tool_results}


@router.get("/agents")
async def list_agents(principal: AuthPrincipal = Depends(get_current_principal)):
    all_agents = _get_system_agents()
    return {"count": len(all_agents), "agents": all_agents}


@router.get("/agents/stats")
async def agent_stats(principal: AuthPrincipal = Depends(get_current_principal)):
    all_agents = _get_system_agents()
    return {
        "total": len(all_agents),
        "running": sum(1 for a in all_agents if a.get("status") == "running"),
        "completed": sum(1 for a in all_agents if a.get("status") == "completed"),
        "idle": sum(1 for a in all_agents if a.get("status") == "idle"),
        "logical_roles_mapped": len(team_registry.list_logical_roles()),
    }
