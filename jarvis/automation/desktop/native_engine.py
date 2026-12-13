"""
Jarvis OS — Native Windows Desktop Engine (ctypes bridge to jarvis_desktop.dll).

Provides deterministic, policy-aware, verified Win32 desktop interaction:
- Verified SendInput Unicode character-by-character input (UTF-16 surrogate safe)
- Target process, window identity, UIPI elevation & focus protection
- Microsoft UI Automation (UIA) focused-element, element click & password-field guards
- Multi-monitor virtual desktop coordinate mapping & DPI awareness
- Native GDI BitBlt, DXGI Desktop Duplication, and WGC screen capture
- Exclusive keyboard/mouse ownership lock & immediate emergency stop
"""

from __future__ import annotations

import ctypes
import json
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import structlog

from jarvis.security.policy import policy_engine

logger = structlog.get_logger(__name__)
_keyboard_owner: ContextVar[object | None] = ContextVar("desktop_keyboard_owner", default=None)

_DLL_PATH = Path(__file__).resolve().parent / "native" / "bin" / "jarvis_desktop.dll"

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
    """Thread-safe native Win32 desktop automation engine."""

    def __init__(self) -> None:
        self._dll: ctypes.CDLL | None = None
        self._io_lock = threading.RLock()
        self._emergency_stopped = threading.Event()
        self._active_owner: object | None = None
        self._last_mouse_status: dict[str, Any] = {
            "action": "idle",
            "x": 0,
            "y": 0,
            "status": "idle",
        }
        self._load_dll()
        policy_engine.register_emergency_stop_hook(self.emergency_stop)

    def _load_dll(self) -> None:
        if sys.platform != "win32":
            return
        if not _DLL_PATH.is_file():
            logger.warning("desktop.native_dll_missing", path=str(_DLL_PATH))
            return
        try:
            dll = ctypes.CDLL(str(_DLL_PATH))
            dll.jarvis_init_dpi_awareness.argtypes = []
            dll.jarvis_init_dpi_awareness.restype = ctypes.c_int

            dll.jarvis_get_monitors.argtypes = [ctypes.c_wchar_p, ctypes.c_int]
            dll.jarvis_get_monitors.restype = ctypes.c_int

            dll.jarvis_get_foreground_info.argtypes = [ctypes.c_wchar_p, ctypes.c_int]
            dll.jarvis_get_foreground_info.restype = ctypes.c_int

            dll.jarvis_enumerate_windows.argtypes = [ctypes.c_wchar_p, ctypes.c_int]
            dll.jarvis_enumerate_windows.restype = ctypes.c_int

            dll.jarvis_activate_window.argtypes = [ctypes.c_uint64]
            dll.jarvis_activate_window.restype = ctypes.c_int

            dll.jarvis_position_window.argtypes = [
                ctypes.c_uint64,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_int,
            ]
            dll.jarvis_position_window.restype = ctypes.c_int

            dll.jarvis_close_window.argtypes = [ctypes.c_uint64]
            dll.jarvis_close_window.restype = ctypes.c_int

            dll.jarvis_get_focused_element_info.argtypes = [ctypes.c_wchar_p, ctypes.c_int]
            dll.jarvis_get_focused_element_info.restype = ctypes.c_int

            dll.jarvis_inspect_uia_tree.argtypes = [
                ctypes.c_uint64,
                ctypes.c_int,
                ctypes.c_wchar_p,
                ctypes.c_int,
            ]
            dll.jarvis_inspect_uia_tree.restype = ctypes.c_int

            dll.jarvis_send_utf16_unit.argtypes = [ctypes.c_uint16]
            dll.jarvis_send_utf16_unit.restype = ctypes.c_int

            dll.jarvis_send_utf16_surrogate_pair.argtypes = [ctypes.c_uint16, ctypes.c_uint16]
            dll.jarvis_send_utf16_surrogate_pair.restype = ctypes.c_int

            dll.jarvis_send_virtual_key.argtypes = [ctypes.c_uint16, ctypes.c_int]
            dll.jarvis_send_virtual_key.restype = ctypes.c_int

            dll.jarvis_send_mouse_move.argtypes = [ctypes.c_int, ctypes.c_int]
            dll.jarvis_send_mouse_move.restype = ctypes.c_int

            dll.jarvis_send_mouse_click.argtypes = [
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_int,
            ]
            dll.jarvis_send_mouse_click.restype = ctypes.c_int

            dll.jarvis_send_mouse_scroll.argtypes = [ctypes.c_int]
            dll.jarvis_send_mouse_scroll.restype = ctypes.c_int

            dll.jarvis_capture_screen_bgra.argtypes = [
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.POINTER(ctypes.c_uint8),
                ctypes.c_int,
            ]
            dll.jarvis_capture_screen_bgra.restype = ctypes.c_int

            if hasattr(dll, "jarvis_capture_monitor"):
                dll.jarvis_capture_monitor.argtypes = [
                    *dll.jarvis_capture_screen_bgra.argtypes,
                    ctypes.c_int,
                ]
                dll.jarvis_capture_monitor.restype = ctypes.c_int

            if hasattr(dll, "jarvis_mouse_button"):
                dll.jarvis_mouse_button.argtypes = [ctypes.c_int, ctypes.c_int]
                dll.jarvis_mouse_button.restype = ctypes.c_int

            if hasattr(dll, "jarvis_get_cursor_pos"):
                dll.jarvis_get_cursor_pos.argtypes = [
                    ctypes.POINTER(ctypes.c_int),
                    ctypes.POINTER(ctypes.c_int),
                ]
                dll.jarvis_get_cursor_pos.restype = ctypes.c_int

            if hasattr(dll, "jarvis_send_mouse_move_smooth"):
                dll.jarvis_send_mouse_move_smooth.argtypes = [
                    ctypes.c_int,
                    ctypes.c_int,
                    ctypes.c_int,
                    ctypes.c_int,
                ]
                dll.jarvis_send_mouse_move_smooth.restype = ctypes.c_int

            if hasattr(dll, "jarvis_send_mouse_drag"):
                dll.jarvis_send_mouse_drag.argtypes = [
                    ctypes.c_int,
                    ctypes.c_int,
                    ctypes.c_int,
                    ctypes.c_int,
                    ctypes.c_int,
                    ctypes.c_int,
                    ctypes.c_int,
                ]
                dll.jarvis_send_mouse_drag.restype = ctypes.c_int

            if hasattr(dll, "jarvis_click_uia_element"):
                dll.jarvis_click_uia_element.argtypes = [
                    ctypes.c_uint64,
                    ctypes.c_wchar_p,
                    ctypes.c_int,
                    ctypes.c_int,
                ]
                dll.jarvis_click_uia_element.restype = ctypes.c_int

            if hasattr(dll, "jarvis_get_clipboard_text"):
                dll.jarvis_get_clipboard_text.argtypes = [ctypes.c_wchar_p, ctypes.c_int]
                dll.jarvis_get_clipboard_text.restype = ctypes.c_int

            dll.jarvis_init_dpi_awareness()
            self._dll = dll
            logger.info("desktop.native_dll_loaded", path=str(_DLL_PATH))
        except Exception as exc:
            logger.error("desktop.native_dll_load_failed", error=str(exc))

    @property
    def is_available(self) -> bool:
        return sys.platform == "win32" and self._dll is not None

    @property
    def is_emergency_stopped(self) -> bool:
        return self._emergency_stopped.is_set() or policy_engine.is_paused

    def emergency_stop(self) -> None:
        self._emergency_stopped.set()
        logger.warning("desktop.emergency_stop_activated")

    def reset_emergency_stop(self) -> None:
        self._emergency_stopped.clear()

    def _require_dll(self) -> ctypes.CDLL:
        if sys.platform != "win32":
            raise RuntimeError("Native Windows desktop engine is only supported on Win32.")
        if self._dll is None:
            raise RuntimeError(f"Native desktop DLL not loaded at {_DLL_PATH}")
        return self._dll

    def _call_json(self, fn: Any, *args: Any, buf_size: int = 131072) -> Any:
        while 0 < buf_size <= 4_194_304:
            buf = ctypes.create_unicode_buffer(buf_size)
            written = fn(*args, buf, buf_size)
            if 0 < written < buf_size:
                return json.loads(buf.value)
            if written >= 0 or -written <= buf_size:
                raise RuntimeError("Invalid native response")
            buf_size = -written
        raise RuntimeError("Native response exceeds memory limit")

    @contextmanager
    def keyboard_session(self) -> Iterator[None]:
        """Share one exclusive owner across async tasks and to_thread workers."""
        owner = object()
        with self._io_lock:
            if self._active_owner is not None:
                raise RuntimeError("Keyboard is in use")
            self._active_owner = owner
        token = _keyboard_owner.set(owner)
        try:
            yield
        finally:
            _keyboard_owner.reset(token)
            with self._io_lock:
                self._active_owner = None

    def _owns_input(self) -> bool:
        return not self.is_emergency_stopped and self._active_owner is _keyboard_owner.get()

    # -- Inspection & Window Management -------------------------------------

    def get_monitors(self) -> list[dict[str, Any]]:
        dll = self._require_dll()
        return self._call_json(dll.jarvis_get_monitors)

    def get_foreground_info(self) -> dict[str, Any]:
        dll = self._require_dll()
        return self._call_json(dll.jarvis_get_foreground_info, buf_size=16384)

    def enumerate_windows(self) -> list[dict[str, Any]]:
        dll = self._require_dll()
        return self._call_json(dll.jarvis_enumerate_windows, buf_size=262144)

    def get_focused_element(self) -> dict[str, Any]:
        dll = self._require_dll()
        return self._call_json(dll.jarvis_get_focused_element_info, buf_size=16384)

    def inspect_uia_tree(self, hwnd: int = 0, max_depth: int = 3) -> list[dict[str, Any]]:
        dll = self._require_dll()
        return self._call_json(
            dll.jarvis_inspect_uia_tree, int(hwnd), int(max_depth), buf_size=262144
        )

    def activate_window(self, hwnd: int) -> bool:
        dll = self._require_dll()
        with self._io_lock:
            return self._owns_input() and bool(dll.jarvis_activate_window(int(hwnd)))

    def position_window(self, hwnd: int, x: int, y: int, width: int, height: int) -> bool:
        dll = self._require_dll()
        with self._io_lock:
            if not self._owns_input() or not (0 < width <= 32768 and 0 < height <= 32768):
                return False
            return bool(
                dll.jarvis_position_window(int(hwnd), int(x), int(y), int(width), int(height))
            )

    def close_window(self, hwnd: int) -> bool:
        dll = self._require_dll()
        with self._io_lock:
            return self._owns_input() and bool(dll.jarvis_close_window(int(hwnd)))

    # -- Target Verification & Password Protection --------------------------

    def verify_target(
        self,
        *,
        expected_hwnd: int | None = None,
        expected_pid: int | None = None,
        expected_process: str | None = None,
        expected_title_substr: str | None = None,
        allow_password_field: bool = False,
    ) -> tuple[bool, str, dict[str, Any]]:
        """Verify foreground window identity, UIPI boundary, and password-field safety."""
        if self.is_emergency_stopped:
            return False, "Emergency stop is active", {}

        fg = self.get_foreground_info()
        hwnd = int(fg.get("hwnd") or 0)
        if not hwnd:
            return False, "No foreground window is active", fg
        if fg.get("elevated") or not fg.get("process") or not fg.get("pid"):
            return False, "Target window is protected by Windows UIPI / higher privilege level", fg

        if expected_hwnd and hwnd != int(expected_hwnd):
            return (
                False,
                (
                    f"Unexpected focus change: expected HWND {expected_hwnd}, "
                    f"got {hwnd} ('{fg.get('title', '')}')"
                ),
                fg,
            )
        if expected_pid and int(fg.get("pid") or 0) != int(expected_pid):
            return False, f"Target PID mismatch: expected {expected_pid}, got {fg.get('pid')}", fg
        if expected_process:
            proc = str(fg.get("process") or "").lower()
            if expected_process.lower() != proc:
                return (
                    False,
                    f"Target process mismatch: expected '{expected_process}', got '{proc}'",
                    fg,
                )
        if expected_title_substr:
            title = str(fg.get("title") or "").lower()
            if expected_title_substr.lower() not in title:
                return (
                    False,
                    (
                        f"Target window title mismatch: expected '{expected_title_substr}', "
                        f"got '{fg.get('title', '')}'"
                    ),
                    fg,
                )

        focused = self.get_focused_element()
        if (
            not focused.get("available")
            or not focused.get("is_enabled")
            or not focused.get("focus_id")
        ):
            return False, "Cannot verify focused UI Automation element", fg
        if focused.get("is_password") is not False:
            return False, "Password fields cannot receive automated input", fg
        fg["focus_id"] = focused["focus_id"]
        fg["control_type"] = focused.get("control_type")
        # Integrated terminals and command palettes also expose editable controls.
        if str(fg["process"]).casefold() == "code.exe":
            name = str(focused.get("name", "")).casefold()
            document = str(fg.get("title", "")).split(" - ", 1)[0].lstrip("\u25cf ").casefold()
            fg["local_code_editor"] = "terminal" not in name and (
                "editor content" in name
                or (bool(document) and name.startswith(document + ", editor"))
            )
        if self.get_foreground_info().get("hwnd") != hwnd:
            return False, "Foreground changed during target verification", fg

        return True, "verified", fg

    # -- Verified SendInput Keyboard & Mouse Execution ----------------------

    def send_character(self, ch: str) -> bool:
        """Send a single character via Win32 SendInput (UTF-16 surrogate safe, never clipboard)."""
        if self.is_emergency_stopped:
            return False
        dll = self._require_dll()
        with self._io_lock:
            if not self._owns_input() or len(ch) != 1 or 0xD800 <= ord(ch) <= 0xDFFF:
                return False
            if ch == "\n":
                down = dll.jarvis_send_virtual_key(_VK_MAP["return"], 0)
                up = dll.jarvis_send_virtual_key(_VK_MAP["return"], 1)
                return bool(down and up)
            if ch == "\r":
                return False
            if ch == "\t":
                down = dll.jarvis_send_virtual_key(_VK_MAP["tab"], 0)
                up = dll.jarvis_send_virtual_key(_VK_MAP["tab"], 1)
                return bool(down and up)

            encoded = ch.encode("utf-16-le")
            units = [
                int.from_bytes(encoded[i : i + 2], "little") for i in range(0, len(encoded), 2)
            ]
            if len(units) == 1:
                return bool(dll.jarvis_send_utf16_unit(units[0]))
            if len(units) == 2:
                return bool(dll.jarvis_send_utf16_surrogate_pair(units[0], units[1]))
            return False

    def press_virtual_key(self, key: str) -> bool:
        if self.is_emergency_stopped:
            return False
        dll = self._require_dll()
        vk = _resolve_vk(key)
        if vk is None:
            return False
        with self._io_lock:
            return self._owns_input() and bool(
                dll.jarvis_send_virtual_key(vk, 0) and dll.jarvis_send_virtual_key(vk, 1)
            )

    def send_hotkey(self, keys: list[str]) -> bool:
        if self.is_emergency_stopped or not keys:
            return False
        dll = self._require_dll()
        vks = [_resolve_vk(k) for k in keys]
        if any(v is None for v in vks):
            return False
        with self._io_lock:
            if not self._owns_input() or len(vks) > 8:
                return False
            pressed: list[int] = []
            ok = True
            try:
                for vk in vks:
                    if (
                        vk is None
                        or self.is_emergency_stopped
                        or not dll.jarvis_send_virtual_key(vk, 0)
                    ):
                        ok = False
                        break
                    pressed.append(vk)
            finally:
                for key in reversed(pressed):
                    if not dll.jarvis_send_virtual_key(key, 1):
                        ok = False
            return ok

    @property
    def last_mouse_status(self) -> dict[str, Any]:
        return dict(self._last_mouse_status)

    def get_cursor_pos(self) -> dict[str, int]:
        dll = self._require_dll()
        if not hasattr(dll, "jarvis_get_cursor_pos"):
            return {"x": 0, "y": 0}
        x = ctypes.c_int(0)
        y = ctypes.c_int(0)
        if dll.jarvis_get_cursor_pos(ctypes.byref(x), ctypes.byref(y)):
            return {"x": int(x.value), "y": int(y.value)}
        return {"x": 0, "y": 0}

    def drag_mouse(
        self,
        x: int,
        y: int,
        duration: float = 0.25,
        button: str = "left",
        *,
        start_x: int | None = None,
        start_y: int | None = None,
    ) -> bool:
        """Drag from current cursor or (start_x, start_y) to (x, y), always releasing the button."""
        if self.is_emergency_stopped:
            return False
        from ctypes import wintypes

        target = {"left": 0, "right": 1, "middle": 2}.get(str(button).lower())
        if target is None or not 0.02 <= float(duration) <= 5 or max(abs(x), abs(y)) > 131072:
            return False
        if (start_x is not None or start_y is not None) and (
            start_x is None
            or start_y is None
            or max(abs(start_x), abs(start_y)) > 131072
        ):
            return False
        dll = self._require_dll()
        with self._io_lock:
            if not self._owns_input():
                return False
            if start_x is not None and start_y is not None:
                if not dll.jarvis_send_mouse_move(int(start_x), int(start_y)):
                    return False
                sx, sy = int(start_x), int(start_y)
            else:
                start = wintypes.POINT()
                if not ctypes.windll.user32.GetCursorPos(ctypes.byref(start)):
                    return False
                sx, sy = int(start.x), int(start.y)
            if not dll.jarvis_mouse_button(target, 0):
                return False
            ok = True
            try:
                steps = max(2, round(float(duration) * 60))
                for i in range(1, steps + 1):
                    if self.is_emergency_stopped or not dll.jarvis_send_mouse_move(
                        round(sx + (x - sx) * i / steps),
                        round(sy + (y - sy) * i / steps),
                    ):
                        ok = False
                        break
                    time.sleep(float(duration) / steps)
            finally:
                released = dll.jarvis_mouse_button(target, 1)
            success = ok and bool(released)
        self._last_mouse_status = {
            "action": "drag_select" if start_x is not None else "drag",
            "start_x": sx,
            "start_y": sy,
            "x": int(x),
            "y": int(y),
            "button": button,
            "status": "ok" if success else "failed",
        }
        return success

    def move_mouse(self, x: int, y: int) -> bool:
        if self.is_emergency_stopped:
            return False
        dll = self._require_dll()
        with self._io_lock:
            ok = (
                self._owns_input()
                and max(abs(x), abs(y)) <= 131072
                and bool(dll.jarvis_send_mouse_move(int(x), int(y)))
            )
        self._last_mouse_status = {
            "action": "move",
            "x": int(x),
            "y": int(y),
            "status": "ok" if ok else "failed",
        }
        return ok

    def move_mouse_smooth(self, x: int, y: int, steps: int = 20, step_delay_ms: int = 6) -> bool:
        if self.is_emergency_stopped:
            return False
        if max(abs(x), abs(y)) > 131072:
            return False
        dll = self._require_dll()
        with self._io_lock:
            if not self._owns_input():
                return False
            if hasattr(dll, "jarvis_send_mouse_move_smooth"):
                ok = bool(
                    dll.jarvis_send_mouse_move_smooth(
                        int(x), int(y), int(steps), int(step_delay_ms)
                    )
                )
            else:
                ok = bool(dll.jarvis_send_mouse_move(int(x), int(y)))
        self._last_mouse_status = {
            "action": "smooth_move",
            "x": int(x),
            "y": int(y),
            "status": "ok" if ok else "failed",
        }
        return ok

    def click_uia_element(
        self, name_substr: str, hwnd: int = 0, button: str = "left", clicks: int = 1
    ) -> bool:
        if self.is_emergency_stopped or not name_substr.strip():
            return False
        dll = self._require_dll()
        if not hasattr(dll, "jarvis_click_uia_element"):
            raise RuntimeError("jarvis_desktop.dll must be rebuilt to support UIA element click.")
        btn_code = {"left": 0, "right": 1, "middle": 2}.get(button.lower())
        if btn_code is None or clicks not in (1, 2, 3):
            return False
        with self._io_lock:
            ok = self._owns_input() and bool(
                dll.jarvis_click_uia_element(
                    int(hwnd), name_substr.strip(), btn_code, int(clicks)
                )
            )
        self._last_mouse_status = {
            "action": "uia_click",
            "target": name_substr.strip(),
            "status": "ok" if ok else "not_found",
        }
        return ok

    def get_clipboard_text(self, max_chars: int = 32768) -> str:
        dll = self._require_dll()
        if not hasattr(dll, "jarvis_get_clipboard_text"):
            return ""
        buf_size = max(256, int(max_chars))
        while 0 < buf_size <= 1_048_576:
            buf = ctypes.create_unicode_buffer(buf_size)
            n = dll.jarvis_get_clipboard_text(buf, buf_size)
            if n >= 0:
                return buf.value if n > 0 else ""
            if -n <= buf_size:
                return ""
            buf_size = -n
        return ""

    def click_mouse(
        self, x: int | None = None, y: int | None = None, button: str = "left", clicks: int = 1
    ) -> bool:
        if self.is_emergency_stopped:
            return False
        dll = self._require_dll()
        btn_code = {"left": 0, "right": 1, "middle": 2}.get(button.lower())
        if (
            btn_code is None
            or clicks not in (1, 2, 3)
            or (x is None) != (y is None)
            or max(abs(x or 0), abs(y or 0)) > 131072
        ):
            return False
        cx = int(x) if x is not None else -2147483648
        cy = int(y) if y is not None else -2147483648
        with self._io_lock:
            ok = self._owns_input() and bool(
                dll.jarvis_send_mouse_click(cx, cy, btn_code, int(clicks))
            )
        self._last_mouse_status = {
            "action": "click",
            "x": x,
            "y": y,
            "button": button,
            "clicks": clicks,
            "status": "ok" if ok else "failed",
        }
        return ok

    def scroll_mouse(self, clicks: int) -> bool:
        if self.is_emergency_stopped:
            return False
        dll = self._require_dll()
        with self._io_lock:
            ok = (
                self._owns_input()
                and 0 < abs(clicks) <= 100
                and bool(dll.jarvis_send_mouse_scroll(int(clicks) * 120))
            )
        self._last_mouse_status = {
            "action": "scroll",
            "clicks": int(clicks),
            "status": "ok" if ok else "failed",
        }
        return ok

    def capture_screen_png(
        self,
        *,
        region: tuple[int, int, int, int] | None = None,
        monitor_index: int | None = None,
        backend: str = "gdi",
    ) -> tuple[bytes, dict[str, int]]:
        """Capture the selected monitor or GDI region without changing backend implicitly."""
        import io

        from PIL import Image

        dll = self._require_dll()
        if self.is_emergency_stopped or backend not in {"gdi", "wgc", "dxgi"}:
            raise RuntimeError("Capture unavailable or stopped")
        monitors = self.get_monitors()
        if region is not None and backend != "gdi":
            raise ValueError("A region requires the GDI backend")
        if region is not None:
            x, y, w, h = region
        elif monitor_index is not None and 0 <= monitor_index < len(monitors):
            m = monitors[monitor_index]
            x, y, w, h = int(m["left"]), int(m["top"]), int(m["width"]), int(m["height"])
        elif monitors and monitor_index is None:
            primary = next((m for m in monitors if m.get("primary")), monitors[0])
            x, y, w, h = (
                int(primary["left"]),
                int(primary["top"]),
                int(primary["width"]),
                int(primary["height"]),
            )
        else:
            raise ValueError("Unknown monitor")
        if (
            not 0 < w <= 16384
            or not 0 < h <= 16384
            or w * h > 33_554_432
            or max(abs(x), abs(y)) > 131072
        ):
            raise ValueError("Invalid capture bounds")

        buf_bytes = w * h * 4
        raw_buf = (ctypes.c_uint8 * buf_bytes)()
        copied = (
            dll.jarvis_capture_screen_bgra(x, y, w, h, raw_buf, buf_bytes)
            if backend == "gdi"
            else dll.jarvis_capture_monitor(
                x, y, w, h, raw_buf, buf_bytes, 1 if backend == "dxgi" else 2
            )
        )
        if copied != buf_bytes:
            raise RuntimeError(f"Native screen capture failed (code {copied})")

        img = Image.frombuffer("RGBA", (w, h), bytes(raw_buf), "raw", "BGRA", 0, 1)
        out = io.BytesIO()
        img.convert("RGB").save(out, format="PNG")
        return out.getvalue(), {"x": x, "y": y, "width": w, "height": h}


def _resolve_vk(key: str) -> int | None:
    k = (key or "").strip().lower()
    if k in _VK_MAP:
        return _VK_MAP[k]
    if len(k) == 1 and ("a" <= k <= "z" or "0" <= k <= "9"):
        return ord(k.upper())
    return None


native_desktop_engine = NativeDesktopEngine()
