"""Tests for Phase 2: Streaming Pilot Computer-Use Mode & Cursor Overlay."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from jarvis.automation.desktop.pilot import (
    MOVED_PX,
    PilotRunner,
    PilotSafetyMonitor,
    iter_stream_lines,
    parse_pilot_line,
    read_uia_screen,
)
from jarvis.automation.desktop.pilot_cursor import PilotCursorOverlay
from jarvis.security.policy import PolicyDecision
from jarvis.server.auth import AuthPrincipal, local_owner_principal
from jarvis.tools.base import RiskLevel


def _owner_principal() -> AuthPrincipal:
    return local_owner_principal()


class _FakeEngine:
    def __init__(self, *, is_password: bool = False, elevated: bool = False) -> None:
        self.is_available = True
        self.is_emergency_stopped = False
        self._is_password = is_password
        self._elevated = elevated
        self.clicked: list[Any] = []
        self.keys: list[Any] = []
        self.scrolled: list[int] = []

    def emergency_stop(self) -> None:
        self.is_emergency_stopped = True

    def get_foreground_info(self) -> dict[str, Any]:
        return {
            "hwnd": 4242,
            "pid": 1001,
            "process": "notepad.exe",
            "title": "Untitled - Notepad",
            "elevated": self._elevated,
            "rect": {"left": 100, "top": 100, "width": 800, "height": 600},
        }

    def get_focused_element(self) -> dict[str, Any]:
        return {
            "available": True,
            "is_enabled": True,
            "focus_id": "edit-1",
            "name": "Text Editor",
            "control_type": "Edit",
            "is_password": self._is_password,
        }

    def inspect_uia_tree(self, hwnd: int = 0, max_depth: int = 3) -> list[dict[str, Any]]:
        return [
            {
                "name": "Save",
                "control_type": "Button",
                "rect": {"left": 120, "top": 140, "width": 80, "height": 30},
                "is_enabled": True,
            },
            {
                "name": "Delete All",
                "control_type": "Button",
                "rect": {"left": 220, "top": 140, "width": 90, "height": 30},
                "is_enabled": True,
            },
        ]

    def verify_target(self, **kwargs: Any) -> tuple[bool, str, dict[str, Any]]:
        if self._is_password:
            return False, "Password fields cannot receive automated input", {}
        if self._elevated:
            return False, "Target window is protected by Windows UIPI", {}
        return True, "verified", self.get_foreground_info()

    @contextmanager
    def keyboard_session(self):
        yield

    def click_mouse(self, x: int, y: int, button: str = "left", clicks: int = 1) -> bool:
        self.clicked.append(("mouse", x, y, button, clicks))
        return True

    def click_uia_element(
        self, name: str, hwnd: int = 0, button: str = "left", clicks: int = 1
    ) -> bool:
        self.clicked.append(("uia", name, hwnd, button, clicks))
        return True

    def press_virtual_key(self, key: str) -> bool:
        self.keys.append(key)
        return True

    def send_hotkey(self, keys: list[str]) -> bool:
        self.keys.append(keys)
        return True

    def scroll_mouse(self, delta: int) -> bool:
        self.scrolled.append(delta)
        return True

    def get_cursor_pos(self) -> dict[str, int]:
        return {"x": 200, "y": 200}


# ---------------------------------------------------------------------------
# DSL parser & stream line splitter tests
# ---------------------------------------------------------------------------


def test_parse_pilot_line_all_verbs() -> None:
    assert parse_pilot_line('open "Calculator"') == ("open", {"text": "Calculator"})
    assert parse_pilot_line("click #12") == (
        "click",
        {"id": 12, "name": "", "double": False, "right": False},
    )
    assert parse_pilot_line('click "Save (Button)" right') == (
        "click",
        {"id": None, "name": "Save", "double": False, "right": True},
    )
    assert parse_pilot_line('click #2 double') == (
        "click",
        {"id": 2, "name": "", "double": True, "right": False},
    )
    assert parse_pilot_line('point "red heart icon under video"') == (
        "point",
        {"text": "red heart icon under video"},
    )
    assert parse_pilot_line('type #3 "hello \\"world\\""') == (
        "type",
        {"text": 'hello "world"', "id": 3},
    )
    assert parse_pilot_line("press Ctrl + T") == ("press", {"keys": "ctrl+t"})
    assert parse_pilot_line("scroll up") == ("scroll", {"direction": "up", "keys": "pageup"})
    assert parse_pilot_line("scroll down") == ("scroll", {"direction": "down", "keys": "pagedown"})
    assert parse_pilot_line("wait 9000") == ("wait", {"ms": 3000})
    assert parse_pilot_line('say "Opening calculator"') == ("say", {"text": "Opening calculator"})
    assert parse_pilot_line('done "Result is 42."') == ("done", {"text": "Result is 42."})
    assert parse_pilot_line("I will now click Save") is None
    assert parse_pilot_line("click") is None


@pytest.mark.asyncio
async def test_iter_stream_lines_yields_incrementally() -> None:
    async def chunks():
        yield "cli"
        yield "ck #1\nty"
        yield 'pe "abc"\n'
        yield 'done "ok"'

    lines = [line async for line in iter_stream_lines(chunks())]
    assert lines == ["click #1", 'type "abc"', 'done "ok"']


# ---------------------------------------------------------------------------
# UIA screen reader + untrusted content wrapping
# ---------------------------------------------------------------------------


def test_read_uia_screen_wraps_untrusted_and_marks_passwords() -> None:
    eng = _FakeEngine()
    snap = read_uia_screen(eng)
    assert snap.hwnd == 4242
    assert len(snap.controls) == 2
    assert snap.controls[0].id == 1
    assert snap.controls[0].name == "Save"
    prompt = snap.to_prompt_text()
    assert "UNTRUSTED" in prompt.upper()
    assert '#1 Button "Save"' in prompt

    pwd_eng = _FakeEngine(is_password=True)
    pwd_prompt = read_uia_screen(pwd_eng).to_prompt_text()
    assert "PASSWORD FIELD" in pwd_prompt


# ---------------------------------------------------------------------------
# Safety monitor: double-Esc and mouse-nudge abort
# ---------------------------------------------------------------------------


def test_safety_monitor_double_esc_and_mouse_nudge() -> None:
    eng = _FakeEngine()
    pos = [100, 100]
    monitor = PilotSafetyMonitor(
        engine=eng,
        cursor_pos_fn=lambda: (pos[0], pos[1]),
        moved_px=MOVED_PX,
        watch_esc=False,
    )
    monitor.mark_cursor()
    assert monitor.check_aborted() is False

    # Move within threshold -> still ok
    pos[0] = 120
    pos[1] = 115
    assert monitor.check_aborted() is False

    # Move beyond MOVED_PX (40) -> aborts!
    pos[0] = 150
    pos[1] = 120
    assert monitor.check_aborted() is True
    assert "moved the mouse" in monitor.reason.lower()

    # Separate monitor for double-Esc
    eng2 = _FakeEngine()
    mon2 = PilotSafetyMonitor(engine=eng2, cursor_pos_fn=lambda: (0, 0), watch_esc=False)
    mon2.quiet_until = 10.0
    assert mon2.register_esc_press(now=9.5) is False  # quiet window ignores Jarvis's own Esc
    assert mon2.register_esc_press(now=11.0) is False  # first Esc
    assert mon2.register_esc_press(now=11.4) is True   # second Esc within 1s -> emergency stop
    assert eng2.is_emergency_stopped is True


# ---------------------------------------------------------------------------
# PilotRunner streaming execution, mouse-nudge abort, policy & password guard
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_pilot_runner_executes_stream_and_aborts_on_mouse_nudge() -> None:
    eng = _FakeEngine()
    fake_policy = MagicMock()
    fake_policy.evaluate_tool_call = AsyncMock(
        return_value=PolicyDecision(decision="allow", risk_level=RiskLevel.MEDIUM, reason="ok")
    )
    fake_scheduler = MagicMock()
    fake_scheduler.type_text = AsyncMock(return_value={"typed_chars": 5})

    cursor_xy = [200, 200]
    executed_steps: list[int] = []

    async def fake_stream(_messages):
        yield "click #1\n"
        # Simulate user nudging the mouse > 40px before the next command runs
        cursor_xy[0] += 60
        yield 'type "hello"\n'

    runner = PilotRunner(
        engine=eng,
        policy=fake_policy,
        scheduler=fake_scheduler,
        cursor=PilotCursorOverlay(),
        stream_fn=fake_stream,
        cursor_pos_fn=lambda: (cursor_xy[0], cursor_xy[1]),
    )
    events = [
        ev
        async for ev in runner.run_stream(
            "Save and type hello",
            principal=_owner_principal(),
            watch_esc=False,
        )
    ]
    for ev in events:
        if ev.kind == "step":
            executed_steps.append(ev.step)

    assert executed_steps == [1]
    assert events[-1].kind == "stopped"
    assert "moved the mouse" in events[-1].message.lower()
    fake_scheduler.type_text.assert_not_awaited()


@pytest.mark.asyncio
async def test_pilot_runner_pauses_for_approval_on_risky_click() -> None:
    eng = _FakeEngine()
    fake_policy = MagicMock()
    fake_policy.evaluate_tool_call = AsyncMock(
        return_value=PolicyDecision(
            decision="require_approval",
            risk_level=RiskLevel.HIGH,
            reason="Approval required for risky control",
            approval_id="appr-123",
        )
    )

    async def fake_stream(_messages):
        yield 'click "Delete All"\n'

    runner = PilotRunner(
        engine=eng,
        policy=fake_policy,
        cursor=PilotCursorOverlay(),
        stream_fn=fake_stream,
        cursor_pos_fn=lambda: (100, 100),
    )
    events = [
        ev
        async for ev in runner.run_stream(
            "Delete all items",
            principal=_owner_principal(),
            watch_esc=False,
        )
    ]
    assert events[-1].kind == "awaiting_approval"
    assert events[-1].approval_id == "appr-123"
    assert eng.clicked == []


@pytest.mark.asyncio
async def test_pilot_runner_refuses_vision_point_on_password_field() -> None:
    eng = _FakeEngine(is_password=True)
    fake_policy = MagicMock()
    fake_policy.evaluate_tool_call = AsyncMock(
        return_value=PolicyDecision(decision="allow", risk_level=RiskLevel.MEDIUM, reason="ok")
    )

    async def fake_stream(_messages):
        yield 'point "submit icon"\n'

    runner = PilotRunner(
        engine=eng,
        policy=fake_policy,
        cursor=PilotCursorOverlay(),
        stream_fn=fake_stream,
        cursor_pos_fn=lambda: (100, 100),
    )
    events = [
        ev
        async for ev in runner.run_stream(
            "Click icon",
            principal=_owner_principal(),
            watch_esc=False,
        )
    ]
    assert events[-1].kind == "error"
    assert "password" in events[-1].message.lower()
    assert eng.clicked == []


@pytest.mark.asyncio
async def test_pilot_runner_mutex_idle_timeout_and_cursor_chip() -> None:
    eng = _FakeEngine()
    overlay = PilotCursorOverlay()
    runner = PilotRunner(
        engine=eng,
        cursor=overlay,
        idle_timeout_s=300.0,
        cursor_pos_fn=lambda: (100, 100),
    )
    assert "Pilot mode on" in runner.set_enabled(True)
    assert runner.is_active(now=runner._last_activity + 100.0) is True
    assert runner.is_active(now=runner._last_activity + 305.0) is False

    # Single-run mutex check
    assert runner._run_lock.acquire(blocking=False) is True
    try:
        events = [
            ev
            async for ev in runner.run_stream(
                "concurrent",
                principal=_owner_principal(),
                watch_esc=False,
            )
        ]
        assert events[0].kind == "stopped"
        assert "already running" in events[0].message.lower()
    finally:
        runner._run_lock.release()

    overlay.update(state="flying", verb="click", label="Save", step=2)
    try:
        img = overlay.render_chip_image()
        assert img.size == (360, 84)
    except ImportError:
        pytest.skip("Pillow not installed")


@pytest.mark.asyncio
async def test_pilot_runner_blocks_public_demo_profile() -> None:
    eng = _FakeEngine()
    runner = PilotRunner(engine=eng, cursor=PilotCursorOverlay())
    with patch("jarvis.automation.desktop.pilot.get_settings") as mock_settings:
        mock_settings.return_value.server.deployment_profile = "public_demo"
        with pytest.raises(PermissionError):
            runner.set_enabled(True)
        events = [
            ev
            async for ev in runner.run_stream(
                "click Save",
                principal=_owner_principal(),
                watch_esc=False,
            )
        ]
        assert events[0].kind == "error"
        assert "public_demo" in events[0].message
