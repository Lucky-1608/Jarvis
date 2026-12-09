"""
Jarvis OS — Durable Multi-Channel Notification Router.

Persists notifications to DB with dedup protection, pushes HUD WebSocket events
for web UI delivery, dispatches companion push for high/critical alerts, and
handles both `content` and `message` event keys cleanly.
"""

from __future__ import annotations

import asyncio
import os
import secrets
from typing import Literal

import httpx
import structlog
from sqlalchemy import select

from jarvis.database import core as db_core
from jarvis.database.models import NotificationRecord
from jarvis.events.bus import Event, EventTypes, get_event_bus

logger = structlog.get_logger(__name__)


class NotificationRouter:
    """Routes alerts across DB persistence, Web HUD, Companion apps, and Bridges."""

    async def send(
        self,
        message: str,
        priority: Literal["low", "medium", "high", "critical"] = "low",
        user_id: int | None = None,
        *,
        title: str = "Jarvis Notification",
        dedup_key: str | None = None,
    ) -> dict:
        if not message:
            return {"delivered": False}

        # Persist with dedup guard
        try:
            async with db_core.AsyncSessionLocal() as db:
                if dedup_key:
                    dup = await db.execute(
                        select(NotificationRecord).where(NotificationRecord.dedup_key == dedup_key)
                    )
                    if dup.scalar_one_or_none() is not None:
                        return {"delivered": False, "deduplicated": True}
                db.add(
                    NotificationRecord(
                        id=f"ntf_{secrets.token_hex(6)}",
                        user_id=user_id,
                        channel="multi" if priority in ("high", "critical") else "web_ui",
                        priority=priority,
                        title=title,
                        content=message,
                        dedup_key=dedup_key,
                        status="delivered",
                    )
                )
                await db.commit()
        except Exception as exc:
            logger.debug("notification.persist_skipped", error=str(exc))

        # Always notify connected Web HUD subscribers
        await get_event_bus().publish(
            Event(
                type="hud.notification",
                data={"title": title, "message": message, "level": priority, "user_id": user_id},
                source="notification_router",
            )
        )

        if priority in ("high", "critical") and user_id in (None, 1):
            try:
                from jarvis.server.companion_manager import companion_manager

                if companion_manager.has_companions():
                    asyncio.create_task(
                        companion_manager.broadcast_command(
                            action="show_notification",
                            params={"title": title, "message": message},
                        )
                    )
            except Exception as exc:
                logger.error("notification.companion_push_failed", error=str(exc))

        if priority == "critical" and user_id in (None, 1):
            wa_port = os.getenv("WHATSAPP_BRIDGE_PORT", "3002")
            tg_port = os.getenv("TELEGRAM_BRIDGE_PORT", "3003")
            wa_url = os.getenv("WHATSAPP_BRIDGE_URL") or f"http://127.0.0.1:{wa_port}/send"
            tg_url = os.getenv("TELEGRAM_BRIDGE_URL") or f"http://127.0.0.1:{tg_port}/send"

            async def _push(url: str) -> None:
                try:
                    async with httpx.AsyncClient(timeout=8.0) as client:
                        await client.post(
                            url,
                            json={"message": message},
                            headers={"X-API-Key": os.getenv("JARVIS_SECRET_KEY", "")},
                        )
                except Exception as exc:
                    logger.debug("notification.bridge_push_skipped", url=url, error=str(exc))

            asyncio.create_task(_push(wa_url))
            asyncio.create_task(_push(tg_url))

        return {"delivered": True, "priority": priority}


notification_router = NotificationRouter()


def setup_notifications() -> None:
    async def on_notification(event: Event) -> None:
        content = event.data.get("content") or event.data.get("message") or ""
        priority = event.data.get("priority", "low")
        title = event.data.get("title", "Jarvis Notification")
        user_id = event.data.get("user_id")
        if content:
            await notification_router.send(content, priority=priority, user_id=user_id, title=title)

    get_event_bus().subscribe(EventTypes.NOTIFICATION_SEND, on_notification)
