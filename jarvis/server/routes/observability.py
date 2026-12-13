"""Jarvis OS — Observability, Execution Logs, System Diagnostics & Self-Healing API."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from jarvis.monitoring.observability import (
    observability_service,
    self_evaluation_engine,
    self_healing_service,
)
from jarvis.server.auth import AuthPrincipal, get_current_principal, require_roles
from jarvis.server.dependencies import get_brain

router = APIRouter(prefix="/observability", tags=["Observability"])


@router.get("/logs")
async def execution_logs(
    limit: int = Query(default=60, ge=1, le=200),
    tool_name: str | None = None,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    return await observability_service.get_execution_logs(
        limit=limit,
        user_id=principal.user_id,
        is_admin=principal.is_admin,
        organization_id=principal.organization_id,
        tool_name=tool_name,
    )


@router.get("/system")
async def system_metrics(principal: AuthPrincipal = Depends(get_current_principal)):
    return observability_service.get_system_metrics()


@router.get("/diagnostics")
async def diagnostics_report(principal: AuthPrincipal = Depends(get_current_principal)):
    return await self_healing_service.diagnose(brain=get_brain())


@router.post("/self-heal")
async def trigger_self_heal(principal: AuthPrincipal = Depends(require_roles("admin"))):
    return await self_healing_service.heal(brain=get_brain())


@router.get("/self-eval")
async def self_evaluation_report(principal: AuthPrincipal = Depends(get_current_principal)):
    return await self_evaluation_engine.evaluate(
        user_id=principal.user_id,
        organization_id=principal.organization_id,
    )
