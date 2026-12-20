import asyncio
import uuid
from typing import Any

import structlog
from fastapi import WebSocket

from jarvis.server.auth import AuthPrincipal, local_owner_principal
from jarvis.server.wire_protocol import (
    BinaryFrame,
    ClientSafetyGate,
    ExecutionEpoch,
    FrameKind,
    StaleActionError,
    decode_binary_frame,
    encode_binary_frame,
    stamp_command_epoch,
    validate_epoch_fence,
)
from jarvis.tools.execution_context import tool_actor

logger = structlog.get_logger(__name__)


class CompanionManager:
    """Manages WebSocket connections from local companion apps (Desktop/Mobile)."""

    def __init__(self):
        # Maps connection_id to WebSocket
        self.active_connections: dict[str, WebSocket] = {}
        # Maps connection_id to device type ("pc", "mobile", "web")
        self.device_types: dict[str, str] = {}
        self.actors: dict[str, AuthPrincipal] = {}
        # Maps task IDs to the intended connection and pending response.
        self.pending_tasks: dict[str, tuple[str, asyncio.Future]] = {}
        # Monotonic stale-action fencing state per active connection.
        self.epochs: dict[str, ExecutionEpoch] = {}
        # Latest decoded binary frame per (connection_id, FrameKind).
        self.latest_frames: dict[tuple[str, FrameKind], BinaryFrame] = {}

    async def connect(self, websocket: WebSocket, principal: AuthPrincipal | None = None) -> str:
        await websocket.accept()
        connection_id = str(uuid.uuid4())
        self.active_connections[connection_id] = websocket
        self.actors[connection_id] = principal or local_owner_principal()
        self.epochs[connection_id] = ExecutionEpoch()
        logger.info(
            "companion.connected",
            connection_id=connection_id,
            total_connected=len(self.active_connections),
        )
        return connection_id

    def disconnect(self, connection_id: str) -> None:
        if connection_id in self.active_connections:
            del self.active_connections[connection_id]
        if connection_id in self.device_types:
            del self.device_types[connection_id]
        self.actors.pop(connection_id, None)
        self.epochs.pop(connection_id, None)
        for key in [k for k in self.latest_frames if k[0] == connection_id]:
            self.latest_frames.pop(key, None)
        for task_id, (owner, future) in list(self.pending_tasks.items()):
            if owner == connection_id:
                self.pending_tasks.pop(task_id)
                if not future.done():
                    future.set_exception(ConnectionError("Companion disconnected during command"))
        logger.info(
            "companion.disconnected",
            connection_id=connection_id,
            total_connected=len(self.active_connections),
        )

    def get_epoch(self, connection_id: str) -> ExecutionEpoch | None:
        return self.epochs.get(connection_id)

    def update_scene(
        self,
        connection_id: str,
        *,
        foreground_hwnd: int | None = None,
        focus_id: str | None = None,
        scene_revision: int | None = None,
        observation_id: int | None = None,
    ) -> dict[str, Any] | None:
        epoch = self.epochs.get(connection_id)
        if epoch is None:
            return None
        return epoch.record_observation(
            foreground_hwnd=foreground_hwnd,
            focus_id=focus_id,
            scene_revision=scene_revision,
            observation_id=observation_id,
        )

    def abort_generation(self, connection_id: str, reason: str = "client_abort") -> int:
        epoch = self.epochs.get(connection_id)
        gen = epoch.bump_generation() if epoch is not None else 0
        for task_id, (owner, future) in list(self.pending_tasks.items()):
            if owner == connection_id and not future.done():
                self.pending_tasks.pop(task_id, None)
                future.set_exception(
                    StaleActionError(
                        f"In-flight action aborted ({reason})",
                        expected={"generation_id": max(0, gen - 1)},
                        actual=epoch.to_dict() if epoch else {},
                    )
                )
        return gen

    def handle_binary_frame(self, connection_id: str, raw: bytes) -> BinaryFrame:
        frame = decode_binary_frame(raw)
        self.latest_frames[(connection_id, frame.kind)] = frame
        epoch = self.epochs.get(connection_id)
        if epoch is not None and frame.kind in (FrameKind.JPEG_SCREEN, FrameKind.ROI_JPEG_DIFF):
            epoch.record_observation(observation_id=frame.seq or None)
        return frame

    async def send_binary_frame(
        self,
        connection_id: str,
        kind: FrameKind | int,
        payload: bytes,
        *,
        seq: int | None = None,
    ) -> None:
        ws = self.active_connections.get(connection_id)
        if ws is None:
            raise ConnectionError("Companion connection is not active")
        epoch = self.epochs.get(connection_id)
        frame_seq = seq if seq is not None else (epoch.next_seq() if epoch is not None else 0)
        raw = encode_binary_frame(kind, payload, seq=frame_seq)
        await ws.send_bytes(raw)

    def register_device(self, connection_id: str, device: str) -> None:
        if connection_id not in self.active_connections or device not in (
            "pc",
            "mobile",
            "web",
            "bridge",
        ):
            raise ValueError("Unknown companion registration")
        actor = self.actors[connection_id]
        if actor.device_id and actor.device_type != device:
            raise ValueError("Device type differs from enrollment")
        previous = self.device_types.get(connection_id)
        if previous and previous != device:
            raise ValueError("Reconnect before changing device type")
        self.device_types[connection_id] = device
        logger.info("companion.registered", connection_id=connection_id, device=device)

    def has_companions(self) -> bool:
        """Returns True if there is at least one active companion connected."""
        return len(self.active_connections) > 0

    async def _current(self, connection_id: str, ws: WebSocket) -> bool:
        from jarvis.server.auth import credential_active

        actor = self.actors.get(connection_id)
        if actor is None or self.active_connections.get(connection_id) is not ws:
            return False
        if not await credential_active(actor, "/api/ws/companion"):
            self.disconnect(connection_id)
            return False
        return self.active_connections.get(connection_id) is ws

    def device_connection(
        self, target_device: str = "pc", principal: AuthPrincipal | None = None
    ) -> str | None:
        """Select the newest eligible connection for a single approval and dispatch."""
        actor = principal or tool_actor.get() or local_owner_principal()
        return next(
            (
                cid
                for cid in reversed(self.active_connections)
                if self.device_types.get(cid) == target_device
                and self._allows(cid, actor, "companion:control")
            ),
            None,
        )

    def has_device(self, target_device: str = "pc", principal: AuthPrincipal | None = None) -> bool:
        return self.device_connection(target_device, principal) is not None

    async def broadcast_command(
        self,
        action: str,
        params: dict[str, Any],
        target_device: str | None = None,
        principal: AuthPrincipal | None = None,
    ):
        """Broadcasts a command to all matching companions without waiting for a response."""
        if not self.has_companions():
            return
        payload = {
            "action": action,
            "task_id": str(uuid.uuid4()),
            "params": params,
        }
        actor = principal or tool_actor.get() or local_owner_principal()
        for cid, ws in list(self.active_connections.items()):
            if (
                target_device is None or self.device_types.get(cid) == target_device
            ) and self._allows(
                cid,
                actor,
                "notifications:receive" if action == "show_notification" else "companion:control",
            ):
                try:
                    async with asyncio.timeout(5):
                        if not await self._current(cid, ws):
                            continue
                        await ws.send_json(payload)
                    logger.debug("companion.broadcast_sent", action=action, connection_id=cid)
                except Exception as e:
                    logger.warning(
                        "companion.broadcast_failed", connection_id=cid, error_type=type(e).__name__
                    )

    async def send_command_and_wait(
        self,
        action: str,
        params: dict[str, Any],
        timeout: float = 15,
        target_device: str = "pc",
        principal: AuthPrincipal | None = None,
        *,
        expected_connection: str | None = None,
    ) -> dict[str, Any]:
        """Send to the newest connection of the intended device type and wait for its reply."""
        actor = principal or tool_actor.get() or local_owner_principal()
        connection_id = self.device_connection(target_device, actor)
        if connection_id is None:
            raise ConnectionError(f"No {target_device} companion is currently connected.")
        if expected_connection is not None and connection_id != expected_connection:
            raise ConnectionError("The approved desktop connection changed")

        websocket = self.active_connections[connection_id]
        gate = ClientSafetyGate.evaluate_action(action, params)
        if not gate.allowed:
            raise PermissionError(gate.reason)
        epoch = self.epochs.get(connection_id)
        if epoch is not None:
            if isinstance(params.get("epoch"), dict):
                validate_epoch_fence(params["epoch"], epoch)
            outbound_params = stamp_command_epoch(params, epoch)
        else:
            outbound_params = params
        task_id = str(uuid.uuid4())
        future = asyncio.get_running_loop().create_future()
        self.pending_tasks[task_id] = (connection_id, future)
        try:
            async with asyncio.timeout(timeout):
                if not await self._current(connection_id, websocket):
                    raise ConnectionError("Companion session is no longer active")
                try:
                    await websocket.send_json(
                        {"action": action, "task_id": task_id, "params": outbound_params}
                    )
                except Exception:
                    future.cancel()
                    self.disconnect(connection_id)
                    raise ConnectionError("Companion command delivery is uncertain.") from None
                logger.debug(
                    "companion.command_sent",
                    action=action,
                    task_id=task_id,
                    connection_id=connection_id,
                )
                return await future
        except TimeoutError:
            logger.warning("companion.command_timeout", action=action, task_id=task_id)
            raise
        finally:
            self.pending_tasks.pop(task_id, None)
            if future.done() and not future.cancelled():
                # Disconnect can finish the future while the socket send is still pending.
                future.exception()
            else:
                future.cancel()

    def _allows(self, connection_id: str, actor: AuthPrincipal, scope: str) -> bool:
        device = self.actors.get(connection_id)
        return bool(
            device
            and connection_id in self.device_types
            and (device.user_id, device.organization_id) == (actor.user_id, actor.organization_id)
            and (not device.device_id or "*" in device.scopes or scope in device.scopes)
        )

    async def handle_response(
        self, connection_id: str, task_id: str, payload: dict[str, Any]
    ) -> None:
        pending = self.pending_tasks.get(task_id)
        if pending is None or pending[0] != connection_id:
            logger.warning("companion.unmatched_response", connection_id=connection_id)
            return
        _, future = pending
        if not future.done():
            future.set_result(payload)
            logger.debug("companion.response_received", task_id=task_id)


# Global singleton
companion_manager = CompanionManager()
