"""
Jarvis OS - Telegram Bridge Routes
"""

import structlog
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from jarvis.events.bus import Event, get_event_bus

router = APIRouter(prefix="/telegram", tags=["Telegram"])
logger = structlog.get_logger(__name__)

_ALLOWED_TELEGRAM_EVENTS = {"telegram.status", "telegram.error", "telegram.message"}


class TelegramEventRequest(BaseModel):
    type: str = Field(..., description="The type of event (e.g., telegram.status)")
    data: str | None = Field(None, description="Event data (e.g., status string)")


@router.post("/event")
async def receive_telegram_event(request: TelegramEventRequest):
    """Receive an allowlisted event from the Telegram Node.js bridge."""
    if request.type not in _ALLOWED_TELEGRAM_EVENTS:
        raise HTTPException(status_code=400, detail="Disallowed Telegram event type")
    bus = get_event_bus()

    # Publish to the global event bus
    await bus.publish(Event(
        type=request.type,
        data={"payload": request.data},
        source="telegram_bridge"
    ))

    logger.info("telegram.event_received", event_type=request.type)
    return {"status": "ok"}
