"""
Jarvis OS — Universal Tool Gateway API Routes.

- GET  /api/tools            — List registered tools with full policy descriptors
- GET  /api/tools/executions — Redacted tool execution inspector history
- GET  /api/tools/mcp        — List registered MCP servers
- POST /api/tools/mcp        — Register & sync an authorized MCP server (admin)
- POST /api/tools/execute    — Policy-gated tool execution (NO self-attested confirmed=True bypass)
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from jarvis.database.core import get_db
from jarvis.database.models import ToolCallRecord
from jarvis.security.policy import policy_engine
from jarvis.server.auth import (
    AuthPrincipal,
    get_current_principal,
    require_roles,
    workspace_owner,
)
from jarvis.server.dependencies import get_brain
from jarvis.tools.base import RiskLevel
from jarvis.tools.mcp_adapter import MCPServerConfig, mcp_manager

router = APIRouter()


class ExecuteToolRequest(BaseModel):
    tool_name: str = Field(..., description="Name of the tool to execute")
    params: dict[str, Any] = Field(default_factory=dict, description="Tool parameters")
    approval_id: str | None = Field(
        default=None,
        description="Server-issued durable approval ID for medium/high-risk tools",
    )
    target_resource: str = Field(
        default="", description="Optional explicit target resource or device"
    )


class RegisterMCPServerRequest(BaseModel):
    server_id: str = Field(..., min_length=2, max_length=64, pattern="^[a-zA-Z0-9_-]+$")
    name: str = Field(..., min_length=2, max_length=120)
    endpoint_url: str = Field(..., min_length=8, max_length=512)
    allowed_tools: list[str] | None = None
    default_risk_level: str = Field(default="medium", pattern="^(low|medium|high)$")


@router.get("/tools")
async def list_tools(principal: AuthPrincipal = Depends(get_current_principal)):
    """List all registered tools with schemas, risk classifications, and policies."""
    brain = get_brain()
    tools = brain.tools.list_all()
    descriptors = []
    for meta in tools:
        tool_obj = brain.tools.get(meta.name)
        effective_risk = (
            policy_engine.classify_risk(tool_obj, {}).value
            if tool_obj is not None
            else (meta.risk_level.value if meta.risk_level else "low")
        )
        desc_dict = meta.to_descriptor()
        desc_dict["effective_risk_level"] = effective_risk
        desc_dict["revoked"] = meta.name in policy_engine._revoked_tools
        descriptors.append(desc_dict)

    return {"count": len(descriptors), "tools": descriptors}


@router.get("/tools/executions")
async def list_tool_executions(
    limit: int = 50,
    tool_name: str | None = None,
    principal: AuthPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    """Tool Execution Inspector: real redacted arguments, outputs, duration, retries, errors."""
    stmt = (
        select(ToolCallRecord)
        .order_by(desc(ToolCallRecord.created_at))
        .limit(min(200, max(1, limit)))
    )
    if not principal.is_admin and principal.user_id is not None:
        stmt = stmt.where(ToolCallRecord.user_id == principal.user_id)
    if tool_name:
        stmt = stmt.where(ToolCallRecord.tool_name == tool_name)
    res = await db.execute(stmt)
    rows = res.scalars().all()
    return {
        "count": len(rows),
        "executions": [
            {
                "id": r.id,
                "plan_id": r.plan_id,
                "step_id": r.step_id,
                "agent_id": r.agent_id,
                "tool_name": r.tool_name,
                "redacted_args": r.redacted_args,
                "output_summary": r.output_summary,
                "status": r.status,
                "risk_level": r.risk_level,
                "duration_ms": r.duration_ms,
                "retries": r.retries,
                "error": r.error,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }


@router.post("/tools/mcp/host", dependencies=[Depends(workspace_owner)])
async def local_mcp_host(
    payload: dict[str, Any], principal: AuthPrincipal = Depends(get_current_principal)
):
    """Expose an explicit read-only subset via authenticated JSON-RPC over HTTP."""
    from fastapi import Response

    from jarvis.tools.mcp_host import MCPHost
    from jarvis.tools.registry import ToolRegistry

    if payload.get("jsonrpc") != "2.0" or not isinstance(payload.get("method"), str):
        raise HTTPException(422, "Expected a JSON-RPC 2.0 request")
    brain = get_brain()
    catalog = ToolRegistry()
    for name in ("get_datetime", "structure_meeting", "build_document_outline", "review_writing"):
        tool = brain.tools.get(name)
        if tool and policy_engine.classify_risk(tool, {}) == RiskLevel.LOW:
            catalog.register(tool)

    async def execute(name: str, args: dict[str, Any], actor: AuthPrincipal) -> dict[str, Any]:
        if catalog.get(name) is None or catalog.get(name) is not brain.tools.get(name):
            raise PermissionError("Tool unavailable")
        result = await brain._executor.execute_single_tool(
            name,
            args,
            principal=actor,
            enforce_policy=True,
        )
        return result.to_dict()

    response = await MCPHost(catalog, tool_executor=execute).handle(payload, principal=principal)
    if response is None:
        return Response(status_code=204)
    return response


@router.get("/tools/mcp")
async def list_mcp_servers(principal: AuthPrincipal = Depends(get_current_principal)):
    return {"servers": mcp_manager.list_servers()}


@router.post("/tools/mcp")
async def register_mcp_server(
    body: RegisterMCPServerRequest,
    principal: AuthPrincipal = Depends(require_roles("admin")),
):
    """Register and discover tools from an authorized MCP server."""
    brain = get_brain()
    cfg = MCPServerConfig(
        server_id=body.server_id,
        name=body.name,
        endpoint_url=body.endpoint_url,
        allowed_tools=body.allowed_tools,
        default_risk_level=RiskLevel(body.default_risk_level),
    )
    mcp_manager.add_server(cfg)
    try:
        synced = await mcp_manager.sync_server_tools(body.server_id, brain.tools)
        return {"success": True, "server_id": body.server_id, "synced_tools": synced}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"MCP discovery failed: {exc}") from exc


@router.get("/tools/mcp/health")
async def mcp_health(principal: AuthPrincipal = Depends(get_current_principal)):
    """Ping every configured MCP server; unhealthy servers are reported as such."""
    return {"servers": await mcp_manager.health_check_all()}


@router.get("/tools/mcp/{server_id}/resources")
async def mcp_list_resources(
    server_id: str, principal: AuthPrincipal = Depends(get_current_principal)
):
    client = mcp_manager.get(server_id)
    if client is None:
        raise HTTPException(status_code=404, detail=f"Unknown MCP server '{server_id}'")
    try:
        return {"server_id": server_id, "resources": await client.list_resources()}
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"MCP resource discovery failed: {exc}"
        ) from exc


@router.get("/tools/mcp/{server_id}/prompts")
async def mcp_list_prompts(
    server_id: str, principal: AuthPrincipal = Depends(get_current_principal)
):
    client = mcp_manager.get(server_id)
    if client is None:
        raise HTTPException(status_code=404, detail=f"Unknown MCP server '{server_id}'")
    try:
        return {"server_id": server_id, "prompts": await client.list_prompts()}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"MCP prompt discovery failed: {exc}") from exc


class MCPResourceReadRequest(BaseModel):
    uri: str = Field(..., min_length=3, max_length=1024)


@router.post("/tools/mcp/{server_id}/resources/read")
async def mcp_read_resource(
    server_id: str,
    body: MCPResourceReadRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Read an MCP resource. Output is untrusted and labelled as such."""
    client = mcp_manager.get(server_id)
    if client is None:
        raise HTTPException(status_code=404, detail=f"Unknown MCP server '{server_id}'")
    try:
        result = await client.read_resource(body.uri)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"MCP resource read failed: {exc}") from exc
    return {"server_id": server_id, "uri": body.uri, "result": result, "untrusted": True}


class MCPPromptGetRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    arguments: dict[str, Any] = Field(default_factory=dict)


@router.post("/tools/mcp/{server_id}/prompts/get")
async def mcp_get_prompt(
    server_id: str,
    body: MCPPromptGetRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    client = mcp_manager.get(server_id)
    if client is None:
        raise HTTPException(status_code=404, detail=f"Unknown MCP server '{server_id}'")
    try:
        result = await client.get_prompt(body.name, body.arguments)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"MCP prompt fetch failed: {exc}") from exc
    return {"server_id": server_id, "prompt": body.name, "result": result, "untrusted": True}


@router.post("/tools/mcp/{server_id}/connect")
async def mcp_connect(server_id: str, principal: AuthPrincipal = Depends(require_roles("admin"))):
    """Run the MCP initialize handshake and report real negotiated capabilities."""
    try:
        info = await mcp_manager.connect(server_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"MCP initialize failed: {exc}") from exc
    return {"server_id": server_id, **{k: v for k, v in info.items() if k != "result"}}


@router.post("/tools/mcp/{server_id}/recover")
async def mcp_recover(server_id: str, principal: AuthPrincipal = Depends(require_roles("admin"))):
    """Re-handshake a dropped server; failures are reported, never hidden."""
    try:
        return await mcp_manager.recover(server_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/tools/mcp/{server_id}/cancel")
async def mcp_cancel(
    server_id: str,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Best-effort MCP cancellation notification for in-flight requests."""
    client = mcp_manager.get(server_id)
    if client is None:
        raise HTTPException(status_code=404, detail=f"Unknown MCP server '{server_id}'")
    await client.cancel_request("server-wide", "cancelled by API caller")
    return {"server_id": server_id, "cancellation": "sent"}


@router.post("/tools/execute")
async def execute_tool(
    body: ExecuteToolRequest,
    request: Request,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Execute a registered tool strictly through schema validation + central PolicyEngine."""
    brain = get_brain()
    correlation_id = getattr(request.state, "correlation_id", None)

    tool = brain.tools.get(body.tool_name)
    if tool is None:
        raise HTTPException(status_code=404, detail=f"Tool '{body.tool_name}' not found")

    try:
        validated_args = tool.metadata.validate_params(body.params)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    result = await brain._executor.execute_single_tool(
        body.tool_name,
        validated_args,
        principal=principal,
        enforce_policy=True,
        approval_id=body.approval_id,
        target_resource=body.target_resource,
        correlation_id=correlation_id,
    )
    if result.metadata.get("denied"):
        raise HTTPException(403, result.error)
    if result.metadata.get("requires_confirmation"):
        return {
            **result.to_dict(),
            "status": "awaiting_approval",
            "approval_id": result.metadata["approval_id"],
            "risk_level": result.metadata["risk_level"],
        }
    return result.to_dict()
