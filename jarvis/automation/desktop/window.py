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
        cls, title: str | None = None, *, hwnd: int | None = None
    ) -> dict[str, Any]:
        if sys.platform != "win32":
            return {"error": "Window management is currently only supported on Windows."}
        if hwnd:
            ok = native_desktop_engine.activate_window(hwnd)
            return {"action": "activate", "hwnd": hwnd, "status": "success" if ok else "failed"}
        if not title:
            return {"error": "Provide window title or hwnd"}
        needle = title.lower()
        for win in native_desktop_engine.enumerate_windows():
            if (
                needle in str(win.get("title", "")).lower()
                or needle in str(win.get("process", "")).lower()
            ):
                ok = native_desktop_engine.activate_window(int(win["hwnd"]))
                logger.info("window.activated", title=win.get("title"), hwnd=win.get("hwnd"), ok=ok)
                return {"action": "activate", **win, "status": "success" if ok else "failed"}
        return {"error": f"No window found matching '{title}'"}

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
