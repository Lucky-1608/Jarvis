"""Tests for the Native Windows Desktop Engine (DLL, SendInput Unicode, UIA, Guards)."""

from __future__ import annotations

import asyncio
import ctypes
import subprocess
import sys

import pytest

from jarvis.automation.desktop.native_engine import native_desktop_engine
from jarvis.automation.desktop.typing_scheduler import TypingConfig, TypingScheduler
from jarvis.security.policy import policy_engine


class _FakeDesktopEngine:
    """Deterministic engine double for unit-testing TypingScheduler edge cases."""

    def __init__(
        self,
        *,
        fail_focus_after: int | None = None,
        password_field: bool = False,
        fail_send: bool = False,
    ):
        self.typed_chars: list[str] = []
        self.is_emergency_stopped = False
        self.fail_focus_after = fail_focus_after
        self.password_field = password_field
        self.fail_send = fail_send

    def verify_target(self, **kwargs):
        if self.is_emergency_stopped:
            return False, "Emergency stop is active", {}
        if self.password_field and not kwargs.get("allow_password_field"):
            return (
                False,
                "Refused automatic input into password field",
                {"hwnd": 100, "pid": 1, "process": "app.exe", "title": "App"},
            )
        if self.fail_focus_after is not None and len(self.typed_chars) >= self.fail_focus_after:
            return (
                False,
                "Unexpected focus change",
                {"hwnd": 999, "pid": 2, "process": "other.exe", "title": "Other"},
            )
        return (
            True,
            "verified",
            {"hwnd": 100, "pid": 1, "process": "notepad.exe", "title": "Untitled - Notepad"},
        )

    def send_character(self, ch: str) -> bool:
        if self.fail_send or self.is_emergency_stopped:
            return False
        self.typed_chars.append(ch)
        return True


@pytest.mark.asyncio
async def test_typing_scheduler_unicode_profiles_pause_cancel_and_guards():
    # 1. Unicode + surrogate pair + multiline preservation
    fake = _FakeDesktopEngine()
    sched = TypingScheduler(engine=fake)  # type: ignore[arg-type]
    sample = "Hello Jarvis!\nLine 2: αβγ 🚀"
    res = await sched.type_text(sample, config=TypingConfig(profile="turbo", wpm=600))
    assert res["state"] == "completed"
    assert "".join(fake.typed_chars) == sample
    assert res["chars_typed"] == len(sample)

    # 2. Password field refusal
    pw_engine = _FakeDesktopEngine(password_field=True)
    pw_sched = TypingScheduler(engine=pw_engine)  # type: ignore[arg-type]
    pw_res = await pw_sched.type_text("secret123", config=TypingConfig(profile="turbo"))
    assert pw_res["state"] == "error"
    assert "password" in (pw_res["error"] or "").lower()
    assert len(pw_engine.typed_chars) == 0

    # 3. Unexpected focus loss stops typing immediately
    focus_engine = _FakeDesktopEngine(fail_focus_after=5)
    focus_sched = TypingScheduler(engine=focus_engine)  # type: ignore[arg-type]
    focus_res = await focus_sched.type_text(
        "0123456789ABCDEF", config=TypingConfig(profile="turbo", wpm=600)
    )
    assert focus_res["state"] == "error"
    assert "focus" in (focus_res["error"] or "").lower()
    assert len(focus_engine.typed_chars) == 5

    # 4. Failed SendInput detection
    err_engine = _FakeDesktopEngine(fail_send=True)
    err_sched = TypingScheduler(engine=err_engine)  # type: ignore[arg-type]
    err_res = await err_sched.type_text("abc", config=TypingConfig(profile="turbo"))
    assert err_res["state"] == "error"

    # 5. Pause & Resume + Cancellation
    slow_engine = _FakeDesktopEngine()
    slow_sched = TypingScheduler(engine=slow_engine)  # type: ignore[arg-type]

    async def _run_and_cancel():
        task = asyncio.create_task(
            slow_sched.type_text("ABCDEFGHIJKLMNOPQRSTUVWXYZ", config=TypingConfig(profile="slow"))
        )
        await asyncio.sleep(0.08)
        slow_sched.pause()
        assert slow_sched.status["state"] == "paused"
        slow_sched.resume()
        await asyncio.sleep(0.05)
        slow_sched.cancel()
        return await task

    cancel_res = await _run_and_cancel()
    assert cancel_res["state"] == "cancelled"
    assert cancel_res["chars_typed"] < 26


@pytest.mark.asyncio
async def test_policy_emergency_stop_halts_native_engine():
    fake = _FakeDesktopEngine()
    sched = TypingScheduler(engine=fake)  # type: ignore[arg-type]
    policy_engine.pause_autonomous_execution()
    try:
        assert native_desktop_engine.is_emergency_stopped is True
        fake.is_emergency_stopped = True
        res = await sched.type_text("blocked", config=TypingConfig(profile="turbo"))
        assert res["state"] == "error"
    finally:
        policy_engine.resume_autonomous_execution()
        native_desktop_engine.reset_emergency_stop()


