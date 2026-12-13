"""Authorized universal knowledge indexing and search API."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from jarvis.config.settings import get_settings
from jarvis.knowledge.index_engine import UniversalKnowledgeIndex
from jarvis.server.auth import AuthPrincipal, get_current_principal
from jarvis.server.dependencies import get_brain

router = APIRouter(prefix="/knowledge", tags=["Universal Knowledge"])


def _get_index(principal: AuthPrincipal) -> UniversalKnowledgeIndex:
    if (
        principal.user_id != 1 or not principal.is_admin or principal.device_id
        or get_settings().server.deployment_profile == "public_demo"
    ):
        raise HTTPException(403, "Local documents require an owner session")
    brain = get_brain()
    memory = getattr(brain, "_memory", None)
    if memory is None:
        raise HTTPException(status_code=503, detail="Memory subsystem unavailable")
    return UniversalKnowledgeIndex(memory)


class IndexRequest(BaseModel):
    directory: str = Field(default=".", max_length=2048)
    project_id: str = Field(..., min_length=1, max_length=80)


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=500)
    project_id: str = Field(..., min_length=1, max_length=80)
    limit: int = Field(default=20, ge=1, le=100)
    source: str | None = Field(default=None, max_length=80)
    suffix: str | None = Field(default=None, max_length=20)


@router.post("/index")
async def index_directory(
    body: IndexRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    index = _get_index(principal)
    try:
        return await index.index_directory(
            body.directory,
            project_id=body.project_id,
            user_id=principal.user_id,
            organization_id=principal.organization_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Knowledge indexing failed") from exc


@router.post("/search")
async def search_knowledge(
    body: SearchRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    index = _get_index(principal)
    return await index.search(
        body.query,
        project_id=body.project_id,
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        is_admin=principal.is_admin,
        limit=body.limit,
        source=body.source,
        suffix=body.suffix,
    )
