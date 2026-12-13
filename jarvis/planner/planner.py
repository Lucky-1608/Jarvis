"""
Jarvis OS — Unified DAG Planning Engine & Durable Plan Persistence.

Converts high-level natural-language goals into editable, validated DAG plans
persisted in `plans` and `plan_steps`. Supports:
- Directed acyclic graph (DAG) validation (cycle & missing-dep detection)
- Ready-step wave computation for parallel execution of independent steps
- Automatic replanning on step failure
- User-editable steps and plan rerun
"""

from __future__ import annotations

import json
import secrets
from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum, StrEnum
from typing import Any

import structlog
from sqlalchemy import delete, desc, select

from jarvis.database import core as db_core
from jarvis.database.models import ExecutionPlanRecord, ExecutionStepRecord
from jarvis.events.bus import Event, EventTypes, get_event_bus
from jarvis.providers.base import ContextWindowError, Message
from jarvis.router.ai_router import AIRouter
from jarvis.security.prompt_guard import wrap_untrusted_content
from jarvis.tools.registry import ToolRegistry

logger = structlog.get_logger(__name__)


class StepStatus(StrEnum):
    __str__ = Enum.__str__
    PENDING = "pending"
    RUNNING = "running"
    AWAITING_APPROVAL = "awaiting_approval"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"


@dataclass
class PlanStep:
    """A single step in a DAG execution plan."""

    id: int
    description: str
    tool_name: str | None = None
    tool_params: dict[str, Any] = field(default_factory=dict)
    tool_call_id: str | None = None
    depends_on: list[int] = field(default_factory=list)
    status: StepStatus = StepStatus.PENDING
    result: Any = None
    error: str | None = None
    agent_id: str = "master_orchestrator"
    expected_output: str = ""
    risk_level: str = "low"
    timeout_s: float = 60.0
    max_retries: int = 1
    attempts: int = 0
    idempotency_key: str | None = None
    verification_status: str = "unverified"
    approval_id: str | None = None
    evidence_id: str | None = None


