"""SSRF-guarded, async-safe network port probe tool (high risk)."""

from __future__ import annotations

import asyncio
import socket
from typing import Any

from jarvis.security.network import validate_public_url
from jarvis.tools.base import RiskLevel, Tool, ToolCategory, ToolMetadata, ToolParameter, ToolResult


class NetworkScannerTool(Tool):
    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="NetworkScannerTool",
            description="Check whether specific TCP ports are open on an authorized public host.",
            category=ToolCategory.SYSTEM,
            dangerous=True,
            risk_level=RiskLevel.HIGH,
            side_effects="read_external",
            parameters=[
                ToolParameter(
                    name="host", type="string", description="Public IP address or hostname"
                ),
                ToolParameter(
                    name="ports",
                    type="string",
                    description="Comma-separated list of port numbers (e.g. '80,443').",
                    required=False,
                    default="80,443",
                ),
            ],
        )

    @staticmethod
    def _parse_ports(raw_ports: Any) -> list[int]:
        if isinstance(raw_ports, list):
            parsed = [int(p) for p in raw_ports]
        else:
            parsed = [int(p.strip()) for p in str(raw_ports).split(",") if p.strip()]
        valid = [p for p in parsed if 1 <= p <= 65535][:16]
        if not valid:
            raise ValueError("No valid TCP ports provided (1-65535)")
        return valid

    async def execute(self, **kwargs: Any) -> ToolResult:
        try:
            validated = self.metadata.validate_params(kwargs)
            host = validated["host"].strip()
            validate_public_url(f"https://{host}")
            ports = self._parse_ports(validated.get("ports", "80,443"))

            def _scan() -> list[int]:
                open_ports: list[int] = []
                for port in ports:
                    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                        s.settimeout(0.5)
                        if s.connect_ex((host, port)) == 0:
                            open_ports.append(port)
                return open_ports

            open_ports = await asyncio.to_thread(_scan)
            return ToolResult(success=True, output={"host": host, "open_ports": open_ports})
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))
