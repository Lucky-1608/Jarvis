"""Jarvis OS — Deep Research Lab API Routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from jarvis.research.engine import ResearchEngine
from jarvis.server.auth import AuthPrincipal, get_current_principal
from jarvis.server.dependencies import get_brain

router = APIRouter(prefix="/research", tags=["Research Lab"])


class DocumentInput(BaseModel):
    title: str
    content: str
    ref: str = ""


class ResearchQueryRequest(BaseModel):
    query: str = Field(..., min_length=3, max_length=2000)
    documents: list[DocumentInput] = Field(default_factory=list)
    enable_web: bool = Field(default=True)
    follow_up_session_id: str | None = None


def _get_engine() -> ResearchEngine:
    try:
        brain = get_brain()
        return ResearchEngine(router=getattr(brain, "_router", None), memory=getattr(brain, "_memory", None))
    except Exception:
        return ResearchEngine()


@router.post("/run")
async def run_research(
    body: ResearchQueryRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    engine = _get_engine()
    return await engine.deep_research(
        body.query,
        documents=[d.model_dump() for d in body.documents],
        enable_web=body.enable_web,
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        follow_up_session_id=body.follow_up_session_id,
    )


@router.get("/sessions")
async def list_research_sessions(
    limit: int = 30,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    engine = _get_engine()
    sessions = await engine.list_sessions(user_id=principal.user_id, is_admin=principal.is_admin, limit=limit)
    return {"count": len(sessions), "sessions": sessions}


@router.get("/sessions/{session_id}")
async def get_research_session(
    session_id: str,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    engine = _get_engine()
    data = await engine.get_session(session_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Research session not found")
    return data


@router.get("/sessions/{session_id}/export.md")
async def export_research_markdown(
    session_id: str,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    engine = _get_engine()
    data = await engine.get_session(session_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Research session not found")
    return PlainTextResponse(data["report_markdown"], media_type="text/markdown")
