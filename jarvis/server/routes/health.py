"""
Jarvis OS — Health, Liveness & Readiness API Routes.

- GET /api/health & GET /api/health/ready: Public readiness probe
- GET /api/health/live: Public liveness probe
- GET /api/health/details: Authenticated subsystem diagnostics
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from jarvis.config.settings import get_settings
from jarvis.server.auth import AuthPrincipal, require_roles
from jarvis.server.dependencies import get_brain

router = APIRouter()


@router.get("/health")
@router.get("/health/ready")
async def readiness():
    """Public readiness without subsystem details or outbound probes."""
    return {"status": "ready"}


@router.get("/health/live")
async def liveness():
    """Public liveness probe for container orchestrators."""
    return {"status": "alive"}


@router.get("/health/details")
async def health_check(
    principal: AuthPrincipal = Depends(require_roles("admin", "manager", "user", "employee")),
):
    """Protected diagnostics for Jarvis subsystems."""
    brain = get_brain()
    health = await brain.get_health()

    overall = "healthy"
    if not health.get("initialized"):
        overall = "not_initialized"
    elif any(
        not p.get("available", False)
        for p in health.get("providers", {}).values()
    ):
        overall = "degraded"

    return {
        "status": overall,
        "deployment_profile": get_settings().server.deployment_profile,
        "requested_by": principal.username,
        **health,
    }
