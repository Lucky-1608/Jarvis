"""
Jarvis OS — Real Morning Briefing Task (Replaces Hardcoded Mock).

Generates a grounded daily summary from real persisted goals and scheduled jobs.
"""

from __future__ import annotations

import structlog

from jarvis.events.bus import Event, EventTypes, get_event_bus
from jarvis.personal.service import personal_service

logger = structlog.get_logger(__name__)


class MorningBriefingTask:
    """Collects real personal goals, deadlines, and reminders and publishes a briefing."""

    def __init__(self, target_hour: int = 8, target_minute: int = 0) -> None:
        self.target_hour = target_hour
        self.target_minute = target_minute
        self._bus = get_event_bus()

    async def execute(self, *, user_id: int | None = 1) -> dict:
        briefing = await personal_service.generate_briefing(user_id=user_id, is_admin=True)
        lines = [
            f"Daily Briefing ({briefing['active_goals_count']} active goal(s), "
            f"{len(briefing['upcoming_reminders'])} upcoming reminder(s)):"
        ]
        for s in briefing["proactive_suggestions"][:5]:
            lines.append(f"- {s}")
        summary = "\n".join(lines)
        await self._bus.publish(
            Event(
                type=EventTypes.NOTIFICATION_SEND,
                data={
                    "title": "Morning Briefing",
                    "content": summary,
                    "priority": "medium",
                    "user_id": user_id,
                },
                source="morning_briefing",
            )
        )
        logger.info("morning_briefing.completed", active_goals=briefing["active_goals_count"])
        return briefing
