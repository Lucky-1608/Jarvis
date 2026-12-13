"""Workspace-jailed file manager plugin tools."""

from __future__ import annotations

from typing import Any

from jarvis.events.bus import EventBus
from jarvis.security.files import MAX_READ_BYTES, allowed_file_path
from jarvis.tools.base import RiskLevel, Tool, ToolCategory, ToolMetadata, ToolParameter, ToolResult
from jarvis.tools.registry import ToolRegistry


class ReadFileTool(Tool):
    """Reads the contents of an authorized workspace file."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="read_file",
            description="Read the text content of an authorized file within the workspace.",
            category=ToolCategory.FILE,
            risk_level=RiskLevel.LOW,
            side_effects="none",
            parameters=[
                ToolParameter(
                    name="file_path",
                    type="string",
                    description="Path to the file within the workspace.",
                )
            ],
        )

    async def execute(self, **kwargs: Any) -> ToolResult:
        file_path = kwargs.get("file_path") or kwargs.get("path")
        if not file_path:
            return ToolResult(success=False, error="No file path provided.")
        try:
            path = allowed_file_path(str(file_path))
            if not path.is_file():
                return ToolResult(success=False, error=f"File not found: {file_path}")
            if path.stat().st_size > MAX_READ_BYTES:
                return ToolResult(success=False, error="File exceeds the 1 MiB read limit.")
            return ToolResult(
                success=True, output=path.read_text(encoding="utf-8", errors="replace")
            )
        except Exception as exc:
            return ToolResult(success=False, error=f"Error reading file: {exc}")


class WriteFileTool(Tool):
    """Writes text content to an authorized workspace file (requires approval)."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="write_file",
            description="Write text content to a file inside the authorized workspace.",
            category=ToolCategory.FILE,
            dangerous=True,
            risk_level=RiskLevel.HIGH,
            side_effects="write_local",
            idempotent=True,
            parameters=[
                ToolParameter(
                    name="file_path",
                    type="string",
                    description="Path to the file within the workspace.",
                ),
                ToolParameter(
                    name="content", type="string", description="The text content to write."
                ),
            ],
        )

    async def execute(self, **kwargs: Any) -> ToolResult:
        file_path = kwargs.get("file_path") or kwargs.get("path")
        content = kwargs.get("content", "")
        if not file_path:
            return ToolResult(success=False, error="No file path provided.")
        try:
            path = allowed_file_path(str(file_path))
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(str(content), encoding="utf-8")
            return ToolResult(
                success=True,
                output=f"Successfully wrote {len(str(content))} characters to {path.name}",
            )
        except Exception as exc:
            return ToolResult(success=False, error=f"Error writing file: {exc}")


class ListDirectoryTool(Tool):
    """Lists files and folders inside an authorized workspace directory."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="list_directory",
            description="List the contents of an authorized directory within the workspace.",
            category=ToolCategory.FILE,
            risk_level=RiskLevel.LOW,
            side_effects="none",
            parameters=[
                ToolParameter(
                    name="dir_path",
                    type="string",
                    description="Directory path inside the workspace.",
                )
            ],
        )

    async def execute(self, **kwargs: Any) -> ToolResult:
        dir_path = kwargs.get("dir_path") or kwargs.get("path") or "."
        try:
            path = allowed_file_path(str(dir_path))
            if not path.is_dir():
                return ToolResult(success=False, error=f"Directory not found: {dir_path}")
            contents = [
                {
                    "name": item.name,
                    "is_dir": item.is_dir(),
                    "size_bytes": item.stat().st_size if item.is_file() else 0,
                }
                for item in sorted(path.iterdir())[:200]
            ]
            return ToolResult(success=True, output=contents)
        except Exception as exc:
            return ToolResult(success=False, error=f"Error listing directory: {exc}")


def setup(registry: ToolRegistry, bus: EventBus) -> None:
    """Register the workspace-jailed file manager tools."""
    registry.register(ReadFileTool())
    registry.register(WriteFileTool())
    registry.register(ListDirectoryTool())
