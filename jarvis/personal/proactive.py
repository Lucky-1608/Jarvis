"""Opt-in observations and durable in-app recommendations."""

import asyncio
import hashlib
from contextlib import asynccontextmanager
from datetime import UTC, datetime

import structlog
from sqlalchemy.exc import IntegrityError

from jarvis.database import core
from jarvis.database.models import ProactiveSubscription, ScheduledJob, WorkflowEvent
from jarvis.events.bus import Event, get_event_bus
from jarvis.personal.service import personal_service

logger = structlog.get_logger(__name__)

OBSERVATIONS = {
    "deadline.upcoming": "Review the upcoming deadline.",
    "calendar.changed": "Review the change to your calendar.",
    "workflow.failed": "Review what failed and decide whether to try again.",
    "project.status_changed": "Review the new project status.",
    "email.received": "Review the incoming message.",
    "github.changed": "Review the GitHub update.",
    "system.health_changed": "Review the system health change.",
    "business.exception": "Review the business exception.",
    "analytics.anomaly": "Review the data behind the unusual result.",
}


def subscription_key(user_id, org_id, event_type):
    return f"{org_id}:{user_id}:{event_type}"


async def configure_subscription(principal, event_type: str, enabled: bool) -> None:
    if event_type not in OBSERVATIONS:
        raise ValueError("Unknown observation type")
    key = subscription_key(principal.user_id, principal.organization_id, event_type)
    async with core.AsyncSessionLocal() as db:
        row = await db.get(ProactiveSubscription, key)
        if row:
            row.enabled = enabled
        else:
            db.add(
                ProactiveSubscription(
                    id=key,
                    user_id=principal.user_id,
                    organization_id=principal.organization_id,
                    event_type=event_type,
                    enabled=enabled,
                )
            )
        await db.commit()


async def observe(
    event_type: str,
    event_id: str,
    user_id: int,
    org_id: int | None,
    summary: str,
) -> bool:
    """Accept an owner-authorized event once and enqueue an in-app recommendation atomically."""
    key = subscription_key(user_id, org_id, event_type)
    fingerprint = hashlib.sha256(f"{key}:{event_id}".encode()).hexdigest()
    job_id = f"observe_{fingerprint[:40]}"
    async with core.AsyncSessionLocal() as db:
        subscription = await db.get(ProactiveSubscription, key)
        if not subscription or not subscription.enabled:
            return False
        job = ScheduledJob(
            id=job_id,
            idempotency_key=fingerprint,
            user_id=user_id,
            organization_id=org_id,
            next_run_at=datetime.now(UTC),
            job_type="recommendation",
            title=OBSERVATIONS[event_type],
            payload={
                "message": f"{summary[:1000]}\n{OBSERVATIONS[event_type]}",
                "subscription": key,
                "observation": event_type,
                "event_reference": event_id,
            },
        )
        row = WorkflowEvent(
            event_key=f"observation:{fingerprint}",
            workflow_id=job.id,
            user_id=user_id,
            organization_id=org_id,
            correlation_id=fingerprint,
            type="observation.received",
            payload={"observation": event_type, "reference": event_id},
        )
        db.add_all([job, row])
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
            if await db.get(ScheduledJob, job_id):
                return False
            raise
    await get_event_bus().publish(
        Event(
            type=row.type,
            id=str(row.id),
            data=row.payload,
            user_id=user_id,
            organization_id=org_id,
        )
    )
    return True


@asynccontextmanager
async def run_personal_jobs():
    stopping = asyncio.Event()

    async def poll():
        while not stopping.is_set():
            try:
                await personal_service.process_due_jobs()
            except Exception:
                logger.exception("personal.scheduled_job_failed")
            try:
                await asyncio.wait_for(stopping.wait(), timeout=10)
            except TimeoutError:
                pass

    task = asyncio.create_task(poll())
    try:
        yield
    finally:
        stopping.set()
        await task
