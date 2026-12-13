"""
Jarvis OS — User-Scoped Memory Manager API Routes.

Supports all 8 memory categories, strict user isolation, user viewing/editing/deletion,
and memory retention opt-out controls.
"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from jarvis.database.core import get_db
from jarvis.database.models import User
from jarvis.memory.memory_manager import VALID_MEMORY_CATEGORIES, MemoryManager
from jarvis.server.auth import AuthPrincipal, get_current_principal
from jarvis.server.dependencies import get_brain

router = APIRouter()


def _get_memory() -> MemoryManager:
    try:
        brain = get_brain()
        if getattr(brain, "_memory", None) is not None:
            return brain._memory
    except Exception:
        pass
    return MemoryManager()


class StoreMemoryRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=10000)
    memory_type: str = Field(default="semantic")
    category: str | None = Field(default=None)
    importance: float = Field(default=0.5, ge=0.0, le=1.0)
    project_id: str | None = None
    source_trust: str = Field(default="trusted_user")


class UpdateMemoryRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=10000)
    category: str | None = None


class RetentionPreferenceRequest(BaseModel):
    memory_retention_enabled: bool


@router.get("/memory/stats")
async def memory_stats(principal: AuthPrincipal = Depends(get_current_principal)):
    mm = _get_memory()
    return await mm.get_stats(
        user_id=principal.user_id,
        is_admin=False,
        organization_id=principal.organization_id,
        strict_scope=True,
    )


@router.get("/memory/recent")
async def recent_memories(
    limit: int = Query(default=20, ge=1, le=200),
    category: str | None = None,
    project_id: str | None = None,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    mm = _get_memory()
    entries = await mm.get_recent(
        limit=limit,
        category=category,
        project_id=project_id,
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        strict_scope=True,
    )
    return {"count": len(entries), "results": [e.to_dict() for e in entries]}


@router.get("/memory/search")
async def search_memories(
    query: str = Query(..., min_length=1),
    limit: int = Query(default=10, ge=1, le=100),
    category: str | None = None,
    project_id: str | None = None,
    project_ids: list[str] | None = Query(default=None),
    mode: str = Query(default="hybrid", pattern="^(hybrid|vector|keyword)$"),
    include_expired: bool = False,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    mm = _get_memory()
    if include_expired:
        raise HTTPException(403, "Expired memory cannot be retrieved")
    results = await mm.search(
        query,
        limit=limit,
        category=category,
        project_id=project_id,
        project_ids=project_ids,
        mode=mode,
        include_expired=include_expired,
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        strict_scope=True,
    )
    return {
        "query": query,
        "mode": mode,
        "count": len(results),
        "results": [{**r.entry.to_dict(), "score": r.score} for r in results],
    }


@router.post("/memory")
async def store_memory(
    body: StoreMemoryRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    mm = _get_memory()
    try:
        ids = await mm.store(
            content=body.content,
            memory_type=body.memory_type,
            category=body.category,
            importance=body.importance,
            project_id=body.project_id,
            user_id=principal.user_id,
            organization_id=principal.organization_id,
            source_trust=body.source_trust,
        )
        return {"stored": bool(ids), "ids": ids, "categories": sorted(VALID_MEMORY_CATEGORIES)}
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.put("/memory/{memory_id}")
async def update_memory(
    memory_id: str,
    body: UpdateMemoryRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    mm = _get_memory()
    try:
        ok = await mm.update_memory(
            memory_id,
            body.content,
            user_id=principal.user_id,
            organization_id=principal.organization_id,
            strict_scope=True,
            category=body.category,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    if not ok:
        raise HTTPException(status_code=404, detail="Memory not found")
    return {"updated": True, "id": memory_id}


@router.delete("/memory/{memory_id}")
async def delete_memory(
    memory_id: str,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    mm = _get_memory()
    try:
        ok = await mm.delete_memory(
            memory_id,
            user_id=principal.user_id,
            organization_id=principal.organization_id,
            strict_scope=True,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    if not ok:
        raise HTTPException(status_code=404, detail="Memory not found")
    return {"deleted": True, "id": memory_id}


@router.put("/memory/preferences/retention")
async def set_retention_preference(
    body: RetentionPreferenceRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    if principal.user_id is None:
        raise HTTPException(status_code=400, detail="Authenticated user required")
    user = await db.get(User, principal.user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    user.memory_retention_enabled = body.memory_retention_enabled
    await db.commit()
    return {"user_id": user.id, "memory_retention_enabled": user.memory_retention_enabled}


@router.get("/memory/export")
async def export_memories_route(
    format: str = Query(default="json", pattern="^(json|markdown)$"),
    project_id: str | None = None,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    mm = _get_memory()
    return await mm.export_memories(
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        project_id=project_id,
        fmt=format,
        strict_scope=True,
    )


@router.get("/memory/{memory_id}/history")
async def memory_history(
    memory_id: str,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Recorded provenance/version chain for one memory."""
    mm = _get_memory()
    try:
        history = await mm.get_history(
            memory_id,
            user_id=principal.user_id,
            is_admin=False,
            organization_id=principal.organization_id,
            strict_scope=True,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    if history is None:
        raise HTTPException(status_code=404, detail="Memory not found")
    return history


class CompressRequest(BaseModel):
    category: str = Field(default="conversation")
    project_id: str | None = None
    max_items: int = Field(default=40, ge=4, le=200)
    min_items: int = Field(default=4, ge=2, le=50)
    retention_days: int = Field(default=30, ge=1, le=365)


@router.post("/memory/compress")
async def compress_memories_route(
    body: CompressRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    if principal.user_id is None:
        raise HTTPException(status_code=400, detail="Authenticated user required")
    mm = _get_memory()
    return await mm.compress_memories(
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        category=body.category,
        project_id=body.project_id,
        max_items=body.max_items,
        min_items=body.min_items,
        retention_days=body.retention_days,
    )


class ConsolidateRequest(BaseModel):
    category: str = Field(default="episodic")
    project_id: str | None = None


@router.post("/memory/consolidate")
async def consolidate_memories_route(
    body: ConsolidateRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    if principal.user_id is None:
        raise HTTPException(status_code=400, detail="Authenticated user required")
    mm = _get_memory()
    return await mm.consolidate_memories(
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        category=body.category,
        project_id=body.project_id,
    )


class ContradictionRequest(BaseModel):
    statement: str = Field(..., min_length=3, max_length=4000)
    category: str | None = None
    project_id: str | None = None


@router.post("/memory/contradictions")
async def check_contradictions_route(
    body: ContradictionRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    mm = _get_memory()
    hits = await mm.detect_contradictions(
        body.statement,
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        category=body.category,
        project_id=body.project_id,
    )
    return {"count": len(hits), "contradictions": hits}


class ExperienceCreateRequest(BaseModel):
    kind: str = Field(
        default="correction", pattern="^(outcome|correction|decision|error_pattern|convention)$"
    )
    subject: str = Field(..., min_length=2, max_length=240)
    summary: str = Field(..., min_length=2, max_length=4000)
    outcome: str = Field(default="corrected")
    project_id: str | None = None


@router.get("/memory/experience")
async def list_experience_route(
    kind: str | None = None,
    project_id: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = Query(default=40, ge=1, le=200),
    principal: AuthPrincipal = Depends(get_current_principal),
):
    from jarvis.memory.experience import experience_engine

    items = await experience_engine.list_experiences(
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        project_id=project_id,
        kind=kind,
        since=since,
        until=until,
        limit=limit,
    )
    summary = await experience_engine.summarize_performance(
        user_id=principal.user_id,
        organization_id=principal.organization_id,
    )
    return {"count": len(items), "experiences": items, "summary": summary}


@router.get("/memory/experience/timeline")
async def experience_timeline_route(
    project_id: str | None = None,
    days: int = Query(default=14, ge=1, le=365),
    principal: AuthPrincipal = Depends(get_current_principal),
):
    from jarvis.memory.experience import experience_engine

    return await experience_engine.timeline(
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        project_id=project_id,
        days=days,
    )


@router.get("/memory/experience/snapshot")
async def experience_snapshot_route(
    project_id: str | None = None,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    from jarvis.memory.experience import experience_engine

    return await experience_engine.snapshot(
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        project_id=project_id,
    )


@router.get("/memory/experience/export")
async def experience_export_route(
    project_id: str | None = None,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    from jarvis.memory.experience import experience_engine

    return await experience_engine.export_experiences(
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        project_id=project_id,
    )


class ExperienceDeleteRequest(BaseModel):
    project_id: str | None = None
    confirm: bool = Field(default=False)


@router.delete("/memory/experience/{experience_id}")
async def delete_experience_route(
    experience_id: str,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    from jarvis.memory.experience import experience_engine

    try:
        deleted = await experience_engine.delete_experience(
            experience_id,
            user_id=principal.user_id,
            is_admin=False,
            organization_id=principal.organization_id,
            strict_scope=True,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="Experience record not found")
    return {"deleted": True, "id": experience_id}


@router.post("/memory/experience/purge")
async def delete_experience_scope_route(
    body: ExperienceDeleteRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    from jarvis.memory.experience import experience_engine

    if not body.confirm:
        raise HTTPException(status_code=400, detail="Set confirm=true to delete experience records")
    try:
        removed = await experience_engine.delete_scope(
            user_id=principal.user_id,
            organization_id=principal.organization_id,
            project_id=body.project_id,
            is_admin=False,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return {"deleted": removed, "project_id": body.project_id}


@router.post("/memory/experience")
async def record_experience_route(
    body: ExperienceCreateRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    from jarvis.memory.experience import experience_engine

    return await experience_engine.record(
        kind=body.kind,
        subject=body.subject,
        summary=body.summary,
        outcome=body.outcome,
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        project_id=body.project_id,
    )


class SnapshotCreateRequest(BaseModel):
    label: str = Field(default="Manual Checkpoint", min_length=1, max_length=200)
    project_id: str | None = None


@router.get("/memory/snapshots")
async def list_snapshots_route(
    project_id: str | None = None,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    from jarvis.memory.time_travel import time_travel_memory

    if principal.user_id is None:
        raise HTTPException(status_code=400, detail="Authenticated user required")
    items = await time_travel_memory.list_snapshots(
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        project_id=project_id,
    )
    return {"count": len(items), "snapshots": items}


@router.post("/memory/snapshots")
async def create_snapshot_route(
    body: SnapshotCreateRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    from jarvis.memory.time_travel import time_travel_memory

    if principal.user_id is None:
        raise HTTPException(status_code=400, detail="Authenticated user required")
    return await time_travel_memory.create_snapshot(
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        project_id=body.project_id,
        label=body.label,
    )


@router.post("/memory/snapshots/{snapshot_id}/restore")
async def restore_snapshot_route(
    snapshot_id: str,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    from jarvis.memory.time_travel import time_travel_memory

    if principal.user_id is None:
        raise HTTPException(status_code=400, detail="Authenticated user required")
    try:
        return await time_travel_memory.restore_snapshot(
            snapshot_id,
            user_id=principal.user_id,
            memory_manager=_get_memory(),
            organization_id=principal.organization_id,
            strict_scope=True,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


class DigitalTwinUpdateRequest(BaseModel):
    opt_in_enabled: bool | None = None
    display_name: str | None = None
    working_hours: dict | None = None
    communication_preferences: dict | None = None
    coding_conventions: dict | None = None
    routines: list[dict] | None = None


@router.get("/memory/digital-twin")
async def get_digital_twin_route(principal: AuthPrincipal = Depends(get_current_principal)):
    from jarvis.memory.digital_twin import digital_twin_service

    if principal.user_id is None:
        raise HTTPException(status_code=400, detail="Authenticated user required")
    return await digital_twin_service.get_profile(user_id=principal.user_id)


@router.put("/memory/digital-twin")
async def update_digital_twin_route(
    body: DigitalTwinUpdateRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    from jarvis.memory.digital_twin import digital_twin_service

    if principal.user_id is None:
        raise HTTPException(status_code=400, detail="Authenticated user required")
    return await digital_twin_service.upsert_profile(
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        opt_in_enabled=body.opt_in_enabled,
        display_name=body.display_name,
        working_hours=body.working_hours,
        communication_preferences=body.communication_preferences,
        coding_conventions=body.coding_conventions,
        routines=body.routines,
    )


@router.delete("/memory/digital-twin")
async def delete_digital_twin_route(principal: AuthPrincipal = Depends(get_current_principal)):
    from jarvis.memory.digital_twin import digital_twin_service

    if principal.user_id is None:
        raise HTTPException(status_code=400, detail="Authenticated user required")
    deleted = await digital_twin_service.delete_profile(user_id=principal.user_id)
    return {"deleted": deleted}
