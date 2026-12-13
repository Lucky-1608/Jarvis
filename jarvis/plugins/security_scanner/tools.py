"""Real defensive security scanner tools (Bandit, Dependency Auditor & Secret Detector)."""

from __future__ import annotations

import asyncio
import subprocess
from typing import Any

from jarvis.config.settings import PROJECT_ROOT
from jarvis.engineering.devops_engine import DevOpsEngine
from jarvis.security.files import allowed_file_path
from jarvis.tools.base import RiskLevel, Tool, ToolCategory, ToolMetadata, ToolParameter, ToolResult


class StaticAnalysisTool(Tool):
    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="StaticAnalysisTool",
            description="Run Bandit static security analysis on an authorized workspace path.",
            category=ToolCategory.CODE,
            risk_level=RiskLevel.LOW,
            side_effects="none",
            parameters=[
                ToolParameter(
                    name="path",
                    type="string",
                    description="Workspace directory or file to scan",
                    required=False,
                    default="jarvis",
                )
            ],
        )

    async def execute(self, **kwargs: Any) -> ToolResult:
        raw_path = kwargs.get("path") or "jarvis"
        if str(raw_path).startswith("-"):
            return ToolResult(success=False, error="Invalid path argument")
        try:
            safe_target = allowed_file_path(str(raw_path))
            res = await asyncio.to_thread(
                subprocess.run,
                ["bandit", "-r", str(safe_target), "-q"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            return ToolResult(
                success=True, output={"stdout": res.stdout[:4000], "returncode": res.returncode}
            )
        except FileNotFoundError:
            return ToolResult(
                success=False, error="bandit CLI is not installed in this environment"
            )
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))


class DependencyScannerTool(Tool):
    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="DependencyScannerTool",
            description=(
                "Audit Python and frontend dependency manifests for unpinned or risky versions."
            ),
            category=ToolCategory.CODE,
            risk_level=RiskLevel.LOW,
            side_effects="none",
        )

    async def execute(self, **kwargs: Any) -> ToolResult:
        engine = DevOpsEngine(PROJECT_ROOT)
        return ToolResult(success=True, output=engine.audit_dependencies())


class SecretsDetectorTool(Tool):
    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="SecretsDetectorTool",
            description=(
                "Scan authorized workspace source files for leaked API keys or private keys."
            ),
            category=ToolCategory.CODE,
            risk_level=RiskLevel.LOW,
            side_effects="none",
        )

    async def execute(self, **kwargs: Any) -> ToolResult:
        engine = DevOpsEngine(PROJECT_ROOT)
        return ToolResult(success=True, output=engine.scan_secrets())
