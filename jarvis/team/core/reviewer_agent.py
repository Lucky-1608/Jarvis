"""
Jarvis OS — Reviewer & Critique Specialist Agent.

Independently examines intermediate artifacts produced by worker specialists
and provides structured, actionable corrections before verification.
"""

from __future__ import annotations

import json
from typing import Any

from jarvis.providers.base import Message
from jarvis.router.ai_router import AIRouter
from jarvis.team.sub_agent import SubAgent


class ReviewerAgent(SubAgent):
    """Critiques plans, code patches, reports, and intermediate artifacts."""

    name = "Reviewer Agent"
    capabilities = ["plan_review", "code_review", "artifact_critique", "fact_check"]
    logical_roles = ["Reviewer Agent", "Code Reviewer Agent", "Fact-Checking Agent"]
    persona = (
        "You are the independent Reviewer Agent of Jarvis OS. "
        "Critically inspect the goal, intermediate artifact, and supporting evidence. "
        "Identify concrete flaws, missing citations, security risks, edge cases, or "
        "unverified claims. "
        "Output ONLY valid JSON with keys: "
        '{"approved": bool, "score": float (0.0-1.0), "issues": [str], "suggestions": [s'
        'tr], "summary": str}.'
    )

    def __init__(self, router: AIRouter | None = None) -> None:
        super().__init__(name=self.name, persona=self.persona, router=router, tools=[])

    async def review_artifact(
        self,
        *,
        goal: str,
        artifact: str,
        evidence: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Return a structured critique of an intermediate artifact."""
        if self._router is None:
            return {
                "approved": False,
                "score": 0.0,
                "issues": ["Reviewer router not configured"],
                "suggestions": [],
                "summary": "Review could not run without a configured router.",
            }

        evidence_text = json.dumps(evidence or [], default=str)[:3000]
        prompt = (
            f"GOAL:\n{goal}\n\n"
            f"ARTIFACT TO REVIEW:\n{artifact}\n\n"
            f"EVIDENCE / TOOL CALLS:\n{evidence_text}\n\n"
            "Return strict JSON critique."
        )
        response = await self._router.chat(
            [
                Message(role="system", content=self.persona),
                Message(role="user", content=prompt),
            ],
            temperature=0.1,
            max_tokens=1024,
            response_format={"type": "json_object"},
            capability="reasoning",
        )
        raw = (response.content or "").strip()
        if raw.startswith("```"):
            lines = raw.splitlines()
            raw = "\n".join(lines[1:-1] if lines[-1].startswith("```") else lines[1:])
        try:
            data = json.loads(raw)
            return {
                "approved": bool(data.get("approved", False)),
                "score": float(data.get("score", 0.5)),
                "issues": [str(i) for i in (data.get("issues") or [])],
                "suggestions": [str(s) for s in (data.get("suggestions") or [])],
                "summary": str(data.get("summary") or ""),
            }
        except Exception:
            return {
                "approved": False,
                "score": 0.4,
                "issues": ["Reviewer returned non-JSON critique"],
                "suggestions": [raw[:400]],
                "summary": raw[:200],
            }
