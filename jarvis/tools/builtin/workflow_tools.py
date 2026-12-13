"""Tool gateway adapters for JARVIS's existing deterministic services."""

from jarvis.analytics.engine import analytics_engine
from jarvis.personal.service import personal_service
from jarvis.support.service import support_service
from jarvis.tools.base import Tool, ToolCategory, ToolMetadata, ToolParameter, ToolResult
from jarvis.tools.execution_context import tool_actor


class CustomerOrdersTool(Tool):
    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="customer_orders",
            category=ToolCategory.SUPPORT,
            description="Read authorized order records for a customer using their customer ID.",
            parameters=[ToolParameter("customer_id", "string", "Customer profile ID")],
        )

    async def execute(self, **kwargs) -> ToolResult:
        principal = tool_actor.get()
        if principal is None:
            return ToolResult(
                success=False, error="Customer lookup requires an authenticated user."
            )
        try:
            orders = await support_service.get_customer_orders(
                kwargs["customer_id"], principal=principal
            )
        except (KeyError, PermissionError):
            return ToolResult(success=False, error="Customer not found or access denied.")
        return ToolResult(success=True, output=orders[:50])


class AnalyzeCSVTool(Tool):
    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="analyze_csv",
            category=ToolCategory.ANALYTICS,
            description=(
                "Analyze supplied CSV using the read-only analytics engine and return "
                "actual query results."
            ),
            parameters=[
                ToolParameter("csv_text", "string", "CSV content with column headers"),
                ToolParameter("question", "string", "Question about the data"),
            ],
        )

    async def execute(self, **kwargs) -> ToolResult:
        if len(kwargs["csv_text"]) > 100_000:
            return ToolResult(success=False, error="CSV exceeds the workflow tool input limit.")
        result = await analytics_engine.analyze_csv(
            dataset_name="Workflow data",
            csv_text=kwargs["csv_text"],
            question=kwargs["question"],
            persist=False,
        )
        return ToolResult(success=True, output=result)


class ScheduleReminderTool(Tool):
    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="schedule_reminder",
            category=ToolCategory.CUSTOM,
            description=(
                "Schedule an in-app reminder for the authenticated user at a specific time."
            ),
            side_effects="write_local",
            idempotent=False,
            parameters=[
                ToolParameter("title", "string", "Reminder title and message"),
                ToolParameter("run_at_iso", "string", "Date and time with UTC offset"),
            ],
        )

    async def execute(self, **kwargs) -> ToolResult:
        from datetime import datetime

        principal = tool_actor.get()
        if principal is None or datetime.fromisoformat(kwargs["run_at_iso"]).tzinfo is None:
            return ToolResult(
                success=False, error="An authenticated user and explicit UTC offset are required."
            )
        job = await personal_service.schedule_job(
            user_id=principal.user_id,
            organization_id=principal.organization_id,
            job_type="reminder",
            title=kwargs["title"][:200],
            run_at_iso=kwargs["run_at_iso"],
        )
        return ToolResult(success=True, output=job)