@dataclass
class ExecutionPlan:
    """A structured, editable, checkpointable DAG execution plan."""

    goal: str
    steps: list[PlanStep] = field(default_factory=list)
    requires_confirmation: bool = False
    reasoning: str = ""
    plan_id: str = field(default_factory=lambda: f"plan_{secrets.token_hex(6)}")
    goal_id: str | None = None
    user_id: int | None = None
    organization_id: int | None = None
    correlation_id: str | None = None
    version: int = 1
    status: str = "pending"
    summary: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def step_by_id(self, step_id: int) -> PlanStep | None:
        for s in self.steps:
            if s.id == step_id:
                return s
        return None

    def validate_dag(self) -> list[int]:
        """Validate step IDs, dependencies, and acyclicity; return topological order."""
        id_map = {s.id: s for s in self.steps}
        if len(id_map) != len(self.steps):
            raise ValueError("Execution plan contains duplicate step IDs")

        indegree: dict[int, int] = {s.id: 0 for s in self.steps}
        adj: dict[int, list[int]] = {s.id: [] for s in self.steps}

        for s in self.steps:
            if type(s.id) is not int or s.id < 0 or any(type(d) is not int for d in s.depends_on):
                raise ValueError("Step IDs and dependencies must be non-negative integers")
            if len(set(s.depends_on)) != len(s.depends_on):
                raise ValueError("Duplicate dependency")
            for dep in s.depends_on:
                if dep not in id_map:
                    raise ValueError(f"Step {s.id} depends on unknown step {dep}")
                if dep == s.id:
                    raise ValueError(f"Step {s.id} cannot depend on itself")
                adj[dep].append(s.id)
                indegree[s.id] += 1

        queue = deque(sid for sid, deg in indegree.items() if deg == 0)
        order: list[int] = []
        while queue:
            cur = queue.popleft()
            order.append(cur)
            for nxt in adj[cur]:
                indegree[nxt] -= 1
                if indegree[nxt] == 0:
                    queue.append(nxt)

        if len(order) != len(self.steps):
            raise ValueError("Execution plan dependency graph contains a cycle")
        return order

    def propagate_blocked_dependencies(self) -> None:
        """Mark pending steps whose upstream dependency failed/cancelled/skipped as SKIPPED."""
        id_map = {s.id: s for s in self.steps}
        changed = True
        while changed:
            changed = False
            for step in self.steps:
                if step.status != StepStatus.PENDING:
                    continue
                for dep_id in step.depends_on:
                    dep = id_map.get(dep_id)
                    if dep and dep.status in (
                        StepStatus.FAILED,
                        StepStatus.CANCELLED,
                        StepStatus.SKIPPED,
                    ):
                        step.status = StepStatus.SKIPPED
                        step.error = (
                            f"Skipped because dependency step {dep_id} ended in "
                            f"'{dep.status.value}'"
                        )
                        changed = True
                        break

    @property
    def is_complete(self) -> bool:
        return (
            not self.has_failures
            and not self.has_cancelled
            and not self.has_awaiting_approval
            and all(s.status in (StepStatus.COMPLETED, StepStatus.SKIPPED) for s in self.steps)
        )

    @property
    def has_failures(self) -> bool:
        return any(s.status == StepStatus.FAILED for s in self.steps)

    @property
    def has_cancelled(self) -> bool:
        return any(s.status == StepStatus.CANCELLED for s in self.steps)

    @property
    def has_awaiting_approval(self) -> bool:
        return any(s.status == StepStatus.AWAITING_APPROVAL for s in self.steps)

    @property
    def ready_steps(self) -> list[PlanStep]:
        """Return all pending steps whose dependencies are all COMPLETED."""
        self.propagate_blocked_dependencies()
        id_map = {s.id: s for s in self.steps}
        ready: list[PlanStep] = []
        for step in self.steps:
            if step.status != StepStatus.PENDING:
                continue
            deps_met = all(
                (dep := id_map.get(d)) is not None and dep.status == StepStatus.COMPLETED
                for d in step.depends_on
            )
            if deps_met:
                ready.append(step)
        return ready

    @property
    def next_step(self) -> PlanStep | None:
        ready = self.ready_steps
        return ready[0] if ready else None

    def compute_status(self) -> str:
        if self.has_cancelled or self.metadata.get("cancelled"):
            return "cancelled"
        if self.metadata.get("paused"):
            return "paused"
        if self.has_awaiting_approval:
            return "awaiting_approval"
        if self.has_failures:
            return "failed"
        if any(s.status == StepStatus.RUNNING for s in self.steps):
            return "running"
        if self.steps and all(
            s.status in (StepStatus.COMPLETED, StepStatus.SKIPPED) for s in self.steps
        ):
            return "completed"
        return "pending"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.plan_id,
            "plan_id": self.plan_id,
            "goal": self.goal,
            "goal_id": self.goal_id,
            # Preserve the compatibility key without disclosing provider deliberation.
            "reasoning": f"{len(self.steps)} planned steps",
            "verification": self.metadata.get("verification", "unverified"),
            "requires_confirmation": self.requires_confirmation,
            "status": self.status,
            "version": self.version,
            "summary": self.summary,
            "response": self.metadata.get("response"),
            "steps": [
                {
                    "id": s.id,
                    "description": s.description,
                    "agent_id": s.agent_id,
                    "tool": s.tool_name,
                    "tool_name": s.tool_name,
                    "params": s.tool_params,
                    "depends_on": s.depends_on,
                    "expected_output": s.expected_output,
                    "risk_level": s.risk_level,
                    "timeout_s": s.timeout_s,
                    "max_retries": s.max_retries,
                    "attempts": s.attempts,
                    "status": s.status.value,
                    "result": s.result,
                    "error": s.error,
                    "verification_status": s.verification_status,
                    "approval_id": s.approval_id,
                    "evidence_id": s.evidence_id,
                }
                for s in self.steps
            ],
        }


