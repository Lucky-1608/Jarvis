"""
Jarvis OS — Desktop Window Manager (Native Win32 + Process/UIPI Identity + UIA).
"""

from __future__ import annotations

import sys
from typing import Any

import structlog

from jarvis.automation.desktop.native_engine import native_desktop_engine

logger = structlog.get_logger(__name__)


class WindowManager:
    """Manage application windows and monitors natively on Windows."""

    @classmethod
    def get_active_window(cls) -> dict[str, Any]:
        if sys.platform != "win32":
            return {"error": "Window management is currently only supported on Windows."}
        return native_desktop_engine.get_foreground_info()

    @classmethod
    def get_all_windows(cls) -> list[dict[str, Any]]:
        if sys.platform != "win32":
            return []
        return native_desktop_engine.enumerate_windows()

    @classmethod
    def get_monitors(cls) -> list[dict[str, Any]]:
        if sys.platform != "win32":
            return []
        return native_desktop_engine.get_monitors()

    @classmethod
    def activate_window(
        cls,
        title: str | None = None,
        *,
        hwnd: int | None = None,
        binding: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if sys.platform != "win32":
            return {"error": "Window management is currently only supported on Windows."}
        if hwnd:
            from jarvis.automation.desktop.tools import snapshot_target

            failed = {"action": "activate", "hwnd": hwnd, "status": "failed"}
            try:
                expected = snapshot_target(
                    "desktop_window_manager", {"action": "activate", "hwnd": hwnd, "title": title}
                )
                if binding is not None and binding != expected:
                    return failed
                if not native_desktop_engine.activate_window(hwnd):
                    return failed
                current = native_desktop_engine.get_foreground_info()
            except (OSError, RuntimeError, ValueError):
                return failed
            if current.get("elevated") is not False or any(
                current.get(key) != value for key, value in expected.items()
            ):
                return failed
            if title and title.casefold() not in current.get("title", "").casefold():
                return failed
            return {"action": "activate", **expected, "status": "success"}
        if not title:
            return {"error": "Provide window title or hwnd"}
        needle = title.strip().casefold()
        matches = [
            w
            for w in native_desktop_engine.enumerate_windows()
            if needle
            and (
                needle in str(w.get("title", "")).casefold()
                or needle == str(w.get("process", "")).casefold()
            )
        ]
        if len(matches) != 1:
            return {"error": "Select an unambiguous window handle", "status": "failed"}
        return cls.activate_window(
            hwnd=int(matches[0]["hwnd"]),
            binding={key: matches[0][key] for key in ("hwnd", "pid", "process")},
        )

    @classmethod
    def position_window(cls, hwnd: int, x: int, y: int, width: int, height: int) -> dict[str, Any]:
        if sys.platform != "win32":
            return {"error": "Window management is currently only supported on Windows."}
        ok = native_desktop_engine.position_window(hwnd, x, y, width, height)
        return {"action": "position", "hwnd": hwnd, "status": "success" if ok else "failed"}

    @classmethod
    def close_window(cls, hwnd: int) -> dict[str, Any]:
        if sys.platform != "win32":
            return {"error": "Window management is currently only supported on Windows."}
        ok = native_desktop_engine.close_window(hwnd)
        return {"action": "close", "hwnd": hwnd, "status": "success" if ok else "failed"}
