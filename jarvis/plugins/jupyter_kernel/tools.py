"""Sandboxed code execution placeholder — in-process exec() is strictly prohibited."""

from __future__ import annotations

from typing import Any

from jarvis.tools.base import RiskLevel, Tool, ToolCategory, ToolMetadata, ToolParameter, ToolResult


class JupyterExecutionTool(Tool):
    """Prohibited in-process exec replacement; requires an isolated container sandbox."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="JupyterExecutionTool",
            description="Code execution is prohibited in-process and requires an isolated sandbox.",
            category=ToolCategory.CODE,
            dangerous=True,
            risk_level=RiskLevel.PROHIBITED,
            side_effects="code_exec",
            idempotent=False,
            parameters=[
                ToolParameter(
                    name="code", type="string", description="Python code (disabled in-process)"
                )
            ],
        )

    async def execute(self, **kwargs: Any) -> ToolResult:
        return ToolResult(
            success=False,
            error=(
                "In-process arbitrary Python execution is prohibited for security. Use "
                "approved isolated test runners."
            ),
        )
