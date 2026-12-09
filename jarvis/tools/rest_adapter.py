"""
Jarvis OS — Safe REST API Tool Adapter.

Wraps external REST endpoints as validated Jarvis Tools with SSRF validation,
parameter substitution, server-only credential injection, and timeout bounds.
"""

from __future__ import annotations

from typing import Any

import httpx

from jarvis.security.network import validate_public_url
from jarvis.tools.base import RiskLevel, Tool, ToolCategory, ToolMetadata, ToolParameter, ToolResult


class RESTApiTool(Tool):
    """Configurable SSRF-protected REST API tool."""

    def __init__(
        self,
        *,
        name: str,
        description: str,
        url_template: str,
        method: str = "GET",
        parameters: list[ToolParameter] | None = None,
        headers: dict[str, str] | None = None,
        risk_level: RiskLevel | None = None,
        timeout_s: float = 15.0,
        allow_private_network: bool = False,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._url_template = url_template
        self._method = method.upper()
        self._headers = headers or {}
        self._allow_private_network = allow_private_network
        self._http_client = http_client
        derived_risk = risk_level or (
            RiskLevel.LOW if self._method in ("GET", "HEAD") else RiskLevel.MEDIUM
        )
        self._meta = ToolMetadata(
            name=name,
            description=description,
            category=ToolCategory.WEB,
            parameters=parameters or [],
            risk_level=derived_risk,
            timeout_s=timeout_s,
            side_effects="read_external" if self._method == "GET" else "write_external",
            idempotent=self._method in ("GET", "HEAD", "PUT", "DELETE"),
            source="rest_adapter",
        )

    @property
    def metadata(self) -> ToolMetadata:
        return self._meta

    async def execute(self, **params: Any) -> ToolResult:
        try:
            validated = self._meta.validate_params(params)
            url = self._url_template.format(**validated)
            if not self._allow_private_network:
                validate_public_url(url)

            if self._http_client is not None:
                resp = await self._http_client.request(
                    self._method,
                    url,
                    headers=self._headers,
                    params=validated if self._method == "GET" else None,
                    json=validated if self._method != "GET" else None,
                )
            else:
                async with httpx.AsyncClient(
                    timeout=self._meta.timeout_s,
                    follow_redirects=False,
                    trust_env=False,
                ) as client:
                    resp = await client.request(
                        self._method,
                        url,
                        headers=self._headers,
                        params=validated if self._method == "GET" else None,
                        json=validated if self._method != "GET" else None,
                    )

            resp.raise_for_status()
            try:
                body: Any = resp.json()
            except Exception:
                body = resp.text[:4000]
            return ToolResult(
                success=True,
                output={"status_code": resp.status_code, "data": body},
                untrusted_data=True,
            )
        except Exception as exc:
            return ToolResult(success=False, error=f"REST call failed: {exc}")
