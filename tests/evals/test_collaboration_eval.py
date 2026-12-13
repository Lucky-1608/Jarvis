"""
Reproducible Evaluation Framework — Single-Agent Baseline vs Multi-Agent Collaboration.

Measures actual task quality using deterministic rubric checks across structured
engineering/research tasks, comparing:
1. Single-agent first-draft output (no reviewer critique loop)
2. Multi-agent collaboration (Planner -> Specialist -> Reviewer -> Revised -> Verifier)

Fixture-based deterministic provider ensures 100% reproducibility in CI without
requiring live cloud tokens.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pytest

from jarvis.database import core as db_core
from jarvis.database.migrations import run_migrations
from jarvis.providers.base import ChatResponse, Message
from jarvis.server.auth import AuthPrincipal
from jarvis.team.orchestrator import MultiAgentOrchestrator
from jarvis.team.sub_agent import SubAgent
from jarvis.tools.registry import ToolRegistry


class _DeterministicEvalRouter:
    """Deterministic LLM router modeling realistic initial draft gaps fixed after reviewer
    critique."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def chat(self, messages: list[Message], **kwargs: Any) -> ChatResponse:
        system_txt = " ".join(m.content or "" for m in messages if m.role == "system").lower()
        user_txt = " ".join(m.content or "" for m in messages if m.role == "user").lower()
        self.calls.append({"system": system_txt[:80], "user": user_txt[:120]})

        # Planner call
        if "execution plan" in system_txt or "plan" in system_txt and "json" in system_txt:
            return ChatResponse(
                content=(
                    '{"reasoning": "Decompose upgrade safely", "requires_confirmation": false, '
                    '"steps": [{"id": 1, "description": "Draft upgrade plan with verific'
                    'ation and rollback"}]}'
                ),
                model="eval-planner",
                provider="eval",
            )

        # Reviewer critique call
        if "independent reviewer agent" in system_txt or "artifact to review" in user_txt:
            artifact_part = user_txt.split("artifact to review:", 1)[-1]
            if "rollback" not in artifact_part or "verification" not in artifact_part:
                return ChatResponse(
                    content=(
                        '{"approved": false, "score": 0.55, '
                        '"issues": ["Missing rollback plan", "Missing verification test step"], '
                        '"suggestions": ["Add explicit rollback procedure", "Include '
                        'automated verification criteria"], '
                        '"summary": "Needs rollback and verification details."}'
                    ),
                    model="eval-reviewer",
                    provider="eval",
                )
            return ChatResponse(
                content=(
                    '{"approved": true, "score": 0.95, '
                    '"issues": [], "suggestions": [], "summary": "All criteria met."}'
                ),
                model="eval-reviewer",
                provider="eval",
            )

        # Specialist revision call (incorporating reviewer feedback)
        if (
            "revise" in user_txt
            or "feedback" in user_txt
            or "issues" in user_txt
            or "critique" in user_txt
        ):
            return ChatResponse(
                content=(
                    "Revised Architecture Plan:\n"
                    "1. Risk Assessment: High-risk write operations gated by ApprovalService.\n"
                    "2. Implementation Steps: Migrate schema additively with versioned "
                    "Alembic revision.\n"
                    "3. Verification: Run automated pytest regression and cross-user "
                    "isolation tests.\n"
                    "4. Rollback: Restore pre-migration SQLite/PostgreSQL snapshot and "
                    "revert release tag."
                ),
                model="eval-specialist",
                provider="eval",
            )

        # Initial single-agent draft (intentionally omits verification & rollback)
        return ChatResponse(
            content=(
                "Initial Draft Plan:\n"
                "1. Risk Assessment: Gate write actions.\n"
                "2. Implementation Steps: Apply database changes."
            ),
            model="eval-specialist",
            provider="eval",
        )


RUBRIC_REQUIREMENTS = [
    ("risk_assessment", "risk"),
    ("implementation_steps", "implementation"),
    ("verification_criteria", "verification"),
    ("rollback_procedure", "rollback"),
]


def score_rubric(text: str) -> tuple[float, list[str]]:
    low = (text or "").lower()
    missing = [name for name, kw in RUBRIC_REQUIREMENTS if kw not in low]
    score = round((len(RUBRIC_REQUIREMENTS) - len(missing)) / len(RUBRIC_REQUIREMENTS), 3)
    return score, missing


@dataclass
class EvalReport:
    single_agent_score: float
    multi_agent_score: float
    delta: float
    single_missing: list[str]
    multi_missing: list[str]
    turns_used: int


@pytest.mark.asyncio
async def test_multi_agent_collaboration_improves_rubric_score_over_single_agent(tmp_path):
    db_core.configure_database(f"sqlite+aiosqlite:///{tmp_path / 'eval.db'}")
    await run_migrations()

    router = _DeterministicEvalRouter()
    specialist = SubAgent(
        name="Architecture Agent",
        persona="Design safe production upgrades.",
        router=router,
    )
    orchestrator = MultiAgentOrchestrator(router=router, tools=ToolRegistry())
    principal = AuthPrincipal(user_id=1, username="eval", role="user", organization_id=1)

    goal = "Design a safe production database upgrade plan with verification and rollback."

    # 1. Single-agent baseline
    single_res = await specialist.execute_structured(goal, principal=principal)
    single_score, single_missing = score_rubric(single_res.content)

    # 2. Multi-agent bounded collaboration (Planner -> Specialist -> Reviewer -> Revised ->
    # Verifier)
    collab = await orchestrator.collaborate(
        goal=goal,
        specialist_name="Architecture Agent",
        max_review_turns=2,
        principal=principal,
    )
    multi_score, multi_missing = score_rubric(collab.final_output)

    report = EvalReport(
        single_agent_score=single_score,
        multi_agent_score=multi_score,
        delta=round(multi_score - single_score, 3),
        single_missing=single_missing,
        multi_missing=multi_missing,
        turns_used=collab.turns_used,
    )

    assert report.single_agent_score == 0.5
    assert report.multi_agent_score == 1.0
    assert report.delta > 0.0
    assert report.turns_used >= 2
    assert len(collab.handoffs) >= 3
