"""Verify Azure/Linux backend relays desktop routes & tools to a connected Windows PC companion."""

from __future__ import annotations

from typing import Any

import httpx
import pytest
from test_security_and_e2e import e2e_env as isolated_environment
from test_security_and_e2e import owner_client as authenticated_client

from jarvis.automation.desktop.native_engine import NativeDesktopEngine
from jarvis.server.companion_manager import companion_manager

e2e_env = isolated_environment
owner_client = authenticated_client


class _FakePCWebSocket:
    """In-memory WebSocket simulating a Windows Tauri Desktop Companion with jarvis_desktop.dll."""

    def __init__(self, handler: Any) -> None:
        self._handler = handler
        self.sent: list[dict[str, Any]] = []
        self.connection_id: str = ""

    async def accept(self) -> None:
        return None

    async def send_json(self, payload: dict[str, Any]) -> None:
        self.sent.append(payload)
        task_id = payload.get("task_id")
        if task_id:
            reply = self._handler(payload["action"], payload.get("params", {}))
            await companion_manager.handle_response(
                self.connection_id, task_id, {"task_id": task_id, **reply}
            )


@pytest.fixture
async def connected_pc_companion(monkeypatch: pytest.MonkeyPatch):
    """Simulate a Linux/Azure host with an active Windows PC companion."""
    monkeypatch.setattr(NativeDesktopEngine, "is_available", property(lambda self: False))
    state = {
        "focus_id": "42.7.1",
        "calls": [],
    }

    def handle(action: str, params: dict[str, Any]) -> dict[str, Any]:
        state["calls"].append((action, params))
        if action == "desktop_status":
            return {
                "status": "success",
                "native_engine_available": True,
                "platform": "win32",
                "transport": "pc_companion",
                "emergency_stopped": False,
                "foreground_window": {
                    "hwnd": 777,
                    "pid": 1234,
                    "process": "notepad.exe",
                    "title": "Notes - Notepad",
                    "elevated": False,
                },
                "focused_element": {"available": True, "is_password": False, "name": "Text Editor"},
                "cursor": {"x": 320, "y": 240},
                "mouse_status": {"action": "idle", "status": "idle"},
                "monitors": [
                    {
                        "index": 0,
                        "device": "DISPLAY1",
                        "width": 1920,
                        "height": 1080,
                        "primary": True,
                    }
                ],
                "typing": {
                    "state": "idle",
                    "chars_typed": 0,
                    "total_chars": 0,
                    "progress_pct": 0.0,
                },
            }
        if action == "desktop_verify_target":
            return {
                "status": "success",
                "valid": True,
                "reason": "verified",
                "target": {
                    "hwnd": 777,
                    "pid": 1234,
                    "process": "notepad.exe",
                    "title": "Notes - Notepad",
                    "focus_id": state["focus_id"],
                },
            }
        if action == "desktop_screenshot":
            return {
                "status": "success",
                "bounds": {"x": 0, "y": 0, "width": 1920, "height": 1080},
                "size_bytes": 16,
                "image_b64": "iVBORw0KGgo=",
            }
        if action == "desktop_mouse":
            return {"status": "success", "action": params.get("action"), "x": params.get("x")}
        if action == "desktop_type":
            return {"state": "completed", "chars_typed": len(str(params.get("text", "")))}
        if action == "desktop_cursor":
            return {"status": "success", "x": 512, "y": 384}
        return {"status": "success"}

    ws = _FakePCWebSocket(handle)
    cid = await companion_manager.connect(ws)  # type: ignore[arg-type]
    ws.connection_id = cid
    companion_manager.register_device(cid, "pc")
    try:
        yield state
    finally:
        companion_manager.disconnect(cid)


async def test_remote_desktop_status_and_screenshot_via_pc_companion(
    owner_client: httpx.AsyncClient, connected_pc_companion: dict[str, Any]
) -> None:
    status = (await owner_client.get("/api/desktop/status")).json()
    assert status["native_engine_available"] is True
    assert status["transport"] == "pc_companion"
    assert status["cursor"] == {"x": 320, "y": 240}
    assert status["foreground_window"]["process"] == "notepad.exe"

    pending = (await owner_client.post("/api/desktop/screenshot", json={"monitor_index": 0})).json()
    assert pending["status"] == "awaiting_approval"
    approval_id = pending["approval_id"]
    approved = await owner_client.post(f"/api/trust/approvals/{approval_id}/approve")
    assert approved.status_code == 200

    shot = await owner_client.post(
        "/api/desktop/screenshot", json={"monitor_index": 0, "approval_id": approval_id}
    )
    assert shot.status_code == 200
    assert shot.json()["image_b64"] == "iVBORw0KGgo="
    assert any(a == "desktop_screenshot" for a, _ in connected_pc_companion["calls"])


