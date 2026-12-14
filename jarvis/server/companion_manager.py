import asyncio
import uuid
from typing import Any

import structlog
from fastapi import WebSocket

from jarvis.server.auth import AuthPrincipal, local_owner_principal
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

    async def connect(self, websocket: WebSocket, principal: AuthPrincipal | None = None) -> str:
        await websocket.accept()
        connection_id = str(uuid.uuid4())
        self.active_connections[connection_id] = websocket
        self.actors[connection_id] = principal or local_owner_principal()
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
        task_id = str(uuid.uuid4())
        future = asyncio.get_running_loop().create_future()
        self.pending_tasks[task_id] = (connection_id, future)
        try:
            async with asyncio.timeout(timeout):
                if not await self._current(connection_id, websocket):
                    raise ConnectionError("Companion session is no longer active")
                try:
                    await websocket.send_json(
                        {"action": action, "task_id": task_id, "params": params}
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
