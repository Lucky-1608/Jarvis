"""
Jarvis OS — Health API Routes.

GET /api/health returns readiness. GET /api/health/details probes the subsystems.
"""

from __future__ import annotations

from fastapi import APIRouter

from jarvis.server.dependencies import get_brain

router = APIRouter()


@router.get("/health")
async def readiness():
    """Public readiness without subsystem details or outbound probes."""
    return {"status": "ready"}


@router.get("/health/details")
async def health_check():
    """
    Check the health of all Jarvis subsystems.

    Returns status for:
    - Brain (core orchestrator)
    - AI providers (OpenCode)
    - Memory system
    - Tool registry
    """
    brain = get_brain()
    health = await brain.get_health()

    # Determine overall status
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
        **health,
    }


@router.get("/system/stats")
async def system_stats():
    """
    Get dynamic system metrics for HUD System Matrix.
    """
    from jarvis.monitoring.daemon import get_system_metrics

    return get_system_metrics()

