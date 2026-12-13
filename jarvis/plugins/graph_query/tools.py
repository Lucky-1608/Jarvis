"""Real knowledge-graph entity query backed by GraphifyRegistry."""

from __future__ import annotations

from typing import Any

from jarvis.tools.base import RiskLevel, Tool, ToolCategory, ToolMetadata, ToolParameter, ToolResult


class GraphQueryTool(Tool):
    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="GraphQueryTool",
            description=(
                "Query real entities and neighbors from the Jarvis Graphify knowledge graph."
            ),
            category=ToolCategory.RESEARCH,
            risk_level=RiskLevel.LOW,
            side_effects="none",
            parameters=[
                ToolParameter(name="entity", type="string", description="Entity name to look up"),
                ToolParameter(
                    name="project_name",
                    type="string",
                    description="Optional Graphify project name",
                    required=False,
                ),
            ],
        )

    async def execute(self, **kwargs: Any) -> ToolResult:
        validated = self.metadata.validate_params(kwargs)
        entity = validated["entity"]
        project = validated.get("project_name")
        try:
            from jarvis.server.dependencies import get_brain

            registry = get_brain()._graph_registry
            if not registry:
                return ToolResult(success=False, error="Graph registry unavailable")
            projects = [project] if project else list(registry.get_projects())
            if len(projects) != 1:
                return ToolResult(success=False, error="Select an indexed graph project")
            matches: list[dict[str, Any]] = []
            for proj in projects:
                gm = registry.get_graph(proj)
                if gm is None or not gm.is_available():
                    return ToolResult(success=False, error="Graph unavailable")
                hits = gm.search_entities(entity, limit=5)
                for h in hits:
                    matches.append({"project": proj, **h})
            return ToolResult(
                success=True,
                output={"entity": entity, "matches": matches, "count": len(matches)},
            )
        except Exception as exc:
            return ToolResult(success=False, error=f"Graph query failed: {exc}")