# ---------------------------------------------------------------------------
# Durable Plan Store Helpers
# ---------------------------------------------------------------------------
async def save_plan(plan: ExecutionPlan) -> None:
    """Persist or update an ExecutionPlan and all its steps as a durable checkpoint."""
    plan.status = plan.compute_status()
    async with db_core.AsyncSessionLocal() as db:
        existing = await db.get(ExecutionPlanRecord, plan.plan_id)
        if existing is None:
            rec = ExecutionPlanRecord(
                id=plan.plan_id,
                goal_id=plan.goal_id,
                user_id=plan.user_id,
                organization_id=plan.organization_id,
                correlation_id=plan.correlation_id,
                goal_text=plan.goal,
                reasoning=plan.reasoning,
                status=plan.status,
                requires_confirmation=plan.requires_confirmation,
                summary=plan.summary,
                version=plan.version,
                metadata_=plan.metadata,
            )
            db.add(rec)
        else:
            if (existing.user_id, existing.organization_id) != (plan.user_id, plan.organization_id):
                raise PermissionError("Cannot overwrite a different actor's plan")
            if existing.status == "paused" and plan.status not in (
                "cancelled",
                "completed",
                "failed",
            ):
                plan.metadata["paused"] = True
                plan.status = "paused"
            existing.goal_text = plan.goal
            existing.reasoning = plan.reasoning
            existing.status = plan.status
            existing.requires_confirmation = plan.requires_confirmation
            existing.summary = plan.summary
            existing.version = plan.version
            existing.metadata_ = plan.metadata
            existing.updated_at = datetime.now(UTC)
            await db.execute(
                delete(ExecutionStepRecord).where(ExecutionStepRecord.plan_id == plan.plan_id)
            )

        for s in plan.steps:
            db.add(
                ExecutionStepRecord(
                    id=f"{plan.plan_id}_s{s.id}",
                    plan_id=plan.plan_id,
                    step_order=s.id,
                    description=s.description,
                    agent_id=s.agent_id,
                    tool_name=s.tool_name,
                    tool_params=s.tool_params,
                    dependencies=s.depends_on,
                    expected_output=s.expected_output,
                    risk_level=s.risk_level,
                    status=s.status.value,
                    timeout_s=int(s.timeout_s),
                    max_retries=s.max_retries,
                    attempts=s.attempts,
                    idempotency_key=s.idempotency_key or f"{plan.plan_id}:s{s.id}:v{plan.version}",
                    result={
                        "output": s.result,
                        "approval_id": s.approval_id,
                        "evidence_id": s.evidence_id,
                    }
                    if (s.result is not None or s.approval_id or s.evidence_id)
                    else None,
                    error=s.error,
                    verification_status=s.verification_status,
                )
            )
        await db.commit()


async def load_plan(plan_id: str) -> ExecutionPlan | None:
    """Rehydrate a persisted ExecutionPlan from the database (crash recovery)."""
    async with db_core.AsyncSessionLocal() as db:
        rec = await db.get(ExecutionPlanRecord, plan_id)
        if rec is None:
            return None
        res = await db.execute(
            select(ExecutionStepRecord)
            .where(ExecutionStepRecord.plan_id == plan_id)
            .order_by(ExecutionStepRecord.step_order.asc())
        )

        step_rows = res.scalars().all()
        steps: list[PlanStep] = []
        for row in step_rows:
            stored_res = row.result if isinstance(row.result, dict) else {}
            steps.append(
                PlanStep(
                    id=row.step_order,
                    description=row.description,
                    tool_name=row.tool_name,
                    tool_params=dict(row.tool_params or {}),
                    depends_on=list(row.dependencies or []),
                    status=StepStatus(row.status),
                    result=stored_res.get("output", row.result),
                    error=row.error,
                    agent_id=row.agent_id or "master_orchestrator",
                    expected_output=row.expected_output or "",
                    risk_level=row.risk_level or "low",
                    timeout_s=float(row.timeout_s or 60),
                    max_retries=int(row.max_retries if row.max_retries is not None else 1),
                    attempts=int(row.attempts or 0),
                    idempotency_key=row.idempotency_key,
                    verification_status=row.verification_status or "unverified",
                    approval_id=stored_res.get("approval_id"),
                    evidence_id=stored_res.get("evidence_id"),
                )
            )
        return ExecutionPlan(
            plan_id=rec.id,
            goal=rec.goal_text,
            goal_id=rec.goal_id,
            user_id=rec.user_id,
            organization_id=rec.organization_id,
            correlation_id=rec.correlation_id,
            reasoning=rec.reasoning or "",
            requires_confirmation=bool(rec.requires_confirmation),
            status=rec.status,
            version=rec.version,
            summary=rec.summary or "",
            metadata={
                **dict(rec.metadata_ or {}),
                **({"paused": True} if rec.status == "paused" else {}),
            },
            steps=steps,
        )


