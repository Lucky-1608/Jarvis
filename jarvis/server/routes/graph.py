"""Jarvis OS — Authenticated Knowledge Graph API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from jarvis.server.auth import AuthPrincipal, get_current_principal, workspace_owner
from jarvis.server.dependencies import get_brain

router = APIRouter(
    prefix="/graph", tags=["Knowledge Graph"], dependencies=[Depends(workspace_owner)]
)


async def _build(operation):
    try:
        return await operation
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except (RuntimeError, OSError) as exc:
        raise HTTPException(503, "Graph extraction unavailable or failed") from exc


def _get_graph(project_name: str):
    brain = get_brain()
    registry = getattr(brain, "_graph_registry", None)
    if not registry:
        raise HTTPException(status_code=503, detail="Knowledge graph registry not available")
    graph = registry.get_graph(project_name)
    if not graph:
        raise HTTPException(status_code=404, detail=f"Project '{project_name}' not found")
    return graph


class BuildRequest(BaseModel):
    project_name: str
    directory: str = "."


@router.post("/build")
async def build_graph(req: BuildRequest, principal: AuthPrincipal = Depends(get_current_principal)):
    graph = _get_graph(req.project_name)
    result = await _build(graph.build(req.directory))
    return {"status": "ok", **result}


@router.get("/query")
async def query_graph(
    project_name: str = Query(...),
    q: str = Query(...),
    limit: int = Query(10, ge=1, le=100),
    principal: AuthPrincipal = Depends(get_current_principal),
):
    graph = _get_graph(project_name)
    results = graph.search_entities(q, limit=limit)
    return {"query": q, "results": results}


@router.get("/explain/{entity}")
async def explain_entity(
    entity: str,
    project_name: str = Query(...),
    principal: AuthPrincipal = Depends(get_current_principal),
):
    graph = _get_graph(project_name)
    result = graph.explain(entity)
    if not result:
        raise HTTPException(status_code=404, detail=f"Entity '{entity}' not found")
    return result


@router.get("/path")
async def find_path(
    project_name: str = Query(...),
    source: str = Query(...),
    target: str = Query(...),
    principal: AuthPrincipal = Depends(get_current_principal),
):
    graph = _get_graph(project_name)
    result = graph.find_path(source, target)
    if not result:
        raise HTTPException(status_code=404, detail="No path found")
    return {"source": source, "target": target, "path": result}


@router.get("/stats")
async def graph_stats(
    project_name: str = Query(...),
    principal: AuthPrincipal = Depends(get_current_principal),
):
    graph = _get_graph(project_name)
    return graph.get_stats()


class AddProjectRequest(BaseModel):
    project_name: str
    directory: str


@router.post("/project")
async def add_project(
    req: AddProjectRequest, principal: AuthPrincipal = Depends(get_current_principal)
):
    brain = get_brain()
    registry = getattr(brain, "_graph_registry", None)
    if not registry:
        raise HTTPException(status_code=503, detail="Knowledge graph registry not available")
    await _build(registry.add_project(req.project_name, req.directory))
    return {"status": "ok", "project_name": req.project_name}


@router.get("/projects")
async def list_projects(principal: AuthPrincipal = Depends(get_current_principal)):
    brain = get_brain()
    registry = getattr(brain, "_graph_registry", None)
    if not registry:
        return {"projects": []}
    if hasattr(registry, "list_projects"):
        projects = registry.list_projects()
    elif hasattr(registry, "projects"):
        projects = list(registry.get_projects())
    else:
        projects = []
    return {"projects": projects}
