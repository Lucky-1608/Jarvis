import asyncio
import json

import structlog
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from jarvis.server.auth import authenticate_websocket, credential_active
from jarvis.server.companion_manager import companion_manager

logger = structlog.get_logger(__name__)

router = APIRouter()


@router.websocket("/ws/companion")
async def companion_websocket(websocket: WebSocket):
    """WebSocket endpoint for local companion apps to connect."""
    if not await authenticate_websocket(websocket):
        return
    principal = websocket.state.principal
    connection_id = await companion_manager.connect(websocket, principal)
    try:
        while True:
            try:
                message = await asyncio.wait_for(websocket.receive(), timeout=15)
            except TimeoutError:
                message = None
            if not await credential_active(principal, websocket.url.path):
                await websocket.close(code=1008, reason="Session expired")
                break
            if message is None:
                continue
            if message.get("type") == "websocket.disconnect":
                break
            raw_bytes = message.get("bytes")
            if raw_bytes is not None:
                try:
                    frame = companion_manager.handle_binary_frame(connection_id, raw_bytes)
                    logger.debug(
                        "companion.binary_frame",
                        connection_id=connection_id,
                        kind=int(frame.kind),
                        seq=frame.seq,
                        size=len(frame.payload),
                    )
                except ValueError as exc:
                    logger.warning(
                        "companion.invalid_binary_frame",
                        connection_id=connection_id,
                        error=str(exc),
                    )
                continue
            raw = message.get("text")
            if raw is None:
                continue
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                logger.warning("companion.invalid_json", connection_id=connection_id)
                continue

            if not isinstance(data, dict):
                continue

            # Respond to heartbeat pings to keep the connection alive
            if data.get("type") == "ping":
                try:
                    epoch = companion_manager.get_epoch(connection_id)
                    await websocket.send_json(
                        {
                            "type": "pong",
                            "epoch": epoch.to_dict() if epoch is not None else None,
                        }
                    )
                except Exception:
                    break  # Connection is dead
                continue

            # Registration payload: {"type": "register", "device": "pc"}
            if data.get("type") == "register":
                device = data.get("device", "unknown")
                try:
                    companion_manager.register_device(connection_id, device)
                    epoch = companion_manager.get_epoch(connection_id)
                    if epoch is not None:
                        await websocket.send_json(
                            {"type": "epoch_sync", "epoch": epoch.to_dict()}
                        )
                except ValueError:
                    await websocket.close(code=1008, reason="Invalid device registration")
                    break
                continue

            # Monotonic scene/observation fence update from thin client
            if data.get("type") == "scene_update":
                companion_manager.update_scene(
                    connection_id,
                    foreground_hwnd=data.get("foreground_hwnd"),
                    focus_id=data.get("focus_id"),
                    scene_revision=data.get("scene_revision"),
                    observation_id=data.get("observation_id"),
                )
                continue

            # Immediate abort signal from thin client (Escx2, mouse nudge, focus hijack)
            if data.get("type") == "input_abort":
                reason = str(data.get("reason") or "client_abort")
                gen = companion_manager.abort_generation(connection_id, reason=reason)
                logger.info(
                    "companion.input_aborted",
                    connection_id=connection_id,
                    reason=reason,
                    generation_id=gen,
                )
                continue

            # Companion wake word detected
            if data.get("type") == "wake_word_detected":
                if principal.user_id != 1 or not principal.is_admin or principal.device_id:
                    continue
                from jarvis.events.bus import Event, EventTypes, get_event_bus

                device = companion_manager.device_types.get(connection_id, "mobile")
                logger.info(
                    "companion.wake_word_detected", connection_id=connection_id, device=device
                )
                bus = get_event_bus()
                await bus.publish(
                    Event(
                        type=EventTypes.WAKE_WORD_DETECTED,
                        data={"source": "companion", "device": device},
                        source="companion",
                        user_id=principal.user_id,
                        organization_id=principal.organization_id,
                    )
                )
                continue

            # Response payload: {"task_id": "...", "status": "success/error", "output": "..."}
            task_id = data.get("task_id")
            if isinstance(task_id, str) and task_id:
                await companion_manager.handle_response(connection_id, task_id, data)
            else:
                logger.debug(
                    "companion.received_unsolicited",
                    connection_id=connection_id,
                )

    except WebSocketDisconnect:
        logger.info("companion.closed", connection_id=connection_id)
    except Exception as e:
        logger.error("companion.websocket_error", error=str(e), connection_id=connection_id)
    finally:
        companion_manager.disconnect(connection_id)
