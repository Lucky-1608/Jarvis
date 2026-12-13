"""
Jarvis OS — Multi-Agent Collaboration Orchestrator.

Implements bounded multi-agent workflows including:
- Planner → Specialist Worker → Reviewer → Revised Result → Verifier
- Parallel fan-out across independent specialist tasks
- Persisted handoff events & shared artifacts (`agent_handoffs`)
- Concise structured execution trace events (NEVER exposing private chain-of-thought)
- Bounded turn limits & cancellation propagation
"""

from __future__ import annotations

import asyncio
import json
import secrets
from dataclasses import dataclass, field
from typing import Any

import structlog
from sqlalchemy import desc, select

from jarvis.database import core as db_core
from jarvis.database.models import AgentHandoffRecord
from jarvis.events.bus import Event, get_event_bus
from jarvis.planner.planner import Planner
from jarvis.router.ai_router import AIRouter
from jarvis.security.policy import policy_engine
from jarvis.server.auth import AuthPrincipal
from jarvis.team.core.reviewer_agent import ReviewerAgent
from jarvis.team.registry import team_registry
from jarvis.team.sub_agent import SubAgent
from jarvis.tools.registry import ToolRegistry
from jarvis.verification.truth_seals import TruthSealManager
from jarvis.verification.verifier import Verifier

logger = structlog.get_logger(__name__)


@dataclass
class CollaborationResult:
    plan_id: str
    goal: str
    specialist: str
    status: str  # completed | revised_and_verified | failed | cancelled | awaiting_approval
    final_output: str
    review_score: float
    turns_used: int
    approved_by_reviewer: bool
    verification_status: str
    handoffs: list[dict[str, Any]] = field(default_factory=list)
    receipt: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "plan_id": self.plan_id,
            "goal": self.goal,
            "specialist": self.specialist,
            "status": self.status,
            "final_output": self.final_output,
            "review_score": self.review_score,
            "turns_used": self.turns_used,
            "approved_by_reviewer": self.approved_by_reviewer,
            "verification_status": self.verification_status,
            "handoffs": self.handoffs,
            "receipt": self.receipt,
        }