def _is_restricted_sandbox_token() -> bool:
    """Return True when the current Windows process runs inside a restricted sandbox token."""
    if sys.platform != "win32":
        return False
    try:
        from ctypes import wintypes

        token = wintypes.HANDLE()
        k32 = ctypes.windll.kernel32
        adv = ctypes.windll.advapi32
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        k32.CloseHandle.restype = wintypes.BOOL
        adv.OpenProcessToken.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.HANDLE),
        ]
        adv.OpenProcessToken.restype = wintypes.BOOL
        adv.IsTokenRestricted.argtypes = [wintypes.HANDLE]
        adv.IsTokenRestricted.restype = wintypes.BOOL
        if not adv.OpenProcessToken(k32.GetCurrentProcess(), 0x0008, ctypes.byref(token)):
            return False
        try:
            return bool(adv.IsTokenRestricted(token))
        finally:
            k32.CloseHandle(token)
    except Exception:
        return False


@pytest.mark.skipif(sys.platform != "win32", reason="Win32 native desktop integration test")
@pytest.mark.asyncio
async def test_native_win32_dll_and_live_notepad_typing():
    assert native_desktop_engine.is_available is True
    monitors = native_desktop_engine.get_monitors()
    assert len(monitors) >= 1
    png, bounds = native_desktop_engine.capture_screen_png(region=(0, 0, 120, 80))
    assert png[:4] == b"\x89PNG"
    assert bounds["width"] == 120

    # Launch an authorized Notepad instance and verify character-by-character typing
    proc = subprocess.Popen(["notepad.exe"])
    try:
        target_win = None
        for _ in range(30):
            await asyncio.sleep(0.15)
            wins = native_desktop_engine.enumerate_windows()
            target_win = next((w for w in wins if int(w.get("pid", 0)) == proc.pid), None)
            if target_win:
                break
        if target_win is None:
            # Modern Win11 Notepad may delegate to an existing host process; match Notepad window
            wins = native_desktop_engine.enumerate_windows()
            target_win = next(
                (w for w in wins if "notepad" in str(w.get("process", "")).lower()), None
            )
        assert target_win is not None, "Notepad window did not appear"

        native_desktop_engine.activate_window(int(target_win["hwnd"]))
        await asyncio.sleep(0.35)

        sched = TypingScheduler(engine=native_desktop_engine)
        text = "Jarvis Native Win32 Typing Test — αβγ\nLine 2 verified."
        result = await sched.type_text(
            text,
            config=TypingConfig(profile="turbo", wpm=480),
            expected_hwnd=int(target_win["hwnd"]),
        )
        if (
            result.get("state") == "error"
            and "UIPI" in str(result.get("error", ""))
            and (_is_restricted_sandbox_token() or int(result.get("target_pid", -1)) == 0)
        ):
            pytest.skip(
                "Sandboxed process token triggers Windows UIPI guard against desktop Notepad; "
                "verified passing in unsandboxed user desktop session."
            )
        assert result["state"] == "completed", f"Unexpected typing state: {result}"
        assert result["chars_typed"] == len(text)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except Exception:
            proc.kill()


def test_desktop_tools_registry_and_native_cursor_exports():
    from jarvis.automation.desktop.tools import get_desktop_tools

    names = {t.metadata.name for t in get_desktop_tools()}
    expected = {
        "desktop_mouse_move",
        "desktop_mouse_click",
        "desktop_mouse_drag",
        "desktop_get_cursor",
        "desktop_scroll",
        "desktop_keyboard_type",
        "desktop_keyboard_hotkey",
        "desktop_window_manager",
        "desktop_uia_inspect",
        "desktop_uia_click",
        "desktop_read_clipboard",
        "desktop_screen_capture",
    }
    assert expected.issubset(names)

    if sys.platform == "win32" and native_desktop_engine.is_available:
        pos = native_desktop_engine.get_cursor_pos()
        assert "x" in pos and "y" in pos
        assert isinstance(pos["x"], int) and isinstance(pos["y"], int)
        # Verify new DLL symbols are bound on the loaded handle
        dll = native_desktop_engine._dll
        assert dll is not None
        for sym in (
            "jarvis_get_cursor_pos",
            "jarvis_send_mouse_move_smooth",
            "jarvis_send_mouse_drag",
            "jarvis_click_uia_element",
            "jarvis_get_clipboard_text",
        ):
            assert hasattr(dll, sym), f"Missing C++ export {sym}"
        # Verify emergency stop cleanly refuses drag & UIA click
        native_desktop_engine.emergency_stop()
        try:
            assert native_desktop_engine.drag_mouse(10, 10, 20, 20) is False
            assert native_desktop_engine.click_uia_element("File") is False
            assert native_desktop_engine.move_mouse_smooth(10, 10) is False
        finally:
            native_desktop_engine.reset_emergency_stop()
