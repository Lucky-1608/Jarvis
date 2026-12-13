"""
Jarvis OS — Personal Assistant & Durable Scheduling Service (Theme 7).

Provides:
- User-scoped personal goal management & adaptive progress tracking
- Deadline detection & proactive prioritized recommendations
- Daily/weekly planning & grounded personalized briefings (no hardcoded weather/tasks)
- Restart-safe, timezone-aware durable scheduled jobs & reminders with idempotency
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from datetime import timezone as dt_timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import desc, select, update

from jarvis.database import core as db_core
from jarvis.database.models import (
    Goal,
    NotificationRecord,
    ProactiveSubscription,
    ScheduledJob,
    WorkflowEvent,
)
from jarvis.events.bus import Event, get_event_bus

_FALLBACK_TZ_OFFSETS: dict[str, int] = {
    "UTC": 0,
    "GMT": 0,
    "Europe/London": 0,
    "Asia/Kolkata": 330,
    "Asia/Calcutta": 330,
    "IST": 330,
    "America/New_York": -300,
    "America/Los_Angeles": -480,
    "Asia/Tokyo": 540,
}


def _resolve_tz(tz_name: str):
    if not tz_name or tz_name.upper() == "UTC":
        return UTC
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        if tz_name in _FALLBACK_TZ_OFFSETS:
            return dt_timezone(timedelta(minutes=_FALLBACK_TZ_OFFSETS[tz_name]))
        return UTC


def _next_run(expression: str, zone: str, now: datetime) -> datetime:
    # APScheduler uses Monday=0 for numeric weekdays. Accept its five-field syntax.
    trigger = CronTrigger.from_crontab(expression, timezone=_resolve_tz(zone))
    current = now.astimezone(UTC)
    following = trigger.get_next_fire_time(current, current)
    if following is None or following.astimezone(UTC) <= current:
        raise ValueError("Schedule has no future occurrence")
    return following.astimezone(UTC)


class PersonalAssistantService:
    """Durable, user-scoped personal productivity and scheduling service."""

    async def create_goal(
        self,
        *,
        user_id: int | None,
        organization_id: int | None,
        title: str,
        description: str = "",
        priority: str = "medium",
        due_at: str | None = None,
        project_id: str | None = None,
    ) -> dict[str, Any]:
        goal_id = f"goal_{secrets.token_hex(6)}"
        due_dt = datetime.fromisoformat(due_at) if due_at else None
        if due_dt and due_dt.tzinfo is None:
            due_dt = due_dt.replace(tzinfo=UTC)
        async with db_core.AsyncSessionLocal() as db:
            row = Goal(
                id=goal_id,
                user_id=user_id,
                organization_id=organization_id,
                project_id=project_id,
                title=title,
                description=description,
                priority=priority,
                status="active",
                progress_pct=0.0,
                due_at=due_dt,
            )
            db.add(row)
            await db.commit()
            return self._goal_dict(row)

    async def list_goals(
        self, *, user_id: int | None, is_admin: bool = False
    ) -> list[dict[str, Any]]:
        async with db_core.AsyncSessionLocal() as db:
            stmt = select(Goal).order_by(desc(Goal.created_at))
            if not is_admin and user_id is not None:
                stmt = stmt.where(Goal.user_id == user_id)
            res = await db.execute(stmt)
            return [self._goal_dict(g) for g in res.scalars().all()]

    async def update_goal_progress(
        self,
        goal_id: str,
        *,
        user_id: int | None,
        is_admin: bool = False,
        progress_pct: float | None = None,
        status: str | None = None,
    ) -> dict[str, Any]:
        async with db_core.AsyncSessionLocal() as db:
            row = await db.get(Goal, goal_id)
            if row is None:
                raise KeyError(f"Goal '{goal_id}' not found")
            if not is_admin and row.user_id != user_id:
                raise PermissionError("Cannot update another user's goal")
            if progress_pct is not None:
                row.progress_pct = max(0.0, min(100.0, float(progress_pct)))
                if row.progress_pct >= 100.0 and status is None:
                    row.status = "completed"
                elif row.progress_pct > 0 and row.status == "active" and status is None:
                    row.status = "in_progress"
            if status is not None:
                row.status = status
            await db.commit()
            return self._goal_dict(row)

    async def schedule_job(
        self,
        *,
        user_id: int | None,
        organization_id: int | None,
        job_type: str,
        title: str,
        run_at_iso: str,
        timezone: str = "UTC",
        payload: dict[str, Any] | None = None,
        cron_expr: str | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        """Persist a restart-safe, timezone-aware reminder or recurring job."""
        tz = _resolve_tz(timezone)
        if cron_expr is not None:
            _next_run(cron_expr, timezone, datetime.now(UTC))
        dt = datetime.fromisoformat(run_at_iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=tz)
        run_utc = dt.astimezone(UTC)

        async with db_core.AsyncSessionLocal() as db:
            if idempotency_key:
                idempotency_key = hashlib.sha256(
                    f"{organization_id}:{user_id}:{idempotency_key}".encode()
                ).hexdigest()
                dup = await db.execute(
                    select(ScheduledJob).where(ScheduledJob.idempotency_key == idempotency_key)
                )
                existing = dup.scalar_one_or_none()
                if existing is not None:
                    return self._job_dict(existing)

            job = ScheduledJob(
                id=f"job_{secrets.token_hex(6)}",
                user_id=user_id,
                organization_id=organization_id,
                job_type=job_type,
                title=title,
                payload=payload or {},
                timezone=timezone,
                cron_expr=cron_expr,
                next_run_at=run_utc,
                status="scheduled",
                idempotency_key=idempotency_key,
            )
            db.add(job)
            await db.commit()
            return self._job_dict(job)

    async def list_jobs(
        self, *, user_id: int | None, is_admin: bool = False
    ) -> list[dict[str, Any]]:
        async with db_core.AsyncSessionLocal() as db:
            stmt = select(ScheduledJob).order_by(ScheduledJob.next_run_at.asc())
            if not is_admin and user_id is not None:
                stmt = stmt.where(ScheduledJob.user_id == user_id)
            res = await db.execute(stmt)
            return [self._job_dict(j) for j in res.scalars().all()]

    async def process_due_jobs(
        self,
        *,
        now: datetime | None = None,
        user_id: int | None = None,
        organization_id: int | None = None,
    ) -> list[dict[str, Any]]:
        """Commit the scheduled state change and its in-app delivery in one transaction."""
        current = now or datetime.now(UTC)
        processed: list[dict[str, Any]] = []
        events = []
        async with db_core.AsyncSessionLocal() as db:
            stmt = (
                select(ScheduledJob)
                .where(
                    ScheduledJob.status == "scheduled",
                    ScheduledJob.next_run_at <= current,
                )
                .order_by(ScheduledJob.next_run_at)
                .limit(30)
            )
            if user_id is not None:
                stmt = stmt.where(
                    ScheduledJob.user_id == user_id, ScheduledJob.organization_id == organization_id
                )
            jobs = (await db.scalars(stmt)).all()
            for job in jobs:
                attempt = (job.attempts or 0) + 1
                payload = job.payload or {}
                subscription_id = (
                    payload.get("subscription") if job.job_type == "recommendation" else None
                )
                subscription = (
                    await db.get(ProactiveSubscription, subscription_id)
                    if subscription_id
                    else None
                )
                permitted = bool(
                    job.user_id and (not subscription_id or subscription and subscription.enabled)
                )
                next_run = job.next_run_at
                if job.cron_expr:
                    try:
                        next_run = _next_run(job.cron_expr, job.timezone, current)
                    except ValueError:
                        # Quarantine bad legacy rows without blocking other users' reminders.
                        job.status = "failed"
                        job.last_run_at = current
                        continue
                status = (
                    ("scheduled" if job.cron_expr else "completed") if permitted else "cancelled"
                )
                result = await db.execute(
                    update(ScheduledJob)
                    .where(
                        ScheduledJob.id == job.id,
                        ScheduledJob.status == "scheduled",
                        ScheduledJob.next_run_at == job.next_run_at,
                    )
                    .values(
                        status=status, attempts=attempt, last_run_at=current, next_run_at=next_run
                    )
                )
                if result.rowcount != 1 or not permitted:
                    continue
                dedup = f"job:{job.id}:{attempt}"
                event_type = (
                    "reminder.triggered"
                    if job.job_type == "reminder"
                    else "recommendation.available"
                )
                message = str(payload.get("message") or job.title)
                db.add(
                    NotificationRecord(
                        id=f"ntf_{secrets.token_hex(6)}",
                        user_id=job.user_id,
                        organization_id=job.organization_id,
                        channel="web_ui",
                        priority="medium",
                        title=job.title,
                        content=message,
                        dedup_key=dedup,
                        status="available",
                    )
                )
                event = WorkflowEvent(
                    event_key=dedup,
                    workflow_id=job.id,
                    user_id=job.user_id,
                    organization_id=job.organization_id,
                    correlation_id=job.id,
                    type=event_type,
                    payload={
                        "title": job.title,
                        "message": message,
                        "level": "info",
                        "job_id": job.id,
                    },
                )
                db.add(event)
                events.append(event)
                processed.append(self._job_dict(job))
            await db.commit()
        for event in events:
            await get_event_bus().publish(
                Event(
                    type=event.type,
                    id=str(event.id),
                    data=event.payload,
                    user_id=event.user_id,
                    organization_id=event.organization_id,
                )
            )
        return processed

    async def generate_briefing(
        self,
        *,
        user_id: int | None,
        is_admin: bool = False,
    ) -> dict[str, Any]:
        """Build a grounded personalized daily/weekly briefing from real persisted goals & jobs."""
        goals = await self.list_goals(user_id=user_id, is_admin=is_admin)
        jobs = await self.list_jobs(user_id=user_id, is_admin=is_admin)
        now = datetime.now(UTC)

        urgent_deadlines: list[dict[str, Any]] = []
        proactive_suggestions: list[str] = []

        for g in goals:
            if g["status"] in ("completed", "cancelled"):
                continue
            if g["due_at"]:
                due_dt = datetime.fromisoformat(g["due_at"])
                if due_dt.tzinfo is None:
                    due_dt = due_dt.replace(tzinfo=UTC)
                hours_left = (due_dt - now).total_seconds() / 3600.0
                if hours_left <= 72:
                    urgent_deadlines.append({**g, "hours_remaining": round(hours_left, 1)})
                    if g["progress_pct"] < 80:
                        proactive_suggestions.append(
                            f"Prioritize '{g['title']}' ({g['progress_pct']:.0f}% done, "
                            f"due in {round(hours_left, 1)}h)."
                        )
            elif g["progress_pct"] < 25:
                proactive_suggestions.append(
                    f"Kick off '{g['title']}' by creating a 3-step execution plan."
                )

        upcoming_jobs = [j for j in jobs if j["status"] == "scheduled"][:10]
        if not proactive_suggestions and not goals:
            proactive_suggestions.append(
                "No active goals yet — add a goal to enable adaptive daily planning."
            )

        return {
            "generated_at": now.isoformat(),
            "active_goals_count": len(
                [g for g in goals if g["status"] not in ("completed", "cancelled")]
            ),
            "urgent_deadlines": urgent_deadlines,
            "upcoming_reminders": upcoming_jobs,
            "proactive_suggestions": proactive_suggestions,
            "goals": goals[:15],
        }

    @staticmethod
    def _goal_dict(g: Goal) -> dict[str, Any]:
        return {
            "id": g.id,
            "user_id": g.user_id,
            "title": g.title,
            "description": g.description,
            "status": g.status,
            "priority": g.priority,
            "progress_pct": g.progress_pct,
            "due_at": g.due_at.isoformat() if g.due_at else None,
            "created_at": g.created_at.isoformat() if g.created_at else None,
        }

    @staticmethod
    def _job_dict(j: ScheduledJob) -> dict[str, Any]:
        return {
            "id": j.id,
            "user_id": j.user_id,
            "job_type": j.job_type,
            "title": j.title,
            "timezone": j.timezone,
            "cron_expr": j.cron_expr,
            "next_run_at": (
                j.next_run_at.replace(tzinfo=j.next_run_at.tzinfo or UTC).isoformat()
                if j.next_run_at
                else None
            ),
            "last_run_at": j.last_run_at.isoformat() if j.last_run_at else None,
            "status": j.status,
            "attempts": j.attempts,
            "payload": j.payload,
        }


personal_service = PersonalAssistantService()
