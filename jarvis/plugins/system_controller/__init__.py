import os
import platform

from jarvis.events.bus import EventBus
from jarvis.tools.base import Tool, ToolCategory, ToolMetadata, ToolResult
from jarvis.tools.registry import ToolRegistry


class GetSystemStatsTool(Tool):
    """Gets basic system statistics."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="get_system_stats",
            description="Get basic system information (OS, CPU architecture, etc.).",
            category=ToolCategory.SYSTEM,
            dangerous=False,
            parameters=[],
        )

    async def execute(self, **kwargs) -> ToolResult:
        try:
            stats = {
                "os": os.name,
                "system": platform.system(),
                "release": platform.release(),
                "machine": platform.machine(),
                "processor": platform.processor(),
            }
            try:
                import psutil

                stats["cpu_percent"] = psutil.cpu_percent(interval=0.1)
                mem = psutil.virtual_memory()
                stats["memory_total_gb"] = round(mem.total / (1024**3), 2)
                stats["memory_used_percent"] = mem.percent
            except ImportError:
                stats["note"] = "psutil module not installed; CPU/RAM usage not available."

            return ToolResult(success=True, output=stats)
        except Exception as e:
            return ToolResult(success=False, error=f"Error getting system stats: {str(e)}")


def setup(registry: ToolRegistry, bus: EventBus) -> None:
    """Register safe system telemetry tools (shell execution routes exclusively through
    RunCommandTool)."""
    registry.register(GetSystemStatsTool())
