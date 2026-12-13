"""
Jarvis OS — Model Context Protocol (MCP) Client Platform.

Implements the client half of MCP over HTTP JSON-RPC 2.0 (or a pluggable
transport for deterministic tests):

- lifecycle: ``initialize`` handshake, ``ping``, connection state and recovery
- tools: ``tools/list`` and ``tools/call``, wrapped as Jarvis ``Tool`` objects
- resources: ``resources/list`` and ``resources/read``
- prompts: ``prompts/list`` and ``prompts/get``
- cancellation: ``notifications/cancelled`` best-effort notification
- bounded retry with backoff for transient transport failures

All remote output is treated as untrusted data. Sensitive tools remain gated by
the Jarvis policy engine when wrapped into the registry.
"""

from __future__ import annotations

import asyncio
import json
import secrets
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

import httpx
import structlog

from jarvis.config.settings import get_settings
from jarvis.security.network import validate_public_url
from jarvis.tools.base import RiskLevel, Tool, ToolCategory, ToolMetadata, ToolParameter, ToolResult
from jarvis.tools.registry import ToolRegistry

logger = structlog.get_logger(__name__)

MCPTransport = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]

PROTOCOL_VERSION = "2024-11-05"
CLIENT_INFO = {"name": "jarvis-os", "version": "1.0.0"}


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
    max_attempts: int = 2


