"""
Jarvis OS — User-Scoped Memory Manager API Routes.

Supports all 8 memory categories, strict user isolation, user viewing/editing/deletion,
and memory retention opt-out controls.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from jarvis.database.core import get_db
from jarvis.database.models import User
from jarvis.memory.memory_manager import VALID_MEMORY_CATEGORIES, MemoryManager, MemoryType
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
    return await mm.get_stats(user_id=principal.user_id, is_admin=principal.is_admin)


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
        is_admin=principal.is_admin,
    )
    return {"count": len(entries), "results": [e.to_dict() for e in entries]}


@router.get("/memory/search")
async def search_memories(
    query: str = Query(..., min_length=1),
    limit: int = Query(default=10, ge=1, le=100),
    category: str | None = None,
    project_id: str | None = None,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    mm = _get_memory()
    results = await mm.search(
        query,
        limit=limit,
        category=category,
        project_id=project_id,
        user_id=principal.user_id,
        is_admin=principal.is_admin,
    )
    return {
        "query": query,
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
            is_admin=principal.is_admin,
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
            is_admin=principal.is_admin,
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
