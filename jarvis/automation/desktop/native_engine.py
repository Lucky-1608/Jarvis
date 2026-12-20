"""
Jarvis OS — Desktop Engine Contract (Pure-Rust Companion Relay Architecture).

The legacy C++ ``jarvis_desktop.dll`` binary has been removed. All OS-level
desktop control (Win32 SendInput, window management, UIA/control inspection,
password-field blackout, LIFO input release, monotonic ``scene_revision``
fencing, and ROI FrameGuard screen capture) now executes inside the thin
pure-Rust Windows companion client (``jarvis.exe``) over ``/api/ws/companion``.

``NativeDesktopEngine`` preserves the in-process Python contract (exclusive
keyboard ownership lock, emergency-stop hook, and method signatures) so the
backend routes, ``TypingScheduler``, and ``PilotRunner`` stay decoupled from
any local C++ runtime.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

import structlog

from jarvis.security.policy import policy_engine

logger = structlog.get_logger(__name__)
_keyboard_owner: ContextVar[object | None] = ContextVar("desktop_keyboard_owner", default=None)

_COMPANION_HINT = (
    "Desktop control runs in the pure-Rust Windows companion (jarvis.exe). "
    "Open jarvis.exe, sign in, and enable Desktop Relay (from the Desktop Control page, "
    "Windows system tray, or JARVIS_DESKTOP_RELAY=1)."
)

_VK_MAP: dict[str, int] = {
    "enter": 0x0D,
    "return": 0x0D,
    "tab": 0x09,
    "backspace": 0x08,
    "escape": 0x1B,
    "esc": 0x1B,
    "space": 0x20,
    "left": 0x25,
    "up": 0x26,
    "right": 0x27,
    "down": 0x28,
    "delete": 0x2E,
    "del": 0x2E,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21,
    "pagedown": 0x22,
    "ctrl": 0x11,
    "control": 0x11,
    "alt": 0x12,
    "shift": 0x10,
    "win": 0x5B,
    "f1": 0x70,
    "f2": 0x71,
    "f3": 0x72,
    "f4": 0x73,
    "f5": 0x74,
    "f6": 0x75,
    "f7": 0x76,
    "f8": 0x77,
    "f9": 0x78,
    "f10": 0x79,
    "f11": 0x7A,
    "f12": 0x7B,
}


@dataclass(frozen=True)
class TargetWindowIdentity:
    hwnd: int
    pid: int
    process: str
    title: str
    class_name: str = ""
    elevated: bool = False


class NativeDesktopEngine:
    """Backend desktop engine facade; native execution is delegated to the Rust PC companion."""

    def __init__(self) -> None:
        self._io_lock = threading.RLock()
        self._emergency_stopped = threading.Event()
        self._active_owner: object | None = None
        self._last_mouse_status: dict[str, Any] = {
            "action": "idle",
            "x": 0,
            "y": 0,
            "status": "idle",
        }
        policy_engine.register_emergency_stop_hook(self.emergency_stop)

    @property
    def is_available(self) -> bool:
        """Backend hosts no local C++ DLL; desktop control routes via the Rust PC companion."""
        return False

    @property
    def is_emergency_stopped(self) -> bool:
        return self._emergency_stopped.is_set() or policy_engine.is_paused

    def emergency_stop(self) -> None:
        self._emergency_stopped.set()
        logger.warning("desktop.emergency_stop_triggered")

    def reset_emergency_stop(self) -> None:
        self._emergency_stopped.clear()
        logger.info("desktop.emergency_stop_reset")

    @contextmanager
    def keyboard_session(self) -> Iterator[None]:
        owner = object()
        with self._io_lock:
            if self._active_owner is not None:
                raise RuntimeError("Another typing session already owns the keyboard")
            self._active_owner = owner
        token = _keyboard_owner.set(owner)
        try:
            yield
        finally:
            _keyboard_owner.reset(token)
            with self._io_lock:
                if self._active_owner is owner:
                    self._active_owner = None

    def _owns_input(self) -> bool:
        return self._active_owner is None or _keyboard_owner.get() is self._active_owner

    def _unavailable(self) -> RuntimeError:
        return RuntimeError(_COMPANION_HINT)

    def get_monitors(self) -> list[dict[str, Any]]:
        raise self._unavailable()

    def get_foreground_info(self) -> dict[str, Any]:
        raise self._unavailable()

    def enumerate_windows(self) -> list[dict[str, Any]]:
        raise self._unavailable()

    def get_focused_element(self) -> dict[str, Any]:
        raise self._unavailable()

    def inspect_uia_tree(self, hwnd: int = 0, max_depth: int = 3) -> list[dict[str, Any]]:
        raise self._unavailable()

    def activate_window(self, hwnd: int) -> bool:
        raise self._unavailable()

    def position_window(self, hwnd: int, x: int, y: int, width: int, height: int) -> bool:
        raise self._unavailable()

    def close_window(self, hwnd: int) -> bool:
        raise self._unavailable()

    def verify_target(
        self,
        *,
        expected_hwnd: int | None = None,
        expected_pid: int | None = None,
        expected_process: str | None = None,
        expected_title_substr: str | None = None,
        allow_password_field: bool = False,
    ) -> tuple[bool, str, dict[str, Any]]:
        if self.is_emergency_stopped:
            return False, "Emergency stop is active", {}
        if allow_password_field:
            return False, "Refused automatic input into password field", {}
        return False, _COMPANION_HINT, {}

    def send_character(self, ch: str) -> bool:
        if self.is_emergency_stopped or not self._owns_input():
            return False
        raise self._unavailable()

    def press_virtual_key(self, key: str) -> bool:
        if self.is_emergency_stopped or not self._owns_input():
            return False
        raise self._unavailable()

    def send_hotkey(self, keys: list[str]) -> bool:
        if self.is_emergency_stopped or not self._owns_input():
            return False
        raise self._unavailable()

    @property
    def last_mouse_status(self) -> dict[str, Any]:
        return dict(self._last_mouse_status)

    def get_cursor_pos(self) -> dict[str, int]:
        return {"x": 0, "y": 0}

    def drag_mouse(
        self,
        end_x: int,
        end_y: int,
        *,
        start_x: int | None = None,
        start_y: int | None = None,
        button: str = "left",
        duration: float = 0.25,
    ) -> bool:
        raise self._unavailable()

    def move_mouse(self, x: int, y: int) -> bool:
        raise self._unavailable()

    def move_mouse_smooth(
        self,
        x: int,
        y: int,
        steps: int = 20,
        step_delay_ms: int = 6,
    ) -> bool:
        raise self._unavailable()

    def click_uia_element(
        self,
        name: str,
        *,
        hwnd: int = 0,
        button: str = "left",
        clicks: int = 1,
    ) -> bool:
        raise self._unavailable()

    def get_clipboard_text(self, max_chars: int = 32768) -> str:
        raise self._unavailable()

    def click_mouse(
        self,
        x: int | None = None,
        y: int | None = None,
        *,
        button: str = "left",
        clicks: int = 1,
    ) -> bool:
        raise self._unavailable()

    def scroll_mouse(self, clicks: int) -> bool:
        raise self._unavailable()

    def capture_screen_png(
        self,
        *,
        monitor_index: int = 0,
        region: tuple[int, int, int, int] | None = None,
        backend: str = "gdi",
    ) -> tuple[bytes, dict[str, int]]:
        raise self._unavailable()

    @staticmethod
    def _resolve_vk(key: str) -> int | None:
        k = key.strip().lower()
        if k in _VK_MAP:
            return _VK_MAP[k]
        if len(k) == 1 and k.isascii():
            ch = k.upper()
            if "A" <= ch <= "Z" or "0" <= ch <= "9":
                return ord(ch)
        return None


native_desktop_engine = NativeDesktopEngine()
