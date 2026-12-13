"""
Jarvis OS — Multi-Agent Delegation Tool (Repaired).

Returns proper `ToolResult` (fixing the `AttributeError` crash in `Verifier`),
respects optional `persona`, and enforces bounded delegation depth.
"""

from __future__ import annotations

import time
from typing import Any

from jarvis.router.ai_router import AIRouter
from jarvis.team.sub_agent import SubAgent
from jarvis.tools.base import RiskLevel, Tool, ToolCategory, ToolMetadata, ToolParameter, ToolResult

_agent_history: list[dict[str, Any]] = []
_MAX_DELEGATION_DEPTH = 2


def get_agent_history() -> list[dict[str, Any]]:
    return _agent_history


class DelegateTaskTool(Tool):
    """Delegate a bounded sub-task to a registered specialist sub-agent."""

    def __init__(self, router: AIRouter) -> None:
        self._router = router

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="delegate_task",
            description=(
                "Delegate a sub-task to a registered specialist agent (e.g. 'Coding Agent', "
                "'Research Agent', 'Reviewer Agent')."
            ),
            category=ToolCategory.SYSTEM,
            risk_level=RiskLevel.LOW,
            side_effects="none",
            parameters=[
                ToolParameter(
                    name="agent_name",
                    type="string",
                    description=(
                        "Name or ID of a registered agent (e.g. 'Research Agent', 'Coding Agent')."
                    ),
                    required=True,
                ),
                ToolParameter(
                    name="task",
                    type="string",
                    description="Specific task or question for the specialist agent.",
                    required=True,
                ),
                ToolParameter(
                    name="persona",
                    type="string",
                    description="Optional custom persona if agent_name is not in the registry.",
                    required=False,
                    default="",
                ),
            ],
        )

    async def execute(self, **kwargs: Any) -> ToolResult:
        depth = int(kwargs.get("_delegation_depth", 0))
        if depth >= _MAX_DELEGATION_DEPTH:
            return ToolResult(
                success=False,
                error="Maximum recursive agent delegation depth reached.",
            )

        try:
            validated = self.metadata.validate_params(kwargs)
        except ValueError as exc:
            return ToolResult(success=False, error=str(exc))

        agent_name = validated["agent_name"].strip()
        task = validated["task"].strip()
        persona = validated.get("persona") or "You are a helpful AI specialist."

        from jarvis.team.registry import team_registry

        agent_cls = team_registry.get_agent(agent_name)
        if agent_cls is not None:
            agent = agent_cls(router=self._router)
        else:
            agent = SubAgent(
                name=agent_name or "DelegatedExpert", persona=persona, router=self._router
            )

        agent_entry: dict[str, Any] = {
            "id": f"agent_{int(time.time())}_{len(_agent_history)}",
            "agent_id": agent.agent_id,
            "name": agent.name,
            "type": "SubAgent",
            "persona": agent.persona[:200],
            "status": "running",
            "created_at": time.time(),
            "task": task[:200],
        }
        _agent_history.insert(0, agent_entry)
        if len(_agent_history) > 200:
            del _agent_history[200:]

        exec_res = await agent.execute_structured(task)
        agent_entry["status"] = exec_res.status
        agent_entry["completed_at"] = time.time()

        if exec_res.status == "failed":
            return ToolResult(
                success=False,
                error=exec_res.error or f"Agent '{agent.name}' failed",
                output={"agent": agent.name, "tool_calls": exec_res.tool_calls_executed},
            )

        return ToolResult(
            success=True,
            output={
                "agent_id": exec_res.agent_id,
                "agent": exec_res.agent_name,
                "status": exec_res.status,
                "content": exec_res.content,
                "iterations": exec_res.iterations,
                "tool_calls": exec_res.tool_calls_executed,
            },
        )


def get_team_tools(router: AIRouter) -> list[Tool]:
    return [DelegateTaskTool(router)]
