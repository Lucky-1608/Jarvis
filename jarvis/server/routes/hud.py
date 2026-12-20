import asyncio
import json

import structlog
from fastapi import APIRouter, Depends, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from jarvis.database import core
from jarvis.database.models import WorkflowEvent
from jarvis.events.bus import EventTypes, get_event_bus
from jarvis.server.auth import (
    AuthPrincipal,
    authenticate_websocket,
    credential_active,
    get_current_principal,
)

router = APIRouter(prefix="/hud", tags=["HUD"])
logger = structlog.get_logger(__name__)


def event_visible(event, principal: AuthPrincipal) -> bool:
    if event.type == EventTypes.WAKE_WORD_DETECTED or event.type.startswith("desktop.typing_"):
        if principal.user_id != 1 or not principal.is_admin or principal.device_id:
            return False
    if event.user_id is not None:
        return (event.user_id, event.organization_id) == (
            principal.user_id,
            principal.organization_id,
        )
    if event.type in (EventTypes.SYSTEM_READY, "presence.updated"):
        return True
    if event.type.startswith(("whatsapp.", "telegram.")):
        return principal.user_id == 1 and principal.is_admin
    if event.type == "hud.notification":
        return event.data.get("user_id") == principal.user_id
    return False


@router.get("/events")
async def replay_events(
    after: int = 0,
    limit: int = 100,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    async with core.AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(WorkflowEvent)
                .where(
                    WorkflowEvent.user_id == principal.user_id,
                    WorkflowEvent.organization_id == principal.organization_id,
                    WorkflowEvent.id > after,
                )
                .order_by(WorkflowEvent.id)
                .limit(min(250, max(1, limit)))
            )
        ).all()
    return {"events": [{"id": row.id, "type": row.type, "data": row.payload} for row in rows]}


@router.websocket("/ws")
async def hud_websocket(websocket: WebSocket):
    if not await authenticate_websocket(websocket):
        return
    await websocket.accept()
    bus = get_event_bus()

    principal = websocket.state.principal
    subscriber_id = f"hud_ws_{id(websocket)}"
    queue: asyncio.Queue = asyncio.Queue(maxsize=150)

    async def _queue_event(event):
        if event_visible(event, principal) and not queue.full():
            queue.put_nowait(event)

    bus.subscribe("*", _queue_event)

    logger.info("hud.websocket_connected", id=subscriber_id)

    # Replay the last known status for bridges so the UI isn't stuck on "Offline"
    for event_type in ["telegram.status", "whatsapp.status"]:
        history = bus.get_history(event_type=event_type, limit=1)
        if history:
            await _queue_event(history[0])

    # Only replay QR or pairing code if WhatsApp is not already connected
    wa_status = bus.get_history(event_type="whatsapp.status", limit=1)
    is_wa_connected = wa_status and wa_status[0].data.get("payload") == "connected"

    if not is_wa_connected:
        qr_history = bus.get_history(event_type="whatsapp.qr", limit=1)
        if qr_history:
            await _queue_event(qr_history[0])
        pair_history = bus.get_history(event_type="whatsapp.pairing_code", limit=1)
        if pair_history:
            await _queue_event(pair_history[0])

    async def wait_for_close() -> None:
        # ASGI only delivers a disconnect to a receiver. A send-only idle
        # subscription otherwise holds the bus and blocks graceful shutdown.
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                return

    closed = asyncio.create_task(wait_for_close())
    next_event = asyncio.create_task(queue.get())
    try:
        while True:
            done, _ = await asyncio.wait(
                (closed, next_event), timeout=15, return_when=asyncio.FIRST_COMPLETED
            )
            if closed in done:
                await closed
                break
            if not await credential_active(principal, websocket.url.path):
                await websocket.close(code=1008, reason="Session expired")
                break
            if next_event not in done:
                continue
            event = next_event.result()
            next_event = asyncio.create_task(queue.get())

            # Send the event data as JSON to the HUD frontend
            payload = {
                "id": event.id,
                "type": event.type,
                "data": event.data,
                "source": event.source,
            }
            if event.type == EventTypes.TTS_STARTED:
                payload["type"] = "tts"
                payload["text"] = event.data.get("text", "")

            await websocket.send_json(payload)
            queue.task_done()
    except WebSocketDisconnect:
        logger.info("hud.websocket_disconnected", id=subscriber_id)
    except asyncio.CancelledError:
        logger.info("hud.websocket_cancelled", id=subscriber_id)
        raise
    except Exception as e:
        logger.error("hud.websocket_error", error=str(e))
    finally:
        bus.unsubscribe("*", _queue_event)
        closed.cancel()
        next_event.cancel()
        await asyncio.gather(closed, next_event, return_exceptions=True)


@router.get("/events/stream")
async def live_execution_sse(
    request: Request,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Authenticated Server-Sent Events (SSE) stream for live execution traces, handoffs &
    approvals."""
    bus = get_event_bus()
    queue: asyncio.Queue = asyncio.Queue(maxsize=100)

    async def _on_event(event):
        if event_visible(event, principal) and not queue.full():
            queue.put_nowait(event)

    bus.subscribe("*", _on_event)

    async def _event_generator():
        try:
            yield f"event: connected\ndata: {json.dumps({'user': principal.username})}\n\n"
            while True:
                if await request.is_disconnected() or not await credential_active(
                    principal, request.url.path
                ):
                    break
                try:
                    ev = await asyncio.wait_for(queue.get(), timeout=15.0)
                    payload = {
                        "id": ev.id,
                        "type": ev.type,
                        "source": ev.source,
                        "data": ev.data,
                        "timestamp": ev.timestamp,
                    }
                    yield f"id: {ev.id}\ndata: {json.dumps(payload, default=str)}\n\n"
                except TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            bus.unsubscribe("*", _on_event)

    return StreamingResponse(
        _event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
