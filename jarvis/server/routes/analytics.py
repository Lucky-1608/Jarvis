"""Jarvis OS — Analytics Studio API Routes (Read-Only CSV & SQL Analytics)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from jarvis.analytics.engine import analytics_engine
from jarvis.server.auth import AuthPrincipal, get_current_principal

router = APIRouter(prefix="/analytics", tags=["Analytics Studio"])


class AnalyzeCSVRequest(BaseModel):
    dataset_name: str = Field(..., min_length=1, max_length=200)
    csv_text: str = Field(..., min_length=5, max_length=5_000_000)
    question: str = Field(default="", max_length=1000)
    custom_sql: str | None = Field(default=None, max_length=4000)


@router.post("/analyze")
async def analyze_csv(
    body: AnalyzeCSVRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    try:
        return await analytics_engine.analyze_csv(
            dataset_name=body.dataset_name,
            csv_text=body.csv_text,
            question=body.question,
            custom_sql=body.custom_sql,
            user_id=principal.user_id,
            organization_id=principal.organization_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/artifacts")
async def list_analytics_artifacts(
    limit: int = 30,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    items = await analytics_engine.list_artifacts(
        user_id=principal.user_id,
        is_admin=principal.is_admin,
        limit=limit,
    )
    return {"count": len(items), "artifacts": items}
