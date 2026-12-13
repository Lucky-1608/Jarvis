import os
from typing import Any

import httpx
import structlog
from dotenv import load_dotenv

from jarvis.events.bus import EventBus
from jarvis.plugins.sdk import Plugin, PluginHealth, PluginMetadata
from jarvis.tools.base import RiskLevel, Tool, ToolCategory, ToolMetadata, ToolParameter, ToolResult

logger = structlog.get_logger(__name__)

VNEXUS_RESOURCES = [
    "tasks",
    "notes",
    "goals",
    "habits",
    "finances",
    "projects",
    "resources",
    "roadmaps",
    "paths",
    "timetable",
    "analytics",
    "teams",
    "team_members",
    "team_messages",
    "community",
    "explore",
    "hackathons",
    "meetups",
    "workshops",
    "ideas",
    "ai_tools",
    "ai_news",
    "career_opportunities",
]


def _resolve_vnexus_config() -> tuple[str, str]:
    """Resolve V-Nexus / LifeOS base URL and PAT, loading .env lazily if unset."""
    if not os.getenv("VNEXUS_PAT") and not os.getenv("LIFEOS_PAT"):
        load_dotenv(".env", override=False)
    base_url = (
        os.getenv("VNEXUS_BASE_URL")
        or os.getenv("LIFEOS_BASE_URL")
        or "https://v-nexus.vercel.app"
    ).strip().rstrip("/")
    token = (os.getenv("VNEXUS_PAT") or os.getenv("LIFEOS_PAT") or "").strip().strip('"').strip("'")
    return base_url, token


class VNexusApiCallTool(Tool):
    """Tool to interact with the V-Nexus / LifeOS REST API."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="v_nexus_api_call",
            description=(
                "Call the V-Nexus / LifeOS personal system API to fetch (GET) or write "
                "(POST/PATCH/DELETE) tasks, notes, goals, habits, finances, projects, "
                "resources, roadmaps, learning paths, timetable, analytics, teams, "
                "ideas, and career opportunities. Use this whenever the user mentions "
                "LifeOS or V-Nexus / V_Nexus. Task statuses are 'Todo', 'In Progress', "
                "and 'Done'."
            ),
            category=ToolCategory.CUSTOM,
            risk_level=RiskLevel.HIGH,
            parameters=[
                ToolParameter(
                    name="resource_type",
                    type="string",
                    description="The V-Nexus / LifeOS resource endpoint name.",
                    enum=VNEXUS_RESOURCES,
                ),
                ToolParameter(
                    name="method",
                    type="string",
                    description=(
                        "HTTP method: GET to fetch/read, POST to create, "
                        "PATCH to edit, DELETE to delete."
                    ),
                    enum=["GET", "POST", "PATCH", "DELETE"],
                    required=False,
                    default="GET",
                ),
                ToolParameter(
                    name="payload",
                    type="object",
                    description=(
                        "JSON payload for POST/PATCH (e.g. {'title': 'Buy groceries'}). "
                        "Omit for GET."
                    ),
                    required=False,
                ),
                ToolParameter(
                    name="resource_id",
                    type="string",
                    description=(
                        "Optional ID of the specific item to filter (GET), "
                        "update (PATCH), or delete (DELETE)."
                    ),
                    required=False,
                ),
                ToolParameter(
                    name="limit",
                    type="integer",
                    description="Maximum number of items to return for GET (1-100, default 50).",
                    required=False,
                ),
            ],
        )

    async def execute(
        self,
        resource_type: str,
        method: str = "GET",
        payload: dict[str, Any] | None = None,
        resource_id: str | None = None,
        limit: int | None = None,
        **kwargs: Any,
    ) -> ToolResult:
        base_url, token = _resolve_vnexus_config()
        if not token:
            return ToolResult(
                success=False,
                error="VNEXUS_PAT environment variable is not set. Add it to your .env file.",
            )

        http_method = (method or "GET").upper()
        resource = (resource_type or "").strip().lower()
        if resource not in VNEXUS_RESOURCES:
            return ToolResult(
                success=False, error=f"Unsupported V-Nexus resource: '{resource_type}'"
            )

        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }
        target_id = resource_id or (payload.get("id") if isinstance(payload, dict) else None)
        url = f"{base_url}/api/v1/{resource}"

        params: dict[str, Any] = {}
        if http_method == "GET" and limit is not None:
            params["limit"] = max(1, min(100, int(limit)))
        elif http_method == "DELETE" and target_id:
            params["id"] = target_id

        body = dict(payload or {})
        if http_method == "PATCH" and target_id and "id" not in body:
            body["id"] = target_id

        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                if http_method == "GET":
                    response = await client.get(url, headers=headers, params=params or None)
                elif http_method == "POST":
                    response = await client.post(url, headers=headers, json=body)
                elif http_method == "PATCH":
                    response = await client.patch(url, headers=headers, json=body)
                elif http_method == "DELETE":
                    response = await client.delete(url, headers=headers, params=params or None)
                else:
                    return ToolResult(success=False, error=f"Unsupported method: {method}")

                response.raise_for_status()
                data = response.json()
                if http_method == "GET" and target_id and isinstance(data, list):
                    matched = [row for row in data if str(row.get("id")) == str(target_id)]
                    return ToolResult(success=True, output=matched)
                return ToolResult(success=True, output=data)
        except httpx.HTTPStatusError as e:
            error_msg = f"HTTP error {e.response.status_code}"
            try:
                error_data = e.response.json()
                error_msg += f": {error_data}"
            except Exception:
                error_msg += f": {e.response.text}"
            if e.response.status_code == 401:
                error_msg += " — Check VNEXUS_PAT in .env (token rejected or revoked by V-Nexus)."
            return ToolResult(success=False, error=error_msg)
        except Exception as e:
            logger.error("v_nexus_api_error", error=str(e), exc_info=True)
            return ToolResult(success=False, error=f"Request failed: {str(e)}")


class VNexusPlugin(Plugin):
    """Jarvis Plugin for V-Nexus / LifeOS Personal System integration."""

    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="v_nexus",
            version="1.1.0",
            description=(
                "Integration with the V-Nexus / LifeOS personal system API "
                "via Personal Access Tokens."
            ),
            author="Jarvis",
        )

    async def register(self, bus: EventBus) -> None:
        logger.info("v_nexus_plugin.registered")

    def tools(self) -> list[Tool]:
        return [VNexusApiCallTool()]

    async def health_check(self) -> PluginHealth:
        base_url, token = _resolve_vnexus_config()
        if not token:
            return PluginHealth(
                name="v_nexus",
                healthy=False,
                message="VNEXUS_PAT environment variable not set",
            )
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                res = await client.get(
                    f"{base_url}/api/v1/tasks",
                    headers={"Authorization": f"Bearer {token}"},
                    params={"limit": 1},
                )
            if res.status_code == 200:
                return PluginHealth(
                    name="v_nexus", healthy=True, message=f"Connected to {base_url}"
                )
            return PluginHealth(
                name="v_nexus",
                healthy=False,
                message=f"V-Nexus returned HTTP {res.status_code}",
            )
        except Exception as exc:
            return PluginHealth(name="v_nexus", healthy=False, message=f"Unreachable: {exc}")


def create_plugin() -> Plugin:
    return VNexusPlugin()
