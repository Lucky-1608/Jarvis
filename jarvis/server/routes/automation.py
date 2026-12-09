"""Jarvis OS — Business Automation Studio API Routes (JWT RBAC Enforced)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from jarvis.automation.business_workflows import business_workflow_engine
from jarvis.server.auth import AuthPrincipal, get_current_principal, require_roles

router = APIRouter(prefix="/automation", tags=["Business Automation"])


class CreateWorkflowRequest(BaseModel):
    name: str = ""
    description: str = ""
    trigger_type: str = Field(default="manual", pattern="^(manual|webhook|scheduled|event)$")
    template_key: str | None = None
    definition: dict[str, Any] = Field(default_factory=dict)


class RunWorkflowRequest(BaseModel):
    payload: dict[str, Any] = Field(default_factory=dict)
    trigger_source: str = Field(default="manual")
    approval_id: str | None = None


@router.get("/templates")
async def list_templates(principal: AuthPrincipal = Depends(get_current_principal)):
    return {"templates": business_workflow_engine.list_templates()}


@router.get("/workflows")
async def list_business_workflows(
    principal: AuthPrincipal = Depends(require_roles("employee", "manager", "admin", "user")),
):
    items = await business_workflow_engine.list_workflows(principal=principal)
    return {"count": len(items), "workflows": items}


@router.post("/workflows")
async def create_business_workflow(
    body: CreateWorkflowRequest,
    principal: AuthPrincipal = Depends(require_roles("manager", "admin")),
):
    return await business_workflow_engine.create_workflow(
        name=body.name,
        description=body.description,
        trigger_type=body.trigger_type,
        definition=body.definition,
        template_key=body.template_key,
        principal=principal,
    )


@router.post("/workflows/{workflow_id}/run")
async def run_business_workflow(
    workflow_id: str,
    body: RunWorkflowRequest,
    principal: AuthPrincipal = Depends(require_roles("employee", "manager", "admin", "user")),
):
    try:
        return await business_workflow_engine.run_workflow(
            workflow_id,
            input_payload=body.payload,
            trigger_source=body.trigger_source,
            principal=principal,
            approval_id=body.approval_id,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.get("/dashboard")
async def automation_dashboard(
    principal: AuthPrincipal = Depends(require_roles("employee", "manager", "admin", "user")),
):
    return await business_workflow_engine.dashboard_summary(principal=principal)
