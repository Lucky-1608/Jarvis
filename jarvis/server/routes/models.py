"""
Jarvis OS — Model Gateway Management & Telemetry API Routes.

Displays real provider health, capabilities, request counts, errors,
circuit-breaker states, RPM availability, and measured latency.
Never exposes provider credentials.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from jarvis.config.settings import get_settings
from jarvis.database.core import get_db
from jarvis.database.models import ProviderUsageRecord
from jarvis.server.auth import AuthPrincipal, get_current_principal
from jarvis.server.dependencies import get_brain

router = APIRouter(prefix="/models", tags=["Models"])


@router.get("/providers")
async def list_providers(principal: AuthPrincipal = Depends(get_current_principal)):
    """Return configured providers, capabilities, fallback chain, and runtime metrics."""
    settings = get_settings()
    brain = get_brain()
    router_inst = brain._router
    metrics = router_inst.get_metrics() if router_inst else {}
    return {
        "primary_provider": settings.effective_ai_primary_provider,
        "fallback_chain": settings.effective_ai_fallback_providers,
        "vision_provider": settings.effective_vision_provider,
        "vision_model": settings.effective_vision_model,
        "rate_limit_rpm": settings.server.rate_limit_rpm,
        "local_first_privacy": settings.server.local_first_privacy,
        "providers": metrics,
    }


@router.get("/health")
async def providers_health(principal: AuthPrincipal = Depends(get_current_principal)):
    """Probe real health of all active providers."""
    brain = get_brain()
    if not brain._router:
        return {"providers": {}}
    health = await brain._router.health_check()
    return {
        "providers": {
            name: {
                "available": h.available,
                "latency_ms": round(h.latency_ms, 1),
                "model": h.model,
                "cooldown_remaining": h.cooldown_remaining,
                "error": h.error,
            }
            for name, h in health.items()
        }
    }


@router.get("/usage")
async def providers_usage(
    limit: int = 50,
    principal: AuthPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    """Return recent persisted provider usage records."""
    stmt = (
        select(ProviderUsageRecord)
        .order_by(desc(ProviderUsageRecord.created_at))
        .limit(min(200, max(1, limit)))
    )
    if not principal.is_admin and principal.user_id is not None:
        stmt = stmt.where(ProviderUsageRecord.user_id == principal.user_id)
    res = await db.execute(stmt)
    rows = res.scalars().all()
    return {
        "usage": [
            {
                "id": r.id,
                "provider": r.provider,
                "model": r.model,
                "capability": r.capability,
                "prompt_tokens": r.prompt_tokens,
                "completion_tokens": r.completion_tokens,
                "total_tokens": r.total_tokens,
                "latency_ms": r.latency_ms,
                "success": r.success,
                "error_code": r.error_code,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    }


@router.get("/capabilities")
async def provider_capabilities(principal: AuthPrincipal = Depends(get_current_principal)):
    """Declared capability matrix, configured endpoints and effective RPM caps."""
    brain = get_brain()
    if not brain._router:
        return {"providers": {}}
    return brain._router.get_capability_matrix()


@router.get("/discover")
async def discover_models(principal: AuthPrincipal = Depends(get_current_principal)):
    """Discover configured and live-queried models across providers."""
    brain = get_brain()
    if not brain._router:
        return {"models": {}}
    models = await brain._router.discover_models()
    return {"models": models}


@router.get("/budget")
async def model_budget(principal: AuthPrincipal = Depends(get_current_principal)):
    """Return daily token/cost budget status."""
    brain = get_brain()
    if not brain._router:
        return {"budget_enforced": False}
    return brain._router.get_budget_status()
