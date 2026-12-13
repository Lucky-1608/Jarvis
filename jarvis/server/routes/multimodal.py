"""
Jarvis OS — Unified Multimodal Center API Routes (Theme 11).

GET  /api/multimodal/capabilities
POST /api/multimodal/ingest
GET  /api/multimodal/{session_id}
POST /api/multimodal/{session_id}/correct
POST /api/multimodal/{session_id}/execute
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from jarvis.multimodal.pipeline import get_multimodal_pipeline
from jarvis.server.auth import AuthPrincipal, get_current_principal
from jarvis.server.dependencies import get_brain

router = APIRouter(prefix="/multimodal", tags=["Multimodal"])


class MultimodalIngestRequest(BaseModel):
    modality: str = Field(
        "text", description="text | image | document | audio | screenshot | camera"
    )
    text: str | None = Field(default=None, max_length=20_000)
    filename: str | None = Field(default=None, max_length=256)
    content_b64: str | None = Field(default=None, max_length=15_000_000)
    document_text: str | None = Field(default=None, max_length=50_000)
    caption_hint: str | None = Field(default=None, max_length=4_000)
    opt_in_confirmed: bool = Field(
        default=False,
        description="Explicit user opt-in required for camera or microphone inputs.",
    )
    response_modality: str = Field(default="text", description="text | audio")


class MultimodalCorrectRequest(BaseModel):
    corrected_text: str | None = Field(default=None, max_length=20_000)
    corrected_goal: str | None = Field(default=None, max_length=500)
    requirements: list[str] | None = None
    deadlines: list[str] | None = None


class MultimodalExecuteRequest(BaseModel):
    response_modality: str | None = Field(default=None, description="text | audio")


@router.get("/capabilities")
async def multimodal_capabilities(
    _principal: AuthPrincipal = Depends(get_current_principal),
):
    """Return real offline/cloud speech, vision, and opt-in sensor capabilities."""
    return get_multimodal_pipeline().capabilities()


@router.post("/ingest")
async def ingest_multimodal(
    req: MultimodalIngestRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Stages 1-4: Accept, validate, extract structured understanding, return editable preview."""
    pipeline = get_multimodal_pipeline()
    try:
        session = await pipeline.ingest(
            modality=req.modality,
            user_id=principal.user_id,
            org_id=principal.organization_id,
            text=req.text,
            filename=req.filename,
            content_b64=req.content_b64,
            document_text=req.document_text,
            caption_hint=req.caption_hint,
            opt_in_confirmed=req.opt_in_confirmed,
            response_modality=req.response_modality,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return session.to_dict()


@router.get("/{session_id}")
async def get_multimodal_session(
    session_id: str,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    session = get_multimodal_pipeline().get_session(
        session_id, principal.user_id, is_admin=principal.is_admin
    )
    if session is None:
        raise HTTPException(status_code=404, detail="Multimodal session not found")
    return session.to_dict()


@router.post("/{session_id}/correct")
async def correct_multimodal(
    session_id: str,
    req: MultimodalCorrectRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Stage 5: Apply user corrections to JARVIS's extracted understanding."""
    try:
        session = get_multimodal_pipeline().correct_understanding(
            session_id=session_id,
            user_id=principal.user_id,
            is_admin=principal.is_admin,
            corrected_text=req.corrected_text,
            corrected_goal=req.corrected_goal,
            requirements=req.requirements,
            deadlines=req.deadlines,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return session.to_dict()


@router.post("/{session_id}/execute")
async def execute_multimodal(
    session_id: str,
    req: MultimodalExecuteRequest | None = None,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Stages 6-9: Generate plan, call authorized tools, verify results, respond with fallback."""
    brain = get_brain()
    try:
        return await get_multimodal_pipeline().execute_session(
            session_id=session_id,
            user_id=principal.user_id,
            org_id=principal.organization_id,
            role=principal.role,
            is_admin=principal.is_admin,
            principal=principal,
            brain=brain,
            response_modality=req.response_modality if req else None,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
