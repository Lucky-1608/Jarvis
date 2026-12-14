"""
Jarvis OS — Remote PC Companion Desktop Relay.

When the backend runs on a non-Windows host (e.g. Linux on Azure) where local
`jarvis_desktop.dll` is unavailable, relays verified, policy-approved desktop
commands over the authenticated `/api/ws/companion` WebSocket to a connected
Windows Tauri Desktop Companion (`device="pc"`).
"""

from __future__ import annotations

from typing import Any

from jarvis.server.auth import AuthPrincipal
from jarvis.server.companion_manager import companion_manager


def has_pc_companion(principal: AuthPrincipal | None = None) -> bool:
    """Return True if an authorized Windows PC desktop companion is connected."""
    return companion_manager.has_device("pc", principal=principal)


async def relay_desktop_command(
    action: str,
    params: dict[str, Any] | None = None,
    *,
    principal: AuthPrincipal | None = None,
    timeout: int = 30,
) -> dict[str, Any]:
    """Send a native desktop action to the connected PC companion and validate the reply."""
    reply = await companion_manager.send_command_and_wait(
        action=action,
        params=params or {},
        timeout=timeout,
        target_device="pc",
        principal=principal,
    )
    if not isinstance(reply, dict):
        raise RuntimeError("Invalid response from desktop companion")
    if reply.get("status") == "error":
        raise RuntimeError(str(reply.get("error") or f"Desktop companion failed {action}"))
    return reply