async def checkpoint_step(plan_id: str, step: PlanStep) -> None:
    """Save one finished task while its independent peers are still executing."""
    async with db_core.AsyncSessionLocal() as db:
        record = await db.get(ExecutionStepRecord, f"{plan_id}_s{step.id}")
        if record is None:
            raise KeyError(f"Missing saved task {plan_id}/{step.id}")
        record.status = step.status.value
        record.attempts = step.attempts
        record.risk_level = step.risk_level
        record.tool_params = step.tool_params
        record.result = {
            "output": step.result,
            "approval_id": step.approval_id,
            "evidence_id": step.evidence_id,
        }
        record.error = step.error
        record.verification_status = step.verification_status
        await db.commit()


async def list_plans(
    *,
    user_id: int | None = None,
    organization_id: int | None = None,
    is_admin: bool = False,
    limit: int = 50,
) -> list[dict[str, Any]]:
    async with db_core.AsyncSessionLocal() as db:
        stmt = (
            select(ExecutionPlanRecord)
            .order_by(desc(ExecutionPlanRecord.created_at))
            .limit(min(200, max(1, limit)))
        )
        if not is_admin and user_id is not None:
            stmt = stmt.where(
                ExecutionPlanRecord.user_id == user_id,
                ExecutionPlanRecord.organization_id == organization_id,
            )
        res = await db.execute(stmt)
        recs = res.scalars().all()
        plans_out = []
        for rec in recs:
            loaded = await load_plan(rec.id)
            if loaded:
                d = loaded.to_dict()
                d["created_at"] = rec.created_at.isoformat() if rec.created_at else None
                d["timestamp"] = rec.created_at.timestamp() if rec.created_at else None
                plans_out.append(d)
        return plans_out


# ---------------------------------------------------------------------------
# Planner
# ---------------------------------------------------------------------------
MAX_PLAN_STEPS = 8

PLANNING_PROMPT = (
    "You plan work internally for JARVIS. The user receives one answer "
    "from JARVIS.\n"
    "Decompose the user's goal into a minimal, dependency-ordered Directed "
    "Acyclic Graph (DAG) of executable steps.\n"
    "Use at most eight steps. Assign independent work in parallel. Assign "
    "a Reviewer Agent when the goal calls\n"
    "for independent review or a consequential technical proposal. Use "
    "explicit tool steps for actions that\n"
    "change external state. Only use arguments you have evidence for. To "
    "reference a completed tool result\n"
    'from an explicit dependency, set an argument to {{"$step": 0, '
    '"$path": ["key"]}}. If the needed value is\n'
    "unknown, have the specialist return a proposal identifying what "
    "information is needed.\n"
    "Available specialists (use a name or ID exactly as listed):\n"
    "{agents}\n"
    "Output ONLY valid JSON matching this schema:\n"
    "{{\n"
    '  "reasoning": "Concise plan summary",\n'
    '  "steps": [\n'
    "    {{\n"
    '      "id": 0,\n'
    '      "description": "Clear action description",\n'
    '      "agent_id": "registered agent name or master_orchestrator",\n'
    '      "tool": "registered_tool_name_or_null",\n'
    '      "params": {{}},\n'
    '      "depends_on": [],\n'
    '      "expected_output": "What this step produces"\n'
    "    }}\n"
    "  ]\n"
    "}}\n"
    "\n"
    "Available Tools:\n"
    "{tools_description}\n"
)


