"""
Jarvis OS — Trust Center, Approvals, Receipts, Audit & Emergency Controls API.

Endpoints:
- GET  /api/trust/approvals
- POST /api/trust/approvals/{approval_id}/approve
- POST /api/trust/approvals/{approval_id}/reject
- GET  /api/trust/receipts
- GET  /api/trust/audit
- GET  /api/trust/emergency/status
- POST /api/trust/emergency/pause
- POST /api/trust/emergency/resume
- POST /api/trust/emergency/revoke-tool
- POST /api/trust/emergency/restore-tool
- POST /api/trust/emergency/cancel-plan/{plan_id}
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from jarvis.database.core import get_db
from jarvis.database.models import (
    ApprovalRecord,
    AuditLog,
    ExecutionPlanRecord,
    ToolCallRecord,
    VerificationReceipt,
)
from jarvis.security.approvals import approval_service
from jarvis.security.audit import log_action
from jarvis.security.policy import policy_engine
from jarvis.server.auth import AuthPrincipal, get_current_principal, require_roles

router = APIRouter(prefix="/trust", tags=["Trust & Safety"])


class ToolGovernanceRequest(BaseModel):
    tool_name: str = Field(..., min_length=1, max_length=120)
    reason: str = Field(default="")


async def authorize_decision(approval_id: str, principal: AuthPrincipal) -> None:
    if principal.device_id or principal.role in ("demo", "viewer"):
        raise HTTPException(403, "Use an authorized user session to decide an approval")
    from jarvis.database import core

    async with core.AsyncSessionLocal() as db:
        row = await db.get(ApprovalRecord, approval_id)
    if not row or row.organization_id != principal.organization_id or (
        row.user_id != principal.user_id and principal.role not in ("admin", "manager")
    ):
        raise HTTPException(404, "Approval not found")


@router.get("/approvals")
async def list_approvals(
    status: str | None = None,
    limit: int = 50,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """List approval requests scoped to the caller (or all for admin/manager)."""
    items = await approval_service.list_approvals(
        user_id=principal.user_id,
        is_admin=principal.role in ("admin", "manager"),
        organization_id=principal.organization_id,
        status_filter=status,
        limit=limit,
    )
    return {"count": len(items), "approvals": items}


@router.post("/approvals/{approval_id}/approve")
async def approve_request(
    approval_id: str,
    request: Request,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Grant explicit single-use human approval for a pending action."""
    await authorize_decision(approval_id, principal)
    try:
        rec = await approval_service.decide(
            approval_id,
            decider_user_id=principal.user_id,
            decider_role=principal.role,
            approve=True,
            correlation_id=getattr(request.state, "correlation_id", None),
        )
        return {
            "approval_id": rec.id,
            "status": rec.status,
            "tool_name": rec.tool_name,
            "args_sha256": rec.args_sha256,
            "expires_at": rec.expires_at.isoformat() if rec.expires_at else None,
        }
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/approvals/{approval_id}/reject")
async def reject_request(
    approval_id: str,
    request: Request,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Reject a pending approval request."""
    await authorize_decision(approval_id, principal)
    try:
        rec = await approval_service.decide(
            approval_id,
            decider_user_id=principal.user_id,
            decider_role=principal.role,
            approve=False,
            correlation_id=getattr(request.state, "correlation_id", None),
        )
        return {"approval_id": rec.id, "status": rec.status}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/receipts")
async def list_receipts(
    limit: int = 50,
    principal: AuthPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    """List durable execution verification receipts."""
    stmt = (
        select(VerificationReceipt)
        .order_by(desc(VerificationReceipt.created_at))
        .limit(min(200, max(1, limit)))
    )
    # Receipts predate tenant IDs. Use the authoritative call or plan, and
    # scope older unattached receipts to the exact actor.
    call = select(ToolCallRecord.id).where(
        ToolCallRecord.organization_id == principal.organization_id
    )
    plan = select(ExecutionPlanRecord.id).where(
        ExecutionPlanRecord.organization_id == principal.organization_id
    )
    stmt = stmt.where(
        VerificationReceipt.tool_call_id.in_(call)
        | (VerificationReceipt.tool_call_id.is_(None) & VerificationReceipt.plan_id.in_(plan))
        | (VerificationReceipt.tool_call_id.is_(None) & VerificationReceipt.plan_id.is_(None)
           & (VerificationReceipt.user_id == principal.user_id))
    )
    if not principal.is_admin or principal.organization_id is None:
        stmt = stmt.where(VerificationReceipt.user_id == principal.user_id)
    res = await db.execute(stmt)
    rows = res.scalars().all()
    return {
        "count": len(rows),
        "receipts": [
            {
                "id": r.id,
                "plan_id": r.plan_id,
                "tool_call_id": r.tool_call_id,
                "action_type": r.action_type,
                "status": r.status,
                "independent_check": r.independent_check,
                "evidence": r.evidence,
                "integrity_hash": r.integrity_hash,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }


@router.get("/audit")
async def list_audit_logs(
    limit: int = 100,
    action: str | None = None,
    principal: AuthPrincipal = Depends(require_roles("admin", "manager")),
    db: AsyncSession = Depends(get_db),
):
    """List persistent redacted security and execution audit logs."""
    stmt = select(AuditLog).order_by(desc(AuditLog.timestamp)).limit(min(500, max(1, limit)))
    stmt = stmt.where(AuditLog.organization_id == principal.organization_id)
    if principal.organization_id is None:
        stmt = stmt.where(AuditLog.user_id == principal.user_id)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    res = await db.execute(stmt)
    rows = res.scalars().all()
    return {
        "count": len(rows),
        "events": [
            {
                "id": r.id,
                "user_id": r.user_id,
                "actor_role": r.actor_role,
                "action": r.action,
                "resource_type": r.resource_type,
                "resource_id": r.resource_id,
                "correlation_id": r.correlation_id,
                "outcome": r.outcome,
                "details": r.details,
                "timestamp": r.timestamp.isoformat() if r.timestamp else None,
            }
            for r in rows
        ],
    }


@router.get("/emergency/status")
async def emergency_status(principal: AuthPrincipal = Depends(get_current_principal)):
    return policy_engine.emergency_status()


@router.post("/emergency/pause")
async def emergency_pause(
    request: Request,
    principal: AuthPrincipal = Depends(require_roles("admin", "manager")),
    db: AsyncSession = Depends(get_db),
):
    policy_engine.pause_autonomous_execution()
    await log_action(
        db,
        action="emergency.global_pause",
        user_id=principal.user_id,
        actor_role=principal.role,
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    return policy_engine.emergency_status()


@router.post("/emergency/resume")
async def emergency_resume(
    request: Request,
    principal: AuthPrincipal = Depends(require_roles("admin", "manager")),
    db: AsyncSession = Depends(get_db),
):
    policy_engine.resume_autonomous_execution()
    await log_action(
        db,
        action="emergency.global_resume",
        user_id=principal.user_id,
        actor_role=principal.role,
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    return policy_engine.emergency_status()


@router.post("/emergency/revoke-tool")
async def emergency_revoke_tool(
    body: ToolGovernanceRequest,
    request: Request,
    principal: AuthPrincipal = Depends(require_roles("admin", "manager")),
    db: AsyncSession = Depends(get_db),
):
    policy_engine.revoke_tool(body.tool_name)
    await log_action(
        db,
        action="emergency.tool_revoked",
        user_id=principal.user_id,
        actor_role=principal.role,
        resource_type="tool",
        resource_id=body.tool_name,
        correlation_id=getattr(request.state, "correlation_id", None),
        details={"reason": body.reason},
    )
    return policy_engine.emergency_status()


@router.post("/emergency/restore-tool")
async def emergency_restore_tool(
    body: ToolGovernanceRequest,
    request: Request,
    principal: AuthPrincipal = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
):
    policy_engine.restore_tool(body.tool_name)
    await log_action(
        db,
        action="emergency.tool_restored",
        user_id=principal.user_id,
        actor_role=principal.role,
        resource_type="tool",
        resource_id=body.tool_name,
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    return policy_engine.emergency_status()


@router.post("/emergency/cancel-plan/{plan_id}")
async def emergency_cancel_plan(
    plan_id: str,
    request: Request,
    principal: AuthPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    from jarvis.planner.planner import load_plan
    from jarvis.server.dependencies import get_brain
    from jarvis.team.runtime import owned_by

    plan = await load_plan(plan_id)
    if not plan or not owned_by(plan, principal):
        raise HTTPException(404, "Workflow not found")
    await get_brain()._orchestrator.cancel(plan)
    await log_action(
        db,
        action="emergency.plan_cancelled",
        user_id=principal.user_id,
        actor_role=principal.role,
        resource_type="plan",
        resource_id=plan_id,
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    return {"plan_id": plan_id, "status": "cancelled"}
