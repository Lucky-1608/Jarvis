"""
Jarvis OS — Remote PC Companion Desktop Relay.

Relays verified, policy-approved desktop commands with monotonic ``ExecutionEpoch``
fencing over the authenticated ``/api/ws/companion`` WebSocket to the pure-Rust
Windows Tauri Desktop Companion (``device="pc"``).
"""

from __future__ import annotations

from typing import Any

from jarvis.server.auth import AuthPrincipal
from jarvis.server.companion_manager import companion_manager


def pc_connection(principal: AuthPrincipal | None = None) -> str | None:
    return companion_manager.device_connection("pc", principal)


def has_pc_companion(principal: AuthPrincipal | None = None) -> bool:
    """Return True if an authorized Windows PC desktop companion is connected."""
    return companion_manager.has_device("pc", principal=principal)


async def relay_desktop_command(
    action: str,
    params: dict[str, Any] | None = None,
    *,
    principal: AuthPrincipal | None = None,
    timeout: int = 30,
    binding: dict[str, Any] | None = None,
    expected_connection: str | None = None,
) -> dict[str, Any]:
    """Send a native desktop action to the connected PC companion and validate the reply."""
    if binding is not None:
        expected_connection = binding.get("connection_id")
        if not expected_connection:
            raise RuntimeError("Missing desktop connection binding")
        params = {
            **(params or {}),
            "expected_hwnd": binding["hwnd"],
            "expected_pid": binding["pid"],
            "expected_process": binding["process"],
            "expected_focus_id": binding.get("focus_id"),
        }
        if action == "desktop_mouse" and params.get("action") == "uia_click":
            params["hwnd"] = binding["hwnd"]
    reply = await companion_manager.send_command_and_wait(
        action=action,
        params=params or {},
        timeout=timeout,
        target_device="pc",
        expected_connection=expected_connection,
        principal=principal,
    )
    if not isinstance(reply, dict):
        raise RuntimeError("Invalid response from desktop companion")
    if reply.get("stale_action"):
        raise RuntimeError(str(reply.get("error") or f"Stale action dropped for {action}"))
    if reply.get("status") == "error" or reply.get("state") == "error":
        raise RuntimeError(str(reply.get("error") or f"Desktop companion failed {action}"))
    return reply