class Planner:
    """DAG Goal Planner producing editable, persisted execution plans."""

    def __init__(self, router: AIRouter, tool_registry: ToolRegistry) -> None:
        self._router = router
        self._tools = tool_registry
        self._bus = get_event_bus()

    async def create_plan(
        self,
        user_goal: str,
        *,
        user_id: int | None = None,
        organization_id: int | None = None,
        correlation_id: str | None = None,
        persist: bool = True,
        context: str = "",
        metadata: dict[str, Any] | None = None,
        allowed_tools: set[str] | None = None,
        relevant_tools: set[str] | None = None,
        plan_id: str | None = None,
    ) -> ExecutionPlan:
        """Decompose *user_goal* into a validated DAG ExecutionPlan."""
        from jarvis.team.registry import team_registry

        descriptions = {
            tool.name: (
                f"{tool.name}({', '.join(p.name for p in tool.parameters)}): {tool.description}"
            )
            for tool in self._tools.list_all()
            if allowed_tools is None or tool.name in allowed_tools
        }
        required = descriptions.keys() if relevant_tools is None else relevant_tools
        tools_desc = "\n".join(desc for name, desc in descriptions.items() if name in required)
        agents = ", ".join(team_registry.list_agents())
        prompt = PLANNING_PROMPT.format(
            tools_description=tools_desc or "(No directly matched tools)",
            agents=agents,
        )
        additional = "\n".join(desc for name, desc in descriptions.items() if name not in required)
        optional_catalog = "\nAdditional available tools:\n" + additional if additional else ""
        optional_context = (
            "\n\n" + wrap_untrusted_content("planning context", context) if context else ""
        )
        plan: ExecutionPlan
        try:
            response = await self._router.chat(
                [
                    Message(
                        role="system",
                        content=prompt + optional_catalog,
                        optional_context=(optional_catalog,) if optional_catalog else (),
                    ),
                    Message(
                        role="user",
                        content=user_goal + optional_context,
                        optional_context=(optional_context,) if optional_context else (),
                    ),
                ],
                temperature=0.1,
                max_tokens=1500,
                response_format={"type": "json_object"},
                capability="reasoning",
                user_id=user_id,
                correlation_id=correlation_id,
            )
            plan = self._parse_plan_json(user_goal, response.content)
            plan.validate_dag()
            if allowed_tools is not None and any(
                s.tool_name and s.tool_name not in allowed_tools for s in plan.steps
            ):
                raise ValueError("Planner requested an unavailable tool")
            if metadata and any(
                not s.tool_name
                and s.agent_id != "master_orchestrator"
                and not team_registry.get_agent(s.agent_id)
                for s in plan.steps
            ):
                raise ValueError("Planner requested an unknown capability")
        except ContextWindowError:
            raise
        except Exception as exc:
            logger.warning("planner.llm_fallback", error=str(exc))
            plan = ExecutionPlan(
                goal=user_goal,
                reasoning="Fallback single-step reasoning plan generated after planner error.",
                steps=[
                    PlanStep(
                        id=0,
                        description=f"Analyze and address goal: {user_goal[:140]}",
                        tool_name=None,
                        agent_id="master_orchestrator",
                        expected_output="Direct reasoned answer",
                    )
                ],
            )

        plan.user_id = user_id
        if plan_id:
            plan.plan_id = plan_id
        plan.organization_id = organization_id
        plan.correlation_id = correlation_id
        plan.metadata = metadata or {}
        self._annotate_risks(plan)
        plan.validate_dag()

        if persist:
            await save_plan(plan)

        if metadata is None:
            await self._bus.publish(
                Event(
                    type=EventTypes.PLAN_CREATED,
                    data={
                        "plan_id": plan.plan_id,
                        "goal": plan.goal[:120],
                        "steps": len(plan.steps),
                    },
                    source="planner",
                    user_id=user_id,
                    organization_id=organization_id,
                )
            )
        return plan

    async def replan_after_failure(
        self,
        plan: ExecutionPlan,
        failed_step: PlanStep,
        *,
        persist: bool = True,
    ) -> ExecutionPlan:
        """Create a revised plan version recovering from a failed step."""
        prompt = (
            f"Original goal: {plan.goal}\n"
            f"Failed step {failed_step.id} ({failed_step.description}, "
            f"tool={failed_step.tool_name}): "
            f"{failed_step.error}\n"
            "Propose an alternative safe step in JSON matching the plan schema."
        )
        recovered = await self.create_plan(
            prompt,
            user_id=plan.user_id,
            organization_id=plan.organization_id,
            correlation_id=plan.correlation_id,
            persist=False,
        )
        plan.version += 1
        next_id = max((s.id for s in plan.steps), default=-1) + 1
        for s in recovered.steps[:2]:
            s.id = next_id
            s.depends_on = []
            plan.steps.append(s)
            next_id += 1
        self._annotate_risks(plan)
        plan.validate_dag()
        if persist:
            await save_plan(plan)
        return plan

    def _annotate_risks(self, plan: ExecutionPlan) -> None:
        from jarvis.security.policy import policy_engine

        requires_confirm = False
        for step in plan.steps:
            if step.tool_name:
                tool = self._tools.get(step.tool_name)
                if tool is not None:
                    risk = policy_engine.classify_risk(tool, step.tool_params)
                    step.risk_level = risk.value
                    step.timeout_s = tool.metadata.timeout_s
                    step.max_retries = tool.metadata.max_retries
                    if risk.value in ("medium", "high", "prohibited"):
                        requires_confirm = True
        plan.requires_confirmation = requires_confirm

    def _parse_plan_json(self, goal: str, raw: str) -> ExecutionPlan:
        cleaned = (raw or "").strip()
        if cleaned.startswith("```"):
            lines = cleaned.splitlines()
            cleaned = "\n".join(lines[1:-1] if lines[-1].startswith("```") else lines[1:])
        data = json.loads(cleaned)
        if not isinstance(data, dict):
            raise ValueError("Expected a plan object")
        raw_steps = data.get("steps") or []
        if not isinstance(raw_steps, list) or not 1 <= len(raw_steps) <= MAX_PLAN_STEPS:
            raise ValueError("Planner returned an empty or oversized plan")
        steps: list[PlanStep] = []
        for idx, item in enumerate(raw_steps):
            if not isinstance(item, dict):
                raise ValueError("Expected a step object")
            step_id = item.get("id", idx)
            deps = item.get("depends_on", [])
            params = item.get("params", item.get("tool_params", {}))
            if (
                type(step_id) is not int
                or not isinstance(deps, list)
                or not isinstance(params, dict)
                or any(type(d) is not int for d in deps)
            ):
                raise ValueError("Invalid step ID, dependencies or parameters")
            tool_name = item.get("tool") or item.get("tool_name")
            if tool_name in ("", "none", "null"):
                tool_name = None
            steps.append(
                PlanStep(
                    id=step_id,
                    description=str(item.get("description") or f"Step {step_id}"),
                    agent_id=str(item.get("agent_id") or "master_orchestrator"),
                    tool_name=str(tool_name) if tool_name else None,
                    tool_params=params,
                    depends_on=deps,
                    expected_output=str(item.get("expected_output") or ""),
                )
            )
        return ExecutionPlan(
            goal=goal,
            reasoning="Validated workflow plan",
            steps=steps,
        )
