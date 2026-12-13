"""
Jarvis OS — Experience Engine.

Persists and analyzes task outcomes, workflow successes/failures, user corrections,
architectural decisions, recurring errors, tool/agent reliability metrics, and
project conventions without modifying production code or model weights.
"""

from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import structlog
from sqlalchemy import delete as sa_delete
from sqlalchemy import desc, select

from jarvis.database import core as db_core
from jarvis.database.models import ExperienceRecord

logger = structlog.get_logger(__name__)


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


class ExperienceEngine:
    """Persistent operational experience repository and planning advisor."""

    async def record(
        self,
        *,
        kind: str,
        subject: str,
        summary: str,
        outcome: str = "success",
        user_id: int | None = None,
        organization_id: int | None = None,
        project_id: str | None = None,
        agent_id: str | None = None,
        tool_name: str | None = None,
        duration_ms: float = 0.0,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        exp_id = f"exp_{secrets.token_hex(8)}"
        rec = ExperienceRecord(
            id=exp_id,
            user_id=user_id,
            organization_id=organization_id,
            project_id=project_id,
            kind=kind[:48],
            subject=subject[:240],
            summary=summary[:4000],
            outcome=outcome[:32],
            agent_id=agent_id,
            tool_name=tool_name,
            duration_ms=float(duration_ms or 0.0),
            metadata_=dict(metadata or {}),
        )
        async with db_core.AsyncSessionLocal() as db:
            db.add(rec)
            await db.commit()
        return {
            "id": exp_id,
            "kind": rec.kind,
            "subject": rec.subject,
            "summary": rec.summary,
            "outcome": rec.outcome,
            "agent_id": rec.agent_id,
            "tool_name": rec.tool_name,
            "project_id": rec.project_id,
        }

    async def list_experiences(
        self,
        *,
        user_id: int | None = None,
        organization_id: int | None = None,
        project_id: str | None = None,
        kind: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        async with db_core.AsyncSessionLocal() as db:
            stmt = (
                select(ExperienceRecord)
                .order_by(desc(ExperienceRecord.created_at))
                .limit(min(200, max(1, limit)))
            )
            if user_id is not None:
                stmt = stmt.where(ExperienceRecord.user_id == user_id)
            if organization_id is not None:
                stmt = stmt.where(ExperienceRecord.organization_id == organization_id)
            if project_id is not None:
                stmt = stmt.where(ExperienceRecord.project_id == project_id)
            if kind:
                stmt = stmt.where(ExperienceRecord.kind == kind)
            if since is not None:
                stmt = stmt.where(ExperienceRecord.created_at >= _as_utc(since))
            if until is not None:
                stmt = stmt.where(ExperienceRecord.created_at <= _as_utc(until))
            rows = (await db.scalars(stmt)).all()
        return [
            {
                "id": r.id,
                "kind": r.kind,
                "subject": r.subject,
                "summary": r.summary,
                "outcome": r.outcome,
                "agent_id": r.agent_id,
                "tool_name": r.tool_name,
                "project_id": r.project_id,
                "duration_ms": r.duration_ms,
                "metadata": r.metadata_ or {},
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]

    async def summarize_performance(
        self,
        *,
        user_id: int | None = None,
        organization_id: int | None = None,
    ) -> dict[str, Any]:
        """Compute empirical reliability and recurring failure metrics across agents & tools."""
        async with db_core.AsyncSessionLocal() as db:
            stmt = select(ExperienceRecord)
            if user_id is not None:
                stmt = stmt.where(ExperienceRecord.user_id == user_id)
            if organization_id is not None:
                stmt = stmt.where(ExperienceRecord.organization_id == organization_id)
            rows = (
                await db.scalars(stmt.order_by(desc(ExperienceRecord.created_at)).limit(500))
            ).all()

        total = len(rows)
        successes = sum(1 for r in rows if r.outcome == "success")
        failures = sum(1 for r in rows if r.outcome == "failed")
        corrections = sum(1 for r in rows if r.kind == "correction")

        by_tool: dict[str, dict[str, int]] = {}
        by_agent: dict[str, dict[str, int]] = {}
        error_counts: dict[str, int] = {}

        for r in rows:
            if r.tool_name:
                t = by_tool.setdefault(r.tool_name, {"total": 0, "success": 0, "failed": 0})
                t["total"] += 1
                if r.outcome == "success":
                    t["success"] += 1
                elif r.outcome == "failed":
                    t["failed"] += 1
            if r.agent_id:
                a = by_agent.setdefault(r.agent_id, {"total": 0, "success": 0, "failed": 0})
                a["total"] += 1
                if r.outcome == "success":
                    a["success"] += 1
                elif r.outcome == "failed":
                    a["failed"] += 1
            if r.outcome == "failed" or r.kind == "error_pattern":
                error_counts[r.subject] = error_counts.get(r.subject, 0) + 1

        recurring_errors = sorted(
            [{"pattern": k, "count": v} for k, v in error_counts.items()],
            key=lambda x: x["count"],
            reverse=True,
        )[:10]

        return {
            "total_records": total,
            "success_rate": round(successes / total, 4) if total else 0.0,
            "failures": failures,
            "user_corrections": corrections,
            "tool_performance": by_tool,
            "agent_performance": by_agent,
            "recurring_errors": recurring_errors,
        }

    async def timeline(
        self,
        *,
        user_id: int | None = None,
        organization_id: int | None = None,
        project_id: str | None = None,
        days: int = 14,
        limit: int = 300,
    ) -> dict[str, Any]:
        """Time-bucketed experience history for the UI and planner."""
        since = datetime.now(UTC) - timedelta(days=max(1, days))
        items = await self.list_experiences(
            user_id=user_id,
            organization_id=organization_id,
            project_id=project_id,
            since=since,
            limit=limit,
        )
        buckets: dict[str, dict[str, int]] = {}
        for item in items:
            created = item.get("created_at") or ""
            day = created[:10] if created else "unknown"
            bucket = buckets.setdefault(day, {"total": 0, "success": 0, "failed": 0})
            bucket["total"] += 1
            if item.get("outcome") == "success":
                bucket["success"] += 1
            elif item.get("outcome") == "failed":
                bucket["failed"] += 1
        return {
            "since": since.isoformat(),
            "days": days,
            "total": len(items),
            "buckets": [
                {"date": day, **counts} for day, counts in sorted(buckets.items(), reverse=True)
            ],
            "items": items,
        }

    async def snapshot(
        self,
        *,
        user_id: int | None,
        organization_id: int | None = None,
        project_id: str | None = None,
        limit: int = 200,
    ) -> dict[str, Any]:
        """Point-in-time snapshot of decisions, conventions and corrections."""
        items = await self.list_experiences(
            user_id=user_id,
            organization_id=organization_id,
            project_id=project_id,
            limit=limit,
        )
        decisions = [i for i in items if i["kind"] == "decision"]
        conventions = [i for i in items if i["kind"] == "convention"]
        corrections = [i for i in items if i["kind"] == "correction"]
        return {
            "captured_at": datetime.now(UTC).isoformat(),
            "project_id": project_id,
            "record_count": len(items),
            "decisions": decisions,
            "conventions": conventions,
            "corrections": corrections,
            "performance": await self.summarize_performance(
                user_id=user_id, organization_id=organization_id
            ),
        }

    async def export_experiences(
        self,
        *,
        user_id: int | None,
        organization_id: int | None = None,
        project_id: str | None = None,
        limit: int = 500,
    ) -> dict[str, Any]:
        items = await self.list_experiences(
            user_id=user_id,
            organization_id=organization_id,
            project_id=project_id,
            limit=limit,
        )
        return {"format": "json", "count": len(items), "items": items}

    async def delete_experience(
        self,
        experience_id: str,
        *,
        user_id: int | None,
        is_admin: bool = False,
        organization_id: int | None = None,
        strict_scope: bool = False,
    ) -> bool:
        async with db_core.AsyncSessionLocal() as db:
            rec = await db.get(ExperienceRecord, experience_id)
            if rec is None:
                return False
            if (not is_admin and rec.user_id != user_id) or (
                (organization_id is not None or strict_scope)
                and rec.organization_id != organization_id
            ):
                raise PermissionError("Cannot delete another user's experience record")
            await db.execute(
                sa_delete(ExperienceRecord).where(ExperienceRecord.id == experience_id)
            )
            await db.commit()
            return True

    async def delete_scope(
        self,
        *,
        user_id: int | None,
        organization_id: int | None = None,
        project_id: str | None = None,
        is_admin: bool = False,
    ) -> int:
        """Consent-driven bulk deletion for a user/project scope."""
        if user_id is None and not is_admin:
            raise PermissionError("A user scope or admin role is required")
        stmt = sa_delete(ExperienceRecord)
        if not is_admin:
            stmt = stmt.where(ExperienceRecord.user_id == user_id)
        if organization_id is not None or not is_admin:
            stmt = stmt.where(ExperienceRecord.organization_id == organization_id)
        if project_id is not None:
            stmt = stmt.where(ExperienceRecord.project_id == project_id)
        async with db_core.AsyncSessionLocal() as db:
            result = await db.execute(stmt)
            await db.commit()
        return int(result.rowcount or 0)

    async def get_planning_guidance(
        self,
        goal: str,
        *,
        user_id: int | None = None,
        organization_id: int | None = None,
        project_id: str | None = None,
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        """Retrieve relevant historical experiences for planning guidance."""
        items = await self.list_experiences(
            user_id=user_id,
            organization_id=organization_id,
            project_id=project_id,
            limit=100,
        )
        terms = {w.strip(".,!?").lower() for w in goal.split() if len(w) > 3}
        scored: list[tuple[int, dict[str, Any]]] = []
        for item in items:
            hay = f"{item['subject']} {item['summary']}".lower()
            overlap = sum(1 for t in terms if t in hay)
            if item["kind"] in ("correction", "convention"):
                overlap += 1
            if overlap > 0:
                scored.append((overlap, item))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [item for _, item in scored[:limit]]


experience_engine = ExperienceEngine()
