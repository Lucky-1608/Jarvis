"""Jarvis OS — Deep Research Lab API Routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from jarvis.research.engine import ResearchEngine
from jarvis.server.auth import AuthPrincipal, get_current_principal, workspace_owner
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
    enable_synthesis: bool = False
    project_id: str | None = Field(default=None, min_length=1, max_length=80)
    include_graph: bool = False
    follow_up_session_id: str | None = None


def _get_engine() -> ResearchEngine:
    try:
        brain = get_brain()
        return ResearchEngine(
            router=getattr(brain, "_router", None), memory=getattr(brain, "_memory", None)
        )
    except Exception:
        return ResearchEngine()


@router.post("/run")
async def run_research(
    body: ResearchQueryRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    engine = _get_engine()
    graph = None
    if body.include_graph:
        await workspace_owner(principal)
        registry = getattr(get_brain(), "_graph_registry", None)
        if (
            not body.project_id
            or not registry
            or not (graph := registry.get_graph(body.project_id))
        ):
            raise HTTPException(404, "Graph project not found")
    if body.follow_up_session_id and not await engine.get_session(
        body.follow_up_session_id,
        user_id=principal.user_id,
        organization_id=principal.organization_id,
    ):
        raise HTTPException(404, "Research session not found")
    return await engine.deep_research(
        body.query,
        documents=[d.model_dump() for d in body.documents],
        enable_web=body.enable_web,
        enable_synthesis=body.enable_synthesis,
        project_id=body.project_id,
        graph=graph,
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
    sessions = await engine.list_sessions(
        user_id=principal.user_id, organization_id=principal.organization_id, limit=limit
    )
    return {"count": len(sessions), "sessions": sessions}


@router.get("/sessions/{session_id}")
async def get_research_session(
    session_id: str,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    engine = _get_engine()
    data = await engine.get_session(
        session_id,
        user_id=principal.user_id,
        organization_id=principal.organization_id,
    )
    if data is None:
        raise HTTPException(status_code=404, detail="Research session not found")
    return data


@router.get("/sessions/{session_id}/export.md")
async def export_research_markdown(
    session_id: str,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    engine = _get_engine()
    data = await engine.get_session(
        session_id,
        user_id=principal.user_id,
        organization_id=principal.organization_id,
    )
    if data is None:
        raise HTTPException(status_code=404, detail="Research session not found")
    return PlainTextResponse(data["report_markdown"], media_type="text/markdown")


class BookmarkRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    url_or_ref: str = Field(..., min_length=1, max_length=512)
    collection: str = Field(default="general", max_length=80)
    notes: str = Field(default="", max_length=2000)


class UniversalSearchRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=500)
    project_id: str | None = None


@router.get("/bookmarks")
async def list_bookmarks(
    collection: str | None = None,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    engine = _get_engine()
    if engine._memory is None:
        return {"count": 0, "bookmarks": []}
    results = await engine._memory.get_recent(
        limit=100,
        category="semantic",
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        strict_scope=True,
    )
    bookmarks = [
        {
            "id": e.id,
            "content": e.content,
            "collection": (e.metadata or {}).get("collection", "general"),
            "url_or_ref": (e.metadata or {}).get("url_or_ref", ""),
            "title": (e.metadata or {}).get("title", ""),
        }
        for e in results
        if (e.metadata or {}).get("kind") == "research_bookmark"
        and (not collection or (e.metadata or {}).get("collection") == collection)
    ]
    return {"count": len(bookmarks), "bookmarks": bookmarks}


@router.post("/bookmarks")
async def add_bookmark(
    body: BookmarkRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    engine = _get_engine()
    if engine._memory is None:
        raise HTTPException(status_code=503, detail="Memory subsystem unavailable")
    ids = await engine._memory.store(
        f"Bookmark [{body.collection}] {body.title}: {body.url_or_ref}\n{body.notes}".strip(),
        category="semantic",
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        metadata={
            "kind": "research_bookmark",
            "collection": body.collection,
            "title": body.title,
            "url_or_ref": body.url_or_ref,
        },
        chunk=False,
    )
    return {"saved": bool(ids), "ids": ids}


@router.post("/search-all")
async def universal_personal_search(
    body: UniversalSearchRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Search authorized personal memory, past research sessions, and workspace code."""
    from jarvis.config.settings import get_settings
    from jarvis.engineering.coding_engine import CodingEngine
    from jarvis.security.files import allowed_file_path

    engine = _get_engine()
    mem_hits = []
    if engine._memory is not None:
        res = await engine._memory.search(
            body.query,
            limit=8,
            project_id=body.project_id,
            user_id=principal.user_id,
            organization_id=principal.organization_id,
            strict_scope=True,
        )
        mem_hits = [
            {
                "id": r.entry.id,
                "content": r.entry.content[:300],
                "score": r.score,
                "category": r.entry.category,
            }
            for r in res
        ]

    sessions = await engine.list_sessions(
        user_id=principal.user_id, organization_id=principal.organization_id, limit=30
    )
    q_low = body.query.lower()
    session_hits = [s for s in sessions if q_low in str(s.get("query", "")).lower()][:8]

    code_hits = []
    if (
        principal.user_id == 1
        and principal.is_admin
        and not principal.device_id
        and get_settings().server.deployment_profile != "public_demo"
        and not body.project_id
    ):
        code_hits = CodingEngine(allowed_file_path(".")).search_code_evidence(
            body.query, max_hits=10
        )
    if body.project_id:
        # Historical research sessions have no project column.
        session_hits = []
    return {
        "query": body.query,
        "memories": mem_hits,
        "research_sessions": session_hits,
        "code_hits": code_hits,
    }
