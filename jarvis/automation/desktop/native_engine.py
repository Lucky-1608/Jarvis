"""
Jarvis OS — Native Windows Desktop Engine (ctypes bridge to jarvis_desktop.dll).

Provides deterministic, policy-aware, verified Win32 desktop interaction:
- Verified SendInput Unicode character-by-character input (UTF-16 surrogate safe)
- Target process, window identity, UIPI elevation & focus protection
- Microsoft UI Automation (UIA) focused-element & password-field guards
- Multi-monitor virtual desktop coordinate mapping & DPI awareness
- Native BitBlt/DIB screen capture
- Exclusive keyboard/mouse ownership lock & immediate emergency stop
"""

from __future__ import annotations

import ctypes
import json
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import structlog

from jarvis.security.policy import policy_engine

logger = structlog.get_logger(__name__)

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
        self._io_lock = threading.Lock()
        self._emergency_stopped = threading.Event()
        self._active_owner: str | None = None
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

            dll.jarvis_capture_screen_bgra.argtypes = [
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.POINTER(ctypes.c_uint8),
                ctypes.c_int,
            ]
            dll.jarvis_capture_screen_bgra.restype = ctypes.c_int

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
        buf = ctypes.create_unicode_buffer(buf_size)
        fn(*args, buf, buf_size)
        raw = buf.value or "{}"
        return json.loads(raw)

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
            return bool(dll.jarvis_activate_window(int(hwnd)))

    def position_window(self, hwnd: int, x: int, y: int, width: int, height: int) -> bool:
        dll = self._require_dll()
        with self._io_lock:
            return bool(
                dll.jarvis_position_window(int(hwnd), int(x), int(y), int(width), int(height))
            )

    def close_window(self, hwnd: int) -> bool:
        dll = self._require_dll()
        with self._io_lock:
            return bool(dll.jarvis_close_window(int(hwnd)))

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
        if fg.get("elevated") and not fg.get("process"):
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
            if expected_process.lower() not in proc:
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

        if not allow_password_field:
            focused = self.get_focused_element()
            if focused.get("is_password"):
                return (
                    False,
                    "Refused automatic input into password field without explicit authorization",
                    fg,
                )

        return True, "verified", fg

    # -- Verified SendInput Keyboard & Mouse Execution ----------------------

    def send_character(self, ch: str) -> bool:
        """Send a single character via Win32 SendInput (UTF-16 surrogate safe, never clipboard)."""
        if self.is_emergency_stopped:
            return False
        dll = self._require_dll()
        with self._io_lock:
            if ch == "\n":
                down = dll.jarvis_send_virtual_key(_VK_MAP["return"], 0)
                up = dll.jarvis_send_virtual_key(_VK_MAP["return"], 1)
                return bool(down and up)
            if ch == "\r":
                return True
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
            return bool(dll.jarvis_send_virtual_key(vk, 0) and dll.jarvis_send_virtual_key(vk, 1))

    def send_hotkey(self, keys: list[str]) -> bool:
        if self.is_emergency_stopped or not keys:
            return False
        dll = self._require_dll()
        vks = [_resolve_vk(k) for k in keys]
        if any(v is None for v in vks):
            return False
        with self._io_lock:
            for vk in vks:
                if not dll.jarvis_send_virtual_key(int(vk), 0):
                    return False
            ok = True
            for vk in reversed(vks):
                if not dll.jarvis_send_virtual_key(int(vk), 1):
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

    def move_mouse(self, x: int, y: int) -> bool:
        if self.is_emergency_stopped:
            return False
        dll = self._require_dll()
        with self._io_lock:
            ok = bool(dll.jarvis_send_mouse_move(int(x), int(y)))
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
        dll = self._require_dll()
        with self._io_lock:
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

    def drag_mouse(
        self,
        start_x: int,
        start_y: int,
        end_x: int,
        end_y: int,
        button: str = "left",
        steps: int = 24,
        step_delay_ms: int = 8,
    ) -> bool:
        if self.is_emergency_stopped:
            return False
        dll = self._require_dll()
        if not hasattr(dll, "jarvis_send_mouse_drag"):
            raise RuntimeError(
                "jarvis_desktop.dll must be rebuilt to support native C++ drag/select."
            )
        btn_code = {"left": 0, "right": 1, "middle": 2}.get(button.lower(), 0)
        with self._io_lock:
            ok = bool(
                dll.jarvis_send_mouse_drag(
                    int(start_x),
                    int(start_y),
                    int(end_x),
                    int(end_y),
                    btn_code,
                    int(steps),
                    int(step_delay_ms),
                )
            )
        self._last_mouse_status = {
            "action": "drag_select",
            "x": int(end_x),
            "y": int(end_y),
            "start_x": int(start_x),
            "start_y": int(start_y),
            "button": button,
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
        btn_code = {"left": 0, "right": 1, "middle": 2}.get(button.lower(), 0)
        with self._io_lock:
            ok = bool(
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
        buf = ctypes.create_unicode_buffer(max_chars)
        n = dll.jarvis_get_clipboard_text(buf, max_chars)
        return buf.value if n > 0 else ""

    def click_mouse(
        self, x: int | None = None, y: int | None = None, button: str = "left", clicks: int = 1
    ) -> bool:
        if self.is_emergency_stopped:
            return False
        dll = self._require_dll()
        btn_code = {"left": 0, "right": 1, "middle": 2}.get(button.lower(), 0)
        cx = int(x) if x is not None else -2147483648
        cy = int(y) if y is not None else -2147483648
        with self._io_lock:
            ok = bool(dll.jarvis_send_mouse_click(cx, cy, btn_code, int(clicks)))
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
            ok = bool(dll.jarvis_send_mouse_scroll(int(clicks) * 120))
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
    ) -> tuple[bytes, dict[str, int]]:
        """Capture full monitor or region using native GDI BitBlt and encode PNG via Pillow."""
        import io

        from PIL import Image

        dll = self._require_dll()
        monitors = self.get_monitors()
        if region is not None:
            x, y, w, h = region
        elif monitor_index is not None and 0 <= monitor_index < len(monitors):
            m = monitors[monitor_index]
            x, y, w, h = int(m["left"]), int(m["top"]), int(m["width"]), int(m["height"])
        elif monitors:
            primary = next((m for m in monitors if m.get("primary")), monitors[0])
            x, y, w, h = (
                int(primary["left"]),
                int(primary["top"]),
                int(primary["width"]),
                int(primary["height"]),
            )
        else:
            x, y, w, h = 0, 0, 1920, 1080

        buf_bytes = w * h * 4
        raw_buf = (ctypes.c_uint8 * buf_bytes)()
        copied = dll.jarvis_capture_screen_bgra(x, y, w, h, raw_buf, buf_bytes)
        if copied <= 0:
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
