"""Exercise desktop policy, stored approvals and real ASGI dispatch without physical input."""

from typing import Any

import httpx
import pytest
from test_security_and_e2e import e2e_env as isolated_environment
from test_security_and_e2e import owner_client as authenticated_client

from jarvis.automation.desktop.native_engine import NativeDesktopEngine
from jarvis.server.routes import desktop

e2e_env = isolated_environment
owner_client = authenticated_client


async def test_capture_approval_exact_backend_and_region(
    owner_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = []

    def capture(**kwargs: Any) -> tuple[bytes, dict[str, int]]:
        calls.append(kwargs)
        return b"synthetic", {"width": 1, "height": 1}

    monkeypatch.setattr(NativeDesktopEngine, "is_available", property(lambda self: True))
    monkeypatch.setattr(desktop.native_desktop_engine, "capture_screen_png", capture)
    route = "/api/desktop/screenshot"
    assert (await owner_client.post(route, json={"region": [0, 0, 0, 1]})).status_code == 422
    pending = (await owner_client.post(route, json={"monitor_index": 0})).json()
    assert pending["status"] == "awaiting_approval" and calls == []
    approval = pending["approval_id"]
    assert (await owner_client.post(f"/api/trust/approvals/{approval}/approve")).status_code == 200
    for change in [{"backend": "wgc"}, {"monitor_index": 1}, {"region": [0, 0, 12, 12]}]:
        assert (
            await owner_client.post(route, json={"approval_id": approval, **change})
        ).status_code == 403
    assert calls == []
    assert (await owner_client.post(route, json={"approval_id": approval})).status_code == 200
    assert (await owner_client.post(route, json={"approval_id": approval})).status_code == 403
    assert len(calls) == 1


async def test_typing_binds_focus_window_options_and_text(
    owner_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    selected = {"hwnd": 12, "pid": 44, "focus_id": "edit1", "process": "notepad.exe"}
    monkeypatch.setattr(NativeDesktopEngine, "is_available", property(lambda self: True))
    monkeypatch.setattr(
        desktop.native_desktop_engine, "verify_target", lambda **kwargs: (True, "ok", selected)
    )
    submitted = []

    async def sink(text: str, **options: Any) -> dict[str, str]:
        submitted.append((text, options))
        return {"state": "completed"}

    monkeypatch.setattr(desktop.typing_scheduler, "type_text", sink)
    route = "/api/desktop/type"
    args = {"text": "sample", "expected_hwnd": 12}
    for change in [
        {"allow_password_field": True},
        {"stream_prompt": "also"},
        {"profile": "unknown"},
    ]:
        assert (await owner_client.post(route, json={**args, **change})).status_code == 422
    pending = (await owner_client.post(route, json=args)).json()
    assert pending["status"] == "awaiting_approval"
    approval = pending["approval_id"]
    assert (await owner_client.post(f"/api/trust/approvals/{approval}/approve")).status_code == 200
    args["approval_id"] = approval
    for change in [{"expected_hwnd": 13}, {"profile": "fast"}, {"wpm": 72}, {"text": "changed"}]:
        assert (await owner_client.post(route, json={**args, **change})).status_code == 403
    selected["focus_id"] = "other"
    assert (await owner_client.post(route, json=args)).status_code == 403
    selected["focus_id"] = "edit1"
    assert not submitted
    assert (await owner_client.post(route, json=args)).json()["state"] == "completed"
    assert submitted[0][1]["expected_pid"] == 44
    assert submitted[0][1]["config"].expected_focus_id == "edit1"
    assert (await owner_client.post(route, json=args)).status_code == 403
    assert len(submitted) == 1


async def test_gateway_also_pins_focus_and_redacts_text(
    owner_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = {"hwnd": 23, "pid": 90, "process": "notepad.exe", "focus_id": "first"}
    monkeypatch.setattr(
        desktop.native_desktop_engine, "verify_target", lambda **kwargs: (True, "ok", target)
    )
    submitted = []

    async def sink(text: str, **options: Any) -> dict[str, str]:
        submitted.append(options)
        return {"state": "completed"}

    monkeypatch.setattr(desktop.typing_scheduler, "type_text", sink)
    url = "/api/tools/execute"
    body = {
        "tool_name": "desktop_keyboard_type",
        "params": {"text": "private test", "expected_hwnd": 23},
    }
    result = (await owner_client.post(url, json=body)).json()
    approval = result["approval_id"]
    assert "private test" not in (await owner_client.get("/api/trust/approvals")).text
    assert (await owner_client.post(f"/api/trust/approvals/{approval}/approve")).status_code == 200
    request = {**body, "approval_id": approval}
    target["focus_id"] = "changed"
    assert (await owner_client.post(url, json=request)).status_code == 403
    assert not submitted
    target["focus_id"] = "first"
    assert (await owner_client.post(url, json=request)).json()["success"]
    assert submitted[0]["expected_pid"] == 90
    assert submitted[0]["config"].expected_focus_id == "first"
    assert "private test" not in (await owner_client.get("/api/trust/receipts")).text
    assert len(submitted) == 1


def test_native_abi_and_exclusive_keyboard() -> None:
    from jarvis.automation.desktop.native_engine import native_desktop_engine as engine

    with engine.keyboard_session(), pytest.raises(RuntimeError):
        with engine.keyboard_session():
            pytest.fail("concurrent keyboard session")
    if not engine.is_available:
        pytest.skip("Native desktop DLL unavailable")
    dll = engine._require_dll()
    # Small buffer must round-trip through the dynamic size protocol.
    assert isinstance(engine._call_json(dll.jarvis_get_monitors, buf_size=1), list)
    assert dll.jarvis_capture_monitor(0, 0, -1, 1, None, 0, 2) < 0
    assert dll.jarvis_send_utf16_surrogate_pair(65, 66) == 0
    assert dll.jarvis_send_utf16_unit(0xD800) == 0


@pytest.mark.parametrize("action", ["hotkey", "mouse"])
async def test_direct_input_requires_unchanged_focus_and_single_use(
    owner_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch, action: str
) -> None:
    from jarvis.automation.desktop.keyboard import KeyboardController
    from jarvis.automation.desktop.mouse import MouseController

    engine = desktop.native_desktop_engine
    target = {"hwnd": 23, "pid": 90, "process": "notepad.exe", "focus_id": "first"}
    monkeypatch.setattr(NativeDesktopEngine, "is_available", property(lambda self: True))
    monkeypatch.setattr(engine, "verify_target", lambda **kw: (True, "ok", target.copy()))
    calls = []

    async def sink(*args: Any, **kwargs: Any) -> dict[str, str]:
        calls.append((args, kwargs))
        return {"status": "success"}

    monkeypatch.setattr(KeyboardController, "hotkey", sink)
    monkeypatch.setattr(MouseController, "click_element", sink)
    route = "/api/desktop/" + action
    body = (
        {"expected_hwnd": 23, "keys": ["ctrl", "a"]}
        if action == "hotkey"
        else {"hwnd": 23, "action": "uia_click", "element_name": "Test"}
    )
    pending = (await owner_client.post(route, json=body)).json()
    assert pending["status"] == "awaiting_approval"
    approval = pending["approval_id"]
    assert (await owner_client.post(f"/api/trust/approvals/{approval}/approve")).status_code == 200
    body["approval_id"] = approval
    target["focus_id"] = "other"
    assert (await owner_client.post(route, json=body)).status_code == 403
    assert not calls
    target["focus_id"] = "first"
    assert (await owner_client.post(route, json=body)).json()["status"] == "success"
    assert (await owner_client.post(route, json=body)).status_code == 403
    assert len(calls) == 1
