"""Real semantic vector search tool backed by Jarvis MemoryManager."""

from __future__ import annotations

from typing import Any

from jarvis.tools.base import RiskLevel, Tool, ToolCategory, ToolMetadata, ToolParameter, ToolResult


class VectorSearchTool(Tool):
    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="VectorSearchTool",
            description="Perform real semantic search across persisted Jarvis memory.",
            category=ToolCategory.RESEARCH,
            risk_level=RiskLevel.LOW,
            side_effects="none",
            parameters=[
                ToolParameter(name="query", type="string", description="Search query"),
                ToolParameter(name="limit", type="integer", description="Max results", required=False, default=5),
            ],
        )

    async def execute(self, **kwargs: Any) -> ToolResult:
        validated = self.metadata.validate_params(kwargs)
        try:
            from jarvis.memory.memory_manager import MemoryManager

            mm = MemoryManager()
            results = await mm.search(validated["query"], limit=validated.get("limit", 5))
            return ToolResult(
                success=True,
                output={
                    "query": validated["query"],
                    "results": [
                        {
                            "id": r.id,
                            "content": r.content,
                            "memory_type": r.memory_type,
                            "score": round(r.score, 4),
                        }
                        for r in results
                    ],
                },
            )
        except Exception as exc:
            return ToolResult(success=False, error=f"Vector search failed: {exc}")
