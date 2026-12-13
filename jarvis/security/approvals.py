"""
Jarvis OS — Durable Human Approval Management Service.

Approval records bind:
- Authenticated user & organization
- Exact tool name
- Canonical SHA-256 digest of immutable validated arguments
- Target resource / device
- Risk classification
- Expiration timestamp
- Explicit decision & single-use atomic consumption (prevents replay and argument tampering)
"""

from __future__ import annotations

import hashlib
import json
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import structlog
from sqlalchemy import case, desc, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from jarvis.config.settings import get_settings
from jarvis.database import core as db_core
from jarvis.database.models import ApprovalRecord
from jarvis.security.audit import log_action, redact_sensitive_data

logger = structlog.get_logger(__name__)


def compute_args_sha256(
    tool_name: str,
    validated_args: dict[str, Any],
    target_resource: str = "",
) -> str:
    """Compute a deterministic SHA-256 binding over tool, validated arguments, and target."""
    canonical = json.dumps(
        {
            "tool": tool_name,
            "args": validated_args,
            "target": target_resource or "",
        },
        sort_keys=True,
        default=str,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class ApprovalService:
    """Manages durable, single-use, argument-bound human approvals."""

    async def create_request(
        self,
        *,
        user_id: int | None,
        organization_id: int | None,
        tool_name: str,
        validated_args: dict[str, Any],
        risk_level: str,
        reason: str,
        target_resource: str = "",
        plan_id: str | None = None,
        step_id: str | None = None,
        ttl_seconds: int = 900,
        correlation_id: str | None = None,
        session: AsyncSession | None = None,
    ) -> ApprovalRecord:
        approval_id = f"apr_{secrets.token_hex(10)}"
        args_hash = compute_args_sha256(tool_name, validated_args, target_resource)
        limit = get_settings().server.approval_ttl_seconds
        expires_at = datetime.now(UTC) + timedelta(seconds=min(limit, max(30, ttl_seconds)))

        record = ApprovalRecord(
            id=approval_id,
            user_id=user_id,
            organization_id=organization_id,
            plan_id=plan_id,
            step_id=step_id,
            tool_name=tool_name,
            args_sha256=args_hash,
            redacted_args=redact_sensitive_data(validated_args),
            target_resource=target_resource,
            risk_level=risk_level,
            reason=reason,
            status="pending",
            expires_at=expires_at,
        )

        async def _persist(db: AsyncSession) -> ApprovalRecord:
            db.add(record)
            await db.flush()
            await log_action(
                db,
                action="approval.requested",
                user_id=user_id,
                organization_id=organization_id,
                resource_type="approval",
                resource_id=approval_id,
                correlation_id=correlation_id,
                details={
                    "tool_name": tool_name,
                    "risk_level": risk_level,
                    "target_resource": target_resource,
                    "args_sha256": args_hash,
                },
            )
            return record

        if session is not None:
            return await _persist(session)
        async with db_core.AsyncSessionLocal() as db:
            return await _persist(db)

    async def decide(
        self,
        approval_id: str,
        *,
        decider_user_id: int | None,
        decider_role: str,
        approve: bool,
        correlation_id: str | None = None,
        session: AsyncSession | None = None,
    ) -> ApprovalRecord:
        async def _run(db: AsyncSession) -> ApprovalRecord:
            res = await db.execute(select(ApprovalRecord).where(ApprovalRecord.id == approval_id))
            rec = res.scalar_one_or_none()
            if rec is None:
                raise KeyError(f"Approval '{approval_id}' not found")

            if decider_role not in ("admin", "manager") and rec.user_id != decider_user_id:
                raise PermissionError("Not authorized to decide another user's approval request")

            now = datetime.now(UTC)
            exp = rec.expires_at
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=UTC)
            if exp <= now:
                await db.execute(
                    update(ApprovalRecord)
                    .where(
                        ApprovalRecord.id == approval_id,
                        ApprovalRecord.status == "pending",
                    )
                    .values(status="expired")
                )
                await db.commit()
                raise ValueError("Approval request has expired")

            if rec.status != "pending":
                raise ValueError(f"Approval is already in terminal/decided state '{rec.status}'")

            decided = await db.execute(
                update(ApprovalRecord)
                .where(
                    ApprovalRecord.id == approval_id,
                    ApprovalRecord.status == "pending",
                    ApprovalRecord.expires_at > now,
                )
                .execution_options(synchronize_session="fetch")
                .values(
                    status="approved" if approve else "rejected",
                    decided_by=decider_user_id,
                    decided_at=now,
                )
            )
            if decided.rowcount != 1:
                raise ValueError("Approval was already decided")
            await log_action(
                db,
                action="approval.approved" if approve else "approval.rejected",
                user_id=decider_user_id,
                organization_id=rec.organization_id,
                actor_role=decider_role,
                resource_type="approval",
                resource_id=approval_id,
                correlation_id=correlation_id,
                details={"tool_name": rec.tool_name, "risk_level": rec.risk_level},
            )
            if rec.plan_id:
                from jarvis.events.bus import get_event_bus
                from jarvis.planner.planner import load_plan

                plan = await load_plan(rec.plan_id)
                if plan and plan.metadata.get("runtime"):
                    await get_event_bus().publish_workflow(
                        plan,
                        "approval.granted" if approve else "approval.denied",
                        f"approval:{rec.id}:decision",
                        {"approval_id": rec.id, "tool": rec.tool_name},
                    )
            return rec

        if session is not None:
            return await _run(session)
        async with db_core.AsyncSessionLocal() as db:
            return await _run(db)

    async def consume_atomically(
        self,
        approval_id: str,
        *,
        actor_user_id: int | None,
        actor_role: str,
        tool_name: str,
        validated_args: dict[str, Any],
        target_resource: str = "",
        correlation_id: str | None = None,
        plan_id: str | None = None,
        step_id: str | None = None,
        organization_id: int | None = None,
        session: AsyncSession | None = None,
    ) -> tuple[bool, str]:
        """Atomically verify & consume a single-use approval bound to exact tool+args+target."""
        expected_hash = compute_args_sha256(tool_name, validated_args, target_resource)

        async def _run(db: AsyncSession) -> tuple[bool, str]:
            res = await db.execute(select(ApprovalRecord).where(ApprovalRecord.id == approval_id))
            rec = res.scalar_one_or_none()
            if rec is None:
                return False, "Approval record not found"

            if rec.user_id != actor_user_id or rec.organization_id != organization_id:
                return False, "Approval belongs to a different actor"
            if rec.plan_id != plan_id or rec.step_id != step_id:
                return False, "Approval belongs to a different workflow task"

            now = datetime.now(UTC)
            exp = rec.expires_at
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=UTC)
            if exp <= now:
                await db.execute(
                    update(ApprovalRecord)
                    .where(
                        ApprovalRecord.id == approval_id,
                        ApprovalRecord.status.in_(("approved", "pending")),
                    )
                    .values(status="expired")
                )
                await db.commit()
                return False, "Approval has expired"

            if rec.status != "approved":
                return False, f"Approval cannot be consumed in state '{rec.status}'"

            if rec.tool_name != tool_name:
                return False, "Approval tool mismatch"

            if rec.args_sha256 != expected_hash:
                await log_action(
                    db,
                    action="approval.tamper_detected",
                    user_id=actor_user_id,
                    actor_role=actor_role,
                    resource_type="approval",
                    resource_id=approval_id,
                    correlation_id=correlation_id,
                    outcome="denied",
                    details={"tool_name": tool_name},
                )
                return False, "Arguments or target changed after approval was granted"

            # Atomic compare-and-swap transition approved -> consumed
            stmt = (
                update(ApprovalRecord)
                .where(
                    ApprovalRecord.id == approval_id,
                    ApprovalRecord.status == "approved",
                    ApprovalRecord.args_sha256 == expected_hash,
                    ApprovalRecord.user_id == actor_user_id,
                    ApprovalRecord.organization_id == organization_id,
                    ApprovalRecord.plan_id == plan_id,
                    ApprovalRecord.step_id == step_id,
                    ApprovalRecord.expires_at > now,
                )
                .values(status="consumed", consumed_at=now)
                .execution_options(synchronize_session="fetch")
            )
            upd = await db.execute(stmt)
            if upd.rowcount != 1:
                await db.rollback()
                return False, "Approval already consumed (replay prevented)"

            await log_action(
                db,
                action="approval.consumed",
                user_id=actor_user_id,
                organization_id=rec.organization_id,
                actor_role=actor_role,
                resource_type="approval",
                resource_id=approval_id,
                correlation_id=correlation_id,
                details={"tool_name": tool_name},
            )
            return True, "Approval verified and consumed"

        if session is not None:
            return await _run(session)
        async with db_core.AsyncSessionLocal() as db:
            return await _run(db)

    async def list_approvals(
        self,
        *,
        user_id: int | None = None,
        is_admin: bool = False,
        organization_id: int | None = None,
        status_filter: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        async with db_core.AsyncSessionLocal() as db:
            visible_status = case(
                (
                    ApprovalRecord.status.in_(("pending", "approved"))
                    & (ApprovalRecord.expires_at <= datetime.now(UTC)),
                    "expired",
                ),
                else_=ApprovalRecord.status,
            )
            stmt = (
                select(ApprovalRecord, visible_status)
                .order_by(desc(ApprovalRecord.created_at))
                .limit(min(200, max(1, limit)))
            )
            stmt = stmt.where(ApprovalRecord.organization_id == organization_id)
            if not is_admin or organization_id is None:
                stmt = stmt.where(ApprovalRecord.user_id == user_id)
            if status_filter:
                stmt = stmt.where(visible_status == status_filter)
            res = await db.execute(stmt)
            rows = res.all()
            return [
                {
                    "id": r.id,
                    "user_id": r.user_id,
                    "plan_id": r.plan_id,
                    "step_id": r.step_id,
                    "tool_name": r.tool_name,
                    "args_sha256": r.args_sha256,
                    "redacted_args": r.redacted_args,
                    "target_resource": r.target_resource,
                    "risk_level": r.risk_level,
                    "reason": r.reason,
                    "status": status,
                    "expires_at": r.expires_at.isoformat() if r.expires_at else None,
                    "decided_at": r.decided_at.isoformat() if r.decided_at else None,
                    "consumed_at": r.consumed_at.isoformat() if r.consumed_at else None,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r, status in rows
            ]


approval_service = ApprovalService()
