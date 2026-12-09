"""
Jarvis OS — Model Context Protocol (MCP) Client Adapter.

Discovers and invokes permitted MCP tools over HTTP JSON-RPC 2.0 (or pluggable
transport for deterministic testing), wrapping each MCP tool into Jarvis's
standardized `Tool` contract with schema validation and policy risk tagging.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

import httpx
import structlog

from jarvis.security.network import validate_public_url
from jarvis.tools.base import RiskLevel, Tool, ToolCategory, ToolMetadata, ToolParameter, ToolResult
from jarvis.tools.registry import ToolRegistry

logger = structlog.get_logger(__name__)

MCPTransport = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]


@dataclass
class MCPServerConfig:
    """Configuration for a registered MCP server."""

    server_id: str
    name: str
    endpoint_url: str
    allow_private_network: bool = False
    headers: dict[str, str] = field(default_factory=dict)
    default_risk_level: RiskLevel = RiskLevel.MEDIUM
    allowed_tools: list[str] | None = None
    timeout_s: float = 20.0


class MCPClient:
    """JSON-RPC 2.0 client for MCP `tools/list` and `tools/call`."""

    def __init__(
        self,
        config: MCPServerConfig,
        *,
        transport: MCPTransport | None = None,
    ) -> None:
        self.config = config
        self._transport = transport

    async def _rpc(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = {
            "jsonrpc": "2.0",
            "id": f"mcp_{secrets.token_hex(6)}",
            "method": method,
            "params": params or {},
        }
        if self._transport is not None:
            data = await self._transport(payload)
        else:
            if not self.config.allow_private_network:
                validate_public_url(self.config.endpoint_url)
            async with httpx.AsyncClient(timeout=self.config.timeout_s, trust_env=False) as client:
                resp = await client.post(
                    self.config.endpoint_url,
                    json=payload,
                    headers={"Content-Type": "application/json", **self.config.headers},
                )
                resp.raise_for_status()
                data = resp.json()

        if "error" in data and data["error"]:
            err = data["error"]
            msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
            raise RuntimeError(f"MCP error ({method}): {msg}")
        return data.get("result") or {}

    async def list_tools(self) -> list[dict[str, Any]]:
        res = await self._rpc("tools/list")
        tools = res.get("tools") or []
        if self.config.allowed_tools is not None:
            allowed = set(self.config.allowed_tools)
            tools = [t for t in tools if t.get("name") in allowed]
        return tools

    async def call_tool(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        return await self._rpc("tools/call", {"name": tool_name, "arguments": arguments})


class MCPProxyTool(Tool):
    """Wraps a discovered MCP tool into Jarvis's Tool interface."""

    def __init__(self, client: MCPClient, tool_spec: dict[str, Any]) -> None:
        self._client = client
        self._remote_name = str(tool_spec["name"])
        self._full_name = f"mcp_{client.config.server_id}_{self._remote_name}"
        input_schema = tool_spec.get("inputSchema") or {}
        properties = input_schema.get("properties") or {}
        required_set = set(input_schema.get("required") or [])
        params = [
            ToolParameter(
                name=pname,
                type=str(pspec.get("type", "string")),
                description=str(pspec.get("description", "")),
                required=pname in required_set,
                enum=pspec.get("enum"),
            )
            for pname, pspec in properties.items()
        ]
        self._meta = ToolMetadata(
            name=self._full_name,
            description=str(tool_spec.get("description", f"MCP tool {self._remote_name}")),
            category=ToolCategory.MCP,
            parameters=params,
            risk_level=client.config.default_risk_level,
            timeout_s=client.config.timeout_s,
            side_effects="write_external" if client.config.default_risk_level != RiskLevel.LOW else "read_external",
            idempotent=False,
            source=f"mcp:{client.config.server_id}",
        )

    @property
    def metadata(self) -> ToolMetadata:
        return self._meta

    async def execute(self, **params: Any) -> ToolResult:
        try:
            validated = self._meta.validate_params(params)
            result = await self._client.call_tool(self._remote_name, validated)
            is_err = bool(result.get("isError", False))
            return ToolResult(
                success=not is_err,
                output=result.get("content", result),
                error=str(result.get("content")) if is_err else None,
                metadata={"mcp_server": self._client.config.server_id, "remote_tool": self._remote_name},
                untrusted_data=True,
            )
        except Exception as exc:
            return ToolResult(success=False, error=f"MCP call failed: {exc}")


class MCPManager:
    """Manages registered MCP servers and synchronizes discovered tools into ToolRegistry."""

    def __init__(self) -> None:
        self._clients: dict[str, MCPClient] = {}

    def add_server(self, config: MCPServerConfig, *, transport: MCPTransport | None = None) -> MCPClient:
        client = MCPClient(config, transport=transport)
        self._clients[config.server_id] = client
        return client

    def list_servers(self) -> list[dict[str, Any]]:
        return [
            {
                "server_id": sid,
                "name": client.config.name,
                "endpoint_url": client.config.endpoint_url,
                "default_risk_level": client.config.default_risk_level.value,
                "allowed_tools": client.config.allowed_tools,
            }
            for sid, client in self._clients.items()
        ]

    async def sync_server_tools(self, server_id: str, registry: ToolRegistry) -> list[str]:
        client = self._clients.get(server_id)
        if client is None:
            raise KeyError(f"Unknown MCP server: {server_id}")
        specs = await client.list_tools()
        registered: list[str] = []
        for spec in specs:
            proxy = MCPProxyTool(client, spec)
            registry.register(proxy)
            registered.append(proxy.name)
        logger.info("mcp.tools_synced", server_id=server_id, count=len(registered))
        return registered


mcp_manager = MCPManager()