async def test_remote_mouse_and_typing_enforce_policy_and_focus_binding(
    owner_client: httpx.AsyncClient, connected_pc_companion: dict[str, Any]
) -> None:
    # 1. Mouse action requires approval then relays to PC companion
    pending_mouse = (
        await owner_client.post(
            "/api/desktop/mouse", json={"action": "smooth_move", "x": 500, "y": 300}
        )
    ).json()
    assert pending_mouse["status"] == "awaiting_approval"
    m_id = pending_mouse["approval_id"]
    assert (await owner_client.post(f"/api/trust/approvals/{m_id}/approve")).status_code == 200
    done_mouse = await owner_client.post(
        "/api/desktop/mouse",
        json={"action": "smooth_move", "x": 500, "y": 300, "approval_id": m_id},
    )
    assert done_mouse.status_code == 200
    assert done_mouse.json()["status"] == "success"
    command, dispatched = connected_pc_companion["calls"][-1]
    assert command == "desktop_mouse"
    assert dispatched["expected_hwnd"] == 777
    assert dispatched["expected_pid"] == 1234
    assert dispatched["expected_focus_id"] == "42.7.1"

    # 2. Typing binds focus_id via PC companion and rejects focus drift
    args = {"text": "hello pc", "expected_hwnd": 777}
    pending_type = (await owner_client.post("/api/desktop/type", json=args)).json()
    assert pending_type["status"] == "awaiting_approval"
    t_id = pending_type["approval_id"]
    assert (await owner_client.post(f"/api/trust/approvals/{t_id}/approve")).status_code == 200

    connected_pc_companion["focus_id"] = "drifted-focus"
    assert (
        await owner_client.post("/api/desktop/type", json={**args, "approval_id": t_id})
    ).status_code == 403

    connected_pc_companion["focus_id"] = "42.7.1"
    typed = await owner_client.post("/api/desktop/type", json={**args, "approval_id": t_id})
    assert typed.status_code == 200
    assert typed.json()["state"] == "completed"


async def test_remote_desktop_tool_gateway_execution(
    owner_client: httpx.AsyncClient, connected_pc_companion: dict[str, Any]
) -> None:
    resp = await owner_client.post(
        "/api/tools/execute", json={"tool_name": "desktop_get_cursor", "params": {}}
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["output"] == {"x": 512, "y": 384}


async def test_screenshot_approval_does_not_follow_a_new_pc(
    owner_client: httpx.AsyncClient, connected_pc_companion: dict[str, Any]
) -> None:
    route = "/api/desktop/screenshot"
    pending = (await owner_client.post(route, json={})).json()
    approval = pending["approval_id"]
    result = await owner_client.post(f"/api/trust/approvals/{approval}/approve")
    assert result.status_code == 200
    other = _FakePCWebSocket(lambda action, params: {"status": "success"})
    cid = await companion_manager.connect(other)  # type: ignore[arg-type]
    other.connection_id = cid
    try:
        companion_manager.register_device(cid, "pc")
        denied = await owner_client.post(route, json={"approval_id": approval})
        assert denied.status_code == 403
        assert not other.sent
        assert not connected_pc_companion["calls"]
    finally:
        companion_manager.disconnect(cid)


async def test_pc_change_before_dispatch_fails_closed(
    connected_pc_companion: dict[str, Any],
) -> None:
    expected = companion_manager.device_connection("pc")
    assert expected is not None
    other = _FakePCWebSocket(lambda action, params: {"status": "success"})
    cid = await companion_manager.connect(other)  # type: ignore[arg-type]
    other.connection_id = cid
    try:
        companion_manager.register_device(cid, "pc")
        with pytest.raises(ConnectionError, match="connection changed"):
            await companion_manager.send_command_and_wait(
                "desktop_type", {"text": "test"}, expected_connection=expected
            )
        assert not other.sent
        assert not connected_pc_companion["calls"]
    finally:
        companion_manager.disconnect(cid)
