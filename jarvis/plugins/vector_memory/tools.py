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
                ToolParameter(
                    name="limit",
                    type="integer",
                    description="Max results",
                    required=False,
                    default=5,
                ),
            ],
        )

    async def execute(self, **kwargs: Any) -> ToolResult:
        validated = self.metadata.validate_params(kwargs)
        try:
            from jarvis.config.settings import get_settings
            from jarvis.server.dependencies import get_brain
            from jarvis.tools.execution_context import tool_actor

            actor = tool_actor.get()
            if not actor or actor.user_id is None:
                return ToolResult(success=False, error="Authenticated tool actor required")
            if not get_settings().memory.embeddings_enabled:
                return ToolResult(success=False, error="Vector search is disabled")
            results = await get_brain().memory.search(
                validated["query"],
                limit=max(1, min(50, validated.get("limit", 5))),
                user_id=actor.user_id,
                organization_id=actor.organization_id,
                mode="vector",
                strict_scope=True,
            )
            return ToolResult(
                success=True,
                output={
                    "query": validated["query"],
                    "results": [
                        {
                            "id": r.entry.id,
                            "content": r.entry.content,
                            "memory_type": r.entry.memory_type.value,
                            "score": round(r.score, 4),
                        }
                        for r in results
                    ],
                },
            )
        except Exception as exc:
            return ToolResult(success=False, error=f"Vector search failed: {exc}")
