"""
Jarvis OS — Centralized Universal Tool Registry & Discovery Gateway.

Supports registration, collision tracking, capability/category discovery,
health checks, tool allowlists, and redacted execution record persistence.
"""

from __future__ import annotations

import secrets
from collections.abc import Generator, Sequence
from contextlib import contextmanager
from typing import Any

import structlog

from jarvis.security.audit import redact_sensitive_data
from jarvis.tools.base import RiskLevel, Tool, ToolCategory, ToolMetadata

logger = structlog.get_logger(__name__)


class ToolRegistry:
    """Central registry for all builtin, plugin, REST, MCP, and approved learned tools."""

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}
        self._disabled: set[str] = set()
        self._loading_plugin: str | None = None

    @contextmanager
    def plugin_setup(self, plugin_id: str) -> Generator[None, None, None]:
        """Attribute registrations during synchronous package startup."""
        previous = self._loading_plugin
        self._loading_plugin = plugin_id
        try:
            yield
        finally:
            self._loading_plugin = previous

    def register(self, tool: Tool, *, allow_override: bool = True) -> None:
        """Register a tool instance with collision visibility."""
        name = tool.metadata.name
        if name in self._tools:
            if not allow_override or self._loading_plugin:
                logger.info("tool_registry.skip_duplicate", name=name)
                return
            logger.warning("tool_registry.override", name=name, source=tool.metadata.source)
        if self._loading_plugin:
            tool.plugin_id = self._loading_plugin
        self._tools[name] = tool
        logger.info(
            "tool_registry.registered",
            name=name,
            category=tool.metadata.category.value,
            risk_level=tool.risk_level.value,
            source=tool.metadata.source,
        )

    def register_many(self, tools: Sequence[Tool], *, allow_override: bool = True) -> None:
        for tool in tools:
            self.register(tool, allow_override=allow_override)

    def unregister(self, name: str) -> bool:
        self._disabled.discard(name)
        return self._tools.pop(name, None) is not None

    def disable(self, name: str) -> None:
        self._disabled.add(name)

    def enable(self, name: str) -> None:
        self._disabled.discard(name)

    def is_disabled(self, name: str) -> bool:
        if name in self._disabled:
            return True
        tool = self._tools.get(name)
        if tool and tool.plugin_id:
            from jarvis.plugins.sdk import plugin_sdk

            return not plugin_sdk.is_enabled(tool.plugin_id)
        return False

    def get(self, name: str) -> Tool | None:
        if self.is_disabled(name):
            return None
        return self._tools.get(name)

    def get_by_category(self, category: ToolCategory) -> list[Tool]:
        return [
            t for name, t in self._tools.items()
            if not self.is_disabled(name) and t.metadata.category == category
        ]

    def get_by_risk(self, risk_level: RiskLevel) -> list[Tool]:
        return [
            t for name, t in self._tools.items()
            if not self.is_disabled(name) and t.risk_level == risk_level
        ]

    def list_all(self, *, include_disabled: bool = False) -> list[ToolMetadata]:
        return [
            t.metadata
            for name, t in self._tools.items()
            if include_disabled or not self.is_disabled(name)
        ]

    def list_names(self) -> list[str]:
        return [name for name in self._tools if not self.is_disabled(name)]

    def get_compact_catalog(self) -> str:
        groups: dict[str, list[str]] = {}
        for name, tool in self._tools.items():
            if self.is_disabled(name):
                continue
            cat = tool.metadata.category.value.upper()
            desc = tool.metadata.description
            if ". " in desc:
                desc = desc[: desc.index(". ") + 1]
            if len(desc) > 100:
                desc = desc[:97] + "..."
            groups.setdefault(cat, []).append(f"- {tool.metadata.name}: {desc}")

        parts: list[str] = []
        for cat in sorted(groups):
            parts.append(f"## {cat}")
            parts.extend(groups[cat])
            parts.append("")
        return "\n".join(parts)

    def to_openai_tools(
        self,
        category: ToolCategory | None = None,
        allowlist: set[str] | None = None,
    ) -> list[dict[str, Any]]:
        tools = [t for name, t in self._tools.items() if not self.is_disabled(name)]
        if category:
            tools = [t for t in tools if t.metadata.category == category]
        if allowlist is not None:
            tools = [t for t in tools if t.name in allowlist]
        return [t.metadata.to_openai_schema() for t in tools]

    async def health_check_all(self) -> dict[str, dict[str, Any]]:
        report: dict[str, dict[str, Any]] = {}
        for name, tool in self._tools.items():
            if self.is_disabled(name):
                report[name] = {"tool": name, "healthy": False, "disabled": True}
                continue
            try:
                report[name] = await tool.health_check()
            except Exception as exc:
                report[name] = {"tool": name, "healthy": False, "error": str(exc)}
        return report

    @staticmethod
    async def record_execution(
        *,
        tool_name: str,
        raw_args: dict[str, Any],
        output_summary: Any,
        status: str,
        risk_level: str,
        duration_ms: float,
        retries: int = 0,
        error: str | None = None,
        plan_id: str | None = None,
        step_id: str | None = None,
        user_id: int | None = None,
        organization_id: int | None = None,
        correlation_id: str | None = None,
        agent_id: str | None = None,
    ) -> str:
        """Persist a redacted tool execution record for the Tool Execution Inspector."""
        record_id = f"tc_{secrets.token_hex(8)}"
        try:
            from jarvis.database.core import AsyncSessionLocal
            from jarvis.database.models import ToolCallRecord

            async with AsyncSessionLocal() as session:
                session.add(
                    ToolCallRecord(
                        id=record_id,
                        plan_id=plan_id,
                        step_id=step_id,
                        user_id=user_id,
                        organization_id=organization_id,
                        correlation_id=correlation_id,
                        agent_id=agent_id,
                        tool_name=tool_name,
                        redacted_args=redact_sensitive_data(raw_args),
                        output_summary=redact_sensitive_data(output_summary),
                        status=status,
                        risk_level=risk_level,
                        duration_ms=round(duration_ms, 2),
                        retries=retries,
                        error=error,
                    )
                )
                await session.commit()
        except Exception as exc:
            logger.debug("tool_registry.record_persist_skipped", tool=tool_name, error=str(exc))
        return record_id

    @property
    def count(self) -> int:
        return len([n for n in self._tools if not self.is_disabled(n)])

    def __contains__(self, name: str) -> bool:
        return name in self._tools and not self.is_disabled(name)

    def __repr__(self) -> str:
        return f"ToolRegistry({self.count} tools)"
