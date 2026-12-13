"""Jarvis OS — Personal Workspace, Goals, Reminders & Briefings API."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from jarvis.database import core
from jarvis.database.models import NotificationRecord
from jarvis.personal.proactive import OBSERVATIONS, configure_subscription, observe
from jarvis.personal.service import personal_service
from jarvis.server.auth import AuthPrincipal, get_current_principal

router = APIRouter(prefix="/personal", tags=["Personal Assistant"])


class CreateGoalRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=240)
    description: str = ""
    priority: str = Field(default="medium", pattern="^(low|medium|high|critical)$")
    due_at: str | None = None
    project_id: str | None = None


class UpdateGoalRequest(BaseModel):
    progress_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    status: str | None = Field(
        default=None, pattern="^(active|in_progress|completed|paused|cancelled)$"
    )


class ScheduleJobRequest(BaseModel):
    job_type: str = Field(default="reminder", pattern="^(reminder|goal_check|workflow|briefing)$")
    title: str = Field(..., min_length=2, max_length=200)
    run_at_iso: str
    timezone: str = "UTC"
    cron_expr: str | None = None
    idempotency_key: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)


class SubscriptionRequest(BaseModel):
    event_type: str = Field(min_length=1, max_length=60)
    enabled: bool


class ObservationRequest(BaseModel):
    event_type: str = Field(min_length=1, max_length=60)
    event_id: str = Field(min_length=1, max_length=120)
    summary: str = Field(min_length=1, max_length=1000)


@router.put("/event-subscriptions")
async def event_subscription(
    body: SubscriptionRequest, principal: AuthPrincipal = Depends(get_current_principal)
):
    if principal.device_id:
        raise HTTPException(403, "Use your user session to manage subscriptions")
    try:
        await configure_subscription(principal, body.event_type, body.enabled)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return body.model_dump()


@router.post("/observations")
async def ingest_observation(
    body: ObservationRequest, principal: AuthPrincipal = Depends(get_current_principal)
):
    if body.event_type not in OBSERVATIONS:
        raise HTTPException(422, "Unknown observation type")
    if "*" not in principal.scopes and not (
        f"events:publish:{body.event_type}" in principal.scopes
        or principal.is_admin
        and not principal.device_id
    ):
        raise HTTPException(403, "Credential cannot submit this observation")
    queued = await observe(
        body.event_type, body.event_id, principal.user_id, principal.organization_id, body.summary
    )
    return {"recommendation_queued": queued}


@router.get("/notifications")
async def list_notifications(principal: AuthPrincipal = Depends(get_current_principal)):
    async with core.AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(NotificationRecord)
                .where(
                    NotificationRecord.user_id == principal.user_id,
                    NotificationRecord.organization_id == principal.organization_id,
                )
                .order_by(NotificationRecord.created_at.desc())
                .limit(100)
            )
        ).all()
    return {
        "notifications": [
            {"id": row.id, "title": row.title, "content": row.content, "status": row.status}
            for row in rows
        ]
    }


@router.post("/goals")
async def create_goal(
    body: CreateGoalRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    return await personal_service.create_goal(
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        title=body.title,
        description=body.description,
        priority=body.priority,
        due_at=body.due_at,
        project_id=body.project_id,
    )


@router.get("/goals")
async def list_goals(principal: AuthPrincipal = Depends(get_current_principal)):
    goals = await personal_service.list_goals(
        user_id=principal.user_id, is_admin=principal.is_admin
    )
    return {"count": len(goals), "goals": goals}


@router.patch("/goals/{goal_id}")
async def update_goal(
    goal_id: str,
    body: UpdateGoalRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    try:
        return await personal_service.update_goal_progress(
            goal_id,
            user_id=principal.user_id,
            is_admin=principal.is_admin,
            progress_pct=body.progress_pct,
            status=body.status,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/jobs")
async def schedule_job(
    body: ScheduleJobRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    try:
        return await personal_service.schedule_job(
            user_id=principal.user_id,
            organization_id=principal.organization_id,
            job_type=body.job_type,
            title=body.title,
            run_at_iso=body.run_at_iso,
            timezone=body.timezone,
            cron_expr=body.cron_expr,
            idempotency_key=body.idempotency_key,
            payload=body.payload,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/jobs")
async def list_jobs(principal: AuthPrincipal = Depends(get_current_principal)):
    jobs = await personal_service.list_jobs(user_id=principal.user_id, is_admin=principal.is_admin)
    return {"count": len(jobs), "jobs": jobs}


@router.post("/jobs/run-due")
async def run_due_jobs(principal: AuthPrincipal = Depends(get_current_principal)):
    processed = await personal_service.process_due_jobs(
        user_id=principal.user_id,
        organization_id=principal.organization_id,
    )
    return {"processed_count": len(processed), "processed": processed}


@router.get("/briefing")
async def get_personal_briefing(principal: AuthPrincipal = Depends(get_current_principal)):
    return await personal_service.generate_briefing(
        user_id=principal.user_id,
        is_admin=principal.is_admin,
    )


class HabitCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=160)
    cadence: str = Field(default="daily", pattern="^(daily|weekly|monthly)$")


class SubscriptionCreateRequest(BaseModel):
    vendor: str = Field(..., min_length=1, max_length=120)
    monthly_cost_usd: float = Field(..., ge=0.0)
    renewal_date: str = ""
    category: str = "software"


class InvoiceCreateRequest(BaseModel):
    vendor: str = Field(..., min_length=1, max_length=120)
    amount_usd: float = Field(..., ge=0.0)
    due_date: str = ""
    status: str = Field(default="pending", pattern="^(pending|paid|overdue)$")


class MeetingExtractRequest(BaseModel):
    transcript: str = Field(..., min_length=5, max_length=50_000)


@router.get("/trackers")
async def get_personal_trackers(principal: AuthPrincipal = Depends(get_current_principal)):
    from jarvis.personal.trackers import personal_trackers

    return personal_trackers.get_dashboard(user_id=principal.user_id or 1)


@router.post("/habits")
async def create_habit(
    body: HabitCreateRequest, principal: AuthPrincipal = Depends(get_current_principal)
):
    from jarvis.personal.trackers import personal_trackers

    return personal_trackers.add_habit(
        user_id=principal.user_id or 1, name=body.name, cadence=body.cadence
    )


@router.post("/habits/{habit_id}/complete")
async def complete_habit(habit_id: str, principal: AuthPrincipal = Depends(get_current_principal)):
    from jarvis.personal.trackers import personal_trackers

    try:
        return personal_trackers.complete_habit(user_id=principal.user_id or 1, habit_id=habit_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/subscriptions")
async def add_subscription(
    body: SubscriptionCreateRequest, principal: AuthPrincipal = Depends(get_current_principal)
):
    from jarvis.personal.trackers import personal_trackers

    return personal_trackers.add_subscription(
        user_id=principal.user_id or 1,
        vendor=body.vendor,
        monthly_cost_usd=body.monthly_cost_usd,
        renewal_date=body.renewal_date,
        category=body.category,
    )


@router.post("/invoices")
async def add_invoice(
    body: InvoiceCreateRequest, principal: AuthPrincipal = Depends(get_current_principal)
):
    from jarvis.personal.trackers import personal_trackers

    return personal_trackers.add_invoice(
        user_id=principal.user_id or 1,
        vendor=body.vendor,
        amount_usd=body.amount_usd,
        due_date=body.due_date,
        status=body.status,
    )


@router.post("/meetings/extract")
async def extract_meeting_actions(
    body: MeetingExtractRequest, principal: AuthPrincipal = Depends(get_current_principal)
):
    from jarvis.personal.trackers import personal_trackers

    return personal_trackers.extract_meeting_actions(body.transcript)