class MultiAgentOrchestrator:
    """Coordinates structured, bounded multi-agent collaboration with persisted handoffs."""

    def __init__(
        self,
        router: AIRouter,
        tools: ToolRegistry,
        verifier: Verifier | None = None,
    ) -> None:
        self._router = router
        self._tools = tools
        self._verifier = verifier or Verifier()
        self._planner = Planner(router, tools)
        self._bus = get_event_bus()

    async def _persist_handoff(
        self,
        *,
        plan_id: str,
        correlation_id: str | None,
        from_agent: str,
        to_agent: str,
        turn_number: int,
        task_summary: str,
        artifact: dict[str, Any],
        critique: str = "",
        status: str = "completed",
    ) -> dict[str, Any]:
        handoff_id = f"hoff_{secrets.token_hex(8)}"
        entry = {
            "id": handoff_id,
            "plan_id": plan_id,
            "from_agent": from_agent,
            "to_agent": to_agent,
            "turn_number": turn_number,
            "task_summary": task_summary[:300],
            "artifact": artifact,
            "critique": critique[:600],
            "status": status,
        }
        try:
            async with db_core.AsyncSessionLocal() as db:
                db.add(
                    AgentHandoffRecord(
                        id=handoff_id,
                        plan_id=plan_id,
                        correlation_id=correlation_id,
                        from_agent=from_agent,
                        to_agent=to_agent,
                        turn_number=turn_number,
                        task_summary=task_summary[:500],
                        artifact=artifact,
                        critique=critique[:2000],
                        status=status,
                    )
                )
                await db.commit()
        except Exception as exc:
            logger.debug("orchestrator.handoff_persist_skipped", error=str(exc))

        await self._bus.publish(
            Event(
                type="agent.handoff",
                data={
                    "handoff_id": handoff_id,
                    "plan_id": plan_id,
                    "from_agent": from_agent,
                    "to_agent": to_agent,
                    "turn": turn_number,
                    "status": status,
                    "summary": task_summary[:140],
                },
                source="orchestrator",
            )
        )
        return entry

    async def collaborate(
        self,
        goal: str,
        *,
        specialist_name: str = "Research Agent",
        context: str = "",
        max_review_turns: int = 2,
        principal: AuthPrincipal | None = None,
        correlation_id: str | None = None,
    ) -> CollaborationResult:
        """
        Execute genuine multi-agent collaboration:
        Planner → Specialist → Reviewer → (Bounded Revision Loop) → Verifier.
        """
        bounded_turns = max(1, min(5, max_review_turns))
        handoffs: list[dict[str, Any]] = []

        # 1. Planner decomposes goal
        plan = await self._planner.create_plan(
            goal,
            user_id=principal.user_id if principal else None,
            organization_id=principal.organization_id if principal else None,
            correlation_id=correlation_id,
            persist=True,
        )
        plan_id = plan.plan_id
        handoffs.append(
            await self._persist_handoff(
                plan_id=plan_id,
                correlation_id=correlation_id,
                from_agent="Planning Agent",
                to_agent=specialist_name,
                turn_number=1,
                task_summary=f"Decomposed goal into {len(plan.steps)} step(s)",
                artifact={
                    "reasoning": plan.reasoning,
                    "steps": [s.description for s in plan.steps],
                },
            )
        )

        # 2. Resolve specialist worker
        agent_cls = team_registry.get_agent(specialist_name)
        specialist: SubAgent = (
            agent_cls(router=self._router)
            if agent_cls
            else SubAgent(name=specialist_name, router=self._router)
        )
        reviewer = ReviewerAgent(router=self._router)

        current_task = (
            f"Goal: {goal}\nPlan outline: {json.dumps([s.description for s in plan.steps])}"
        )
        if context:
            current_task += f"\nProvided Context:\n{context}"

        latest_output = ""
        latest_tools: list[dict[str, Any]] = []
        review_approved = False
        review_score = 0.0
        turns_used = 0

        # 3. Specialist → Reviewer bounded critique & revision loop
        for turn in range(1, bounded_turns + 1):
            if policy_engine.is_plan_cancelled(plan_id) or policy_engine.is_paused:
                return CollaborationResult(
                    plan_id=plan_id,
                    goal=goal,
                    specialist=specialist.name,
                    status="cancelled",
                    final_output=latest_output,
                    review_score=review_score,
                    turns_used=turns_used,
                    approved_by_reviewer=False,
                    verification_status="unverified",
                    handoffs=handoffs,
                )

            turns_used = turn
            worker_res = await specialist.execute_structured(
                current_task,
                principal=principal,
                plan_id=plan_id,
                correlation_id=correlation_id,
            )
            latest_output = worker_res.content
            latest_tools.extend(worker_res.tool_calls_executed)

            if worker_res.status == "awaiting_approval":
                return CollaborationResult(
                    plan_id=plan_id,
                    goal=goal,
                    specialist=specialist.name,
                    status="awaiting_approval",
                    final_output=worker_res.content,
                    review_score=0.0,
                    turns_used=turns_used,
                    approved_by_reviewer=False,
                    verification_status="unverified",
                    handoffs=handoffs,
                )

            handoffs.append(
                await self._persist_handoff(
                    plan_id=plan_id,
                    correlation_id=correlation_id,
                    from_agent=specialist.name,
                    to_agent=reviewer.name,
                    turn_number=turn,
                    task_summary=f"Draft #{turn} submitted for critique",
                    artifact={
                        "draft_preview": latest_output[:1000],
                        "tool_calls": worker_res.tool_calls_executed,
                    },
                )
            )

            critique = await reviewer.review_artifact(
                goal=goal,
                artifact=latest_output,
                evidence=latest_tools,
            )
            review_approved = bool(critique.get("approved", False))
            review_score = float(critique.get("score", 0.0))

            handoffs.append(
                await self._persist_handoff(
                    plan_id=plan_id,
                    correlation_id=correlation_id,
                    from_agent=reviewer.name,
                    to_agent="Verification Agent"
                    if review_approved or turn == bounded_turns
                    else specialist.name,
                    turn_number=turn,
                    task_summary=critique.get("summary") or f"Review turn {turn}",
                    artifact={
                        "approved": review_approved,
                        "score": review_score,
                        "issues": critique.get("issues", []),
                    },
                    critique="; ".join(critique.get("suggestions", [])),
                    status="approved" if review_approved else "revision_requested",
                )
            )

            if review_approved:
                break

            # Prepare bounded revision instructions for the specialist
            issues = "; ".join(critique.get("issues") or [])
            suggestions = "; ".join(critique.get("suggestions") or [])
            current_task = (
                f"Revise your previous response to satisfy the Reviewer's feedback.\n"
                f"Original Goal: {goal}\n"
                f"Previous Draft:\n{latest_output}\n\n"
                f"Reviewer Issues: {issues}\n"
                f"Required Improvements: {suggestions}"
            )

        # 4. Final Verifier check & durable receipt
        ai_check = await self._verifier.verify_ai_response(latest_output)
        v_status = "verified" if (ai_check["valid"] and review_approved) else "partially_verified"
        if not ai_check["valid"]:
            v_status = "failed_verification"

        receipt = await TruthSealManager.persist_receipt(
            action_type=f"collaboration:{specialist.name}",
            parameters={"goal": goal[:300], "specialist": specialist.name, "turns": turns_used},
            result={
                "preview": latest_output[:600],
                "review_score": review_score,
                "approved": review_approved,
            },
            status=v_status,
            independent_check=review_approved,
            plan_id=plan_id,
            user_id=principal.user_id if principal else None,
            correlation_id=correlation_id,
        )

        handoffs.append(
            await self._persist_handoff(
                plan_id=plan_id,
                correlation_id=correlation_id,
                from_agent="Verification Agent",
                to_agent="Master Orchestrator",
                turn_number=turns_used,
                task_summary=f"Verification finished: {v_status}",
                artifact={"verification_status": v_status, "receipt_id": receipt["receipt_id"]},
                status=v_status,
            )
        )

        return CollaborationResult(
            plan_id=plan_id,
            goal=goal,
            specialist=specialist.name,
            status="completed" if ai_check["valid"] else "failed",
            final_output=latest_output,
            review_score=review_score,
            turns_used=turns_used,
            approved_by_reviewer=review_approved,
            verification_status=v_status,
            handoffs=handoffs,
            receipt=receipt,
        )

    async def run_parallel_specialists(
        self,
        assignments: list[tuple[str, str]],
        *,
        principal: AuthPrincipal | None = None,
        correlation_id: str | None = None,
        max_concurrency: int = 3,
    ) -> list[dict[str, Any]]:
        """Run independent specialist assignments concurrently with bounded concurrency."""
        sem = asyncio.Semaphore(max(1, max_concurrency))

        async def _run(agent_name: str, task: str) -> dict[str, Any]:
            async with sem:
                cls = team_registry.get_agent(agent_name)
                agent = (
                    cls(router=self._router)
                    if cls
                    else SubAgent(name=agent_name, router=self._router)
                )
                res = await agent.execute_structured(
                    task, principal=principal, correlation_id=correlation_id
                )
                return {
                    "agent_id": res.agent_id,
                    "agent_name": res.agent_name,
                    "status": res.status,
                    "content": res.content,
                    "error": res.error,
                    "tool_calls": res.tool_calls_executed,
                }

        return await asyncio.gather(*[_run(name, task) for name, task in assignments])

    @staticmethod
    async def list_handoffs(plan_id: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        async with db_core.AsyncSessionLocal() as db:
            stmt = (
                select(AgentHandoffRecord)
                .order_by(desc(AgentHandoffRecord.created_at))
                .limit(min(200, max(1, limit)))
            )
            if plan_id:
                stmt = stmt.where(AgentHandoffRecord.plan_id == plan_id)
            res = await db.execute(stmt)
            rows = res.scalars().all()
            return [
                {
                    "id": r.id,
                    "plan_id": r.plan_id,
                    "from_agent": r.from_agent,
                    "to_agent": r.to_agent,
                    "turn_number": r.turn_number,
                    "task_summary": r.task_summary,
                    "artifact": r.artifact,
                    "critique": r.critique,
                    "status": r.status,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in rows
            ]