class MCPClient:
    """JSON-RPC 2.0 client covering tools, resources, prompts and lifecycle."""

    def __init__(
        self,
        config: MCPServerConfig,
        *,
        transport: MCPTransport | None = None,
    ) -> None:
        self.config = config
        self._transport = transport
        self.connected = False
        self.connected_at: float | None = None
        self.last_error: str = ""
        self.protocol_version: str = ""
        self.server_info: dict[str, Any] = {}
        self.capabilities: dict[str, Any] = {}

    # -- Transport ----------------------------------------------------------

    async def _send(self, payload: dict[str, Any]) -> dict[str, Any]:
        last_exc: Exception | None = None
        # The server may have completed a tool even when its response was lost.
        safe_to_retry = payload["method"] in {
            "initialize",
            "ping",
            "tools/list",
            "resources/list",
            "prompts/list",
        }
        attempts = max(1, min(3, self.config.max_attempts)) if safe_to_retry else 1
        for attempt in range(1, attempts + 1):
            try:
                if self._transport is not None:
                    async with asyncio.timeout(self.config.timeout_s):
                        return await self._transport(payload)
                if not self.config.allow_private_network:
                    validate_public_url(self.config.endpoint_url)
                async with httpx.AsyncClient(
                    timeout=self.config.timeout_s, trust_env=False
                ) as client:
                    resp = await client.post(
                        self.config.endpoint_url,
                        json=payload,
                        headers={"Content-Type": "application/json", **self.config.headers},
                    )
                    resp.raise_for_status()
                    return resp.json() if "id" in payload else {}
            except Exception as exc:  # transport-level failure, retry bounded
                last_exc = exc
                if attempt < attempts:
                    await asyncio.sleep(0.05 * attempt)
        self.connected = False
        self.connected_at = None
        raise ConnectionError(
            f"MCP transport failed for '{self.config.server_id}' ({type(last_exc).__name__})"
        ) from last_exc

    async def _rpc(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = {
            "jsonrpc": "2.0",
            "id": f"mcp_{secrets.token_hex(6)}",
            "method": method,
            "params": params or {},
        }
        try:
            data = await self._send(payload)
        except Exception as exc:
            self.last_error = str(exc)
            raise
        if (
            not isinstance(data, dict)
            or data.get("jsonrpc") != "2.0"
            or data.get("id") != payload["id"]
            or ("error" in data) == ("result" in data)
            or not isinstance(data.get("error", data.get("result")), dict)
        ):
            self.connected = False
            self.connected_at = None
            self.last_error = "Invalid MCP response envelope or request ID"
            raise ValueError(self.last_error)
        if "error" in data:
            err = data["error"]
            msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
            self.last_error = msg
            raise RuntimeError(f"MCP error ({method}): {msg}")
        self.last_error = ""
        return data.get("result") or {}

    async def _notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        """Best-effort JSON-RPC notification (no id, no response expected)."""
        await self._send({"jsonrpc": "2.0", "method": method, "params": params or {}})

    # -- Lifecycle ----------------------------------------------------------

    async def initialize(self) -> dict[str, Any]:
        result = await self._rpc(
            "initialize",
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"roots": {}, "sampling": {}},
                "clientInfo": CLIENT_INFO,
            },
        )
        self.protocol_version = str(result.get("protocolVersion") or PROTOCOL_VERSION)
        self.server_info = dict(result.get("serverInfo") or {})
        self.capabilities = dict(result.get("capabilities") or {})
        self.connected = True
        self.connected_at = time.time()
        try:
            await self._notify("notifications/initialized", {})
        except Exception:  # some servers do not accept notifications over HTTP
            pass
        return result

    async def ping(self) -> bool:
        try:
            await self._rpc("ping")
            return True
        except Exception:
            return False

    async def cancel_request(self, request_id: str, reason: str = "cancelled by caller") -> None:
        try:
            await self._notify(
                "notifications/cancelled", {"requestId": request_id, "reason": reason}
            )
        except Exception as exc:
            logger.debug(
                "mcp.cancel_notification_failed", server=self.config.server_id, error=str(exc)
            )

    # -- Tools --------------------------------------------------------------

    async def list_tools(self) -> list[dict[str, Any]]:
        res = await self._rpc("tools/list")
        tools = res.get("tools") or []
        if self.config.allowed_tools is not None:
            allowed = set(self.config.allowed_tools)
            tools = [t for t in tools if t.get("name") in allowed]
        return tools

    async def call_tool(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if self.config.allowed_tools is not None and tool_name not in self.config.allowed_tools:
            raise PermissionError(f"MCP tool '{tool_name}' is not on the allowlist")
        return await self._rpc("tools/call", {"name": tool_name, "arguments": arguments})

    # -- Resources ----------------------------------------------------------

    async def list_resources(self) -> list[dict[str, Any]]:
        res = await self._rpc("resources/list")
        return list(res.get("resources") or [])

    async def read_resource(self, uri: str) -> dict[str, Any]:
        return await self._rpc("resources/read", {"uri": uri})

    # -- Prompts ------------------------------------------------------------

    async def list_prompts(self) -> list[dict[str, Any]]:
        res = await self._rpc("prompts/list")
        return list(res.get("prompts") or [])

    async def get_prompt(
        self, name: str, arguments: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        return await self._rpc("prompts/get", {"name": name, "arguments": arguments or {}})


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
            side_effects=(
                "write_external"
                if client.config.default_risk_level != RiskLevel.LOW
                else "read_external"
            ),
            idempotent=False,
            max_retries=0,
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
                metadata={
                    "mcp_server": self._client.config.server_id,
                    "remote_tool": self._remote_name,
                },
                untrusted_data=True,
            )
        except PermissionError as exc:
            return ToolResult(success=False, error=str(exc), untrusted_data=True)
        except Exception as exc:
            return ToolResult(success=False, error=f"MCP call failed: {exc}", untrusted_data=True)


class MCPManager:
    """Manages MCP servers, lifecycle recovery and tool/resource discovery."""

    def __init__(self) -> None:
        self._clients: dict[str, MCPClient] = {}

    def add_server(
        self, config: MCPServerConfig, *, transport: MCPTransport | None = None
    ) -> MCPClient:
        client = MCPClient(config, transport=transport)
        self._clients[config.server_id] = client
        return client

    def get(self, server_id: str) -> MCPClient | None:
        return self._clients.get(server_id)

    def remove_server(self, server_id: str) -> bool:
        return self._clients.pop(server_id, None) is not None

    def list_servers(self) -> list[dict[str, Any]]:
        return [
            {
                "server_id": sid,
                "name": client.config.name,
                "endpoint_url": client.config.endpoint_url,
                "default_risk_level": client.config.default_risk_level.value,
                "allowed_tools": client.config.allowed_tools,
                "connected": client.connected,
                "protocol_version": client.protocol_version,
                "server_info": client.server_info,
                "capabilities": client.capabilities,
                "last_error": client.last_error,
            }
            for sid, client in self._clients.items()
        ]

    def load_servers_from_json(self, raw: str) -> list[str]:
        """Load non-secret server definitions from ``JARVIS_MCP_SERVERS``.

        Credentials are never accepted from this JSON; per-server headers must
        already exist in the environment and are referenced by name only.
        """
        loaded: list[str] = []
        text = str(raw or "").strip()
        if not text:
            return loaded
        try:
            entries = json.loads(text)
        except json.JSONDecodeError as exc:
            logger.warning("mcp.config_invalid_json", error=str(exc))
            return loaded
        if not isinstance(entries, list):
            return loaded
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            try:
                server_id = str(entry["server_id"])
                config = MCPServerConfig(
                    server_id=server_id,
                    name=str(entry.get("name") or server_id),
                    endpoint_url=str(entry["endpoint_url"]),
                    allow_private_network=bool(entry.get("allow_private_network", False)),
                    default_risk_level=RiskLevel(str(entry.get("risk_level", "medium"))),
                    allowed_tools=entry.get("allowed_tools"),
                    timeout_s=float(entry.get("timeout_s", 20.0)),
                )
            except (KeyError, ValueError) as exc:
                logger.warning("mcp.config_entry_invalid", error=str(exc))
                continue
            self.add_server(config)
            loaded.append(server_id)
        return loaded

    async def connect(self, server_id: str) -> dict[str, Any]:
        client = self._clients.get(server_id)
        if client is None:
            raise KeyError(f"Unknown MCP server: {server_id}")
        result = await client.initialize()
        return {
            "server_id": server_id,
            "connected": client.connected,
            "protocol_version": client.protocol_version,
            "server_info": client.server_info,
            "capabilities": client.capabilities,
            "result": result,
        }

    async def recover(self, server_id: str) -> dict[str, Any]:
        """Re-run the handshake after a dropped connection; never hides failure."""
        client = self._clients.get(server_id)
        if client is None:
            raise KeyError(f"Unknown MCP server: {server_id}")
        client.connected = False
        try:
            info = await self.connect(server_id)
            return {"recovered": True, **info}
        except Exception as exc:
            client.last_error = str(exc)
            return {"recovered": False, "server_id": server_id, "error": str(exc)}

    async def health_check_all(self) -> list[dict[str, Any]]:
        report: list[dict[str, Any]] = []
        for sid, client in self._clients.items():
            healthy = await client.ping()
            report.append(
                {
                    "server_id": sid,
                    "healthy": healthy,
                    "connected": client.connected,
                    "last_error": client.last_error,
                }
            )
        return report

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

        # Remove tools this server no longer advertises so discovery is idempotent.
        prefix = f"mcp_{server_id}_"
        keep = set(registered)
        for name in registry.list_names():
            if name.startswith(prefix) and name not in keep:
                registry.unregister(name)
        logger.info("mcp.tools_synced", server_id=server_id, count=len(registered))
        return registered


def _default_manager() -> MCPManager:
    manager = MCPManager()
    try:
        manager.load_servers_from_json(get_settings().mcp_servers)
    except Exception as exc:  # never block startup on a malformed optional config
        logger.warning("mcp.settings_unavailable", error=str(exc))
    return manager


mcp_manager = _default_manager()
