"""
Jarvis OS — Desktop Mouse Automation (Native Win32 SendInput + Multi-Monitor Virtual Desktop).
"""

from __future__ import annotations

import asyncio
from typing import Any

import structlog

from jarvis.automation.desktop.native_engine import native_desktop_engine

logger = structlog.get_logger(__name__)


class MouseController:
    """Controls the physical mouse via NativeDesktopEngine (Win32 C++ SendInput)."""

    @classmethod
    async def get_cursor_pos(cls) -> dict[str, int]:
        return await asyncio.to_thread(native_desktop_engine.get_cursor_pos)

    @classmethod
    async def move_to(
        cls, x: int, y: int, duration: float = 0.0, smooth: bool = False
    ) -> dict[str, Any]:
        if smooth or duration > 0.0:
            steps = max(8, min(90, int(duration * 60))) if duration > 0.0 else 20
            step_delay_ms = max(2, min(20, int((duration * 1000) / steps))) if duration > 0.0 else 6
            ok = await asyncio.to_thread(
                native_desktop_engine.move_mouse_smooth, int(x), int(y), steps, step_delay_ms
            )
            action = "smooth_move"
        else:
            ok = await asyncio.to_thread(native_desktop_engine.move_mouse, int(x), int(y))
            action = "move"
        if not ok:
            raise RuntimeError("Native SendInput mouse move failed or emergency stop is active.")
        logger.info("mouse.moved", x=x, y=y, action=action)
        return {"action": action, "x": x, "y": y, "status": "success"}

    @classmethod
    async def click(
        cls,
        x: int | None = None,
        y: int | None = None,
        button: str = "left",
        clicks: int = 1,
    ) -> dict[str, Any]:
        ok = await asyncio.to_thread(native_desktop_engine.click_mouse, x, y, button, clicks)
        if not ok:
            raise RuntimeError("Native SendInput mouse click failed or emergency stop is active.")
        logger.info("mouse.clicked", x=x, y=y, button=button, clicks=clicks)
        return {
            "action": "click",
            "x": x,
            "y": y,
            "button": button,
            "clicks": clicks,
            "status": "success",
        }

    @classmethod
    async def scroll(cls, clicks: int) -> dict[str, Any]:
        ok = await asyncio.to_thread(native_desktop_engine.scroll_mouse, int(clicks))
        if not ok:
            raise RuntimeError("Native SendInput mouse scroll failed or emergency stop is active.")
        logger.info("mouse.scrolled", clicks=clicks)
        return {"action": "scroll", "clicks": clicks, "status": "success"}

    @classmethod
    async def drag_to(
        cls,
        x: int,
        y: int,
        duration: float = 0.25,
        button: str = "left",
        start_x: int | None = None,
        start_y: int | None = None,
    ) -> dict[str, Any]:
        if native_desktop_engine.is_emergency_stopped:
            raise RuntimeError("Emergency stop is active.")
        if (start_x is not None) != (start_y is not None):
            cur = await cls.get_cursor_pos()
            start_x = cur["x"] if start_x is None else start_x
            start_y = cur["y"] if start_y is None else start_y
        ok = await asyncio.to_thread(
            native_desktop_engine.drag_mouse,
            int(x),
            int(y),
            float(duration),
            button,
            start_x=int(start_x) if start_x is not None else None,
            start_y=int(start_y) if start_y is not None else None,
        )
        if not ok:
            raise RuntimeError(
                "Native SendInput mouse drag/select failed or emergency stop is active."
            )
        logger.info("mouse.dragged", start_x=start_x, start_y=start_y, x=x, y=y, button=button)
        result: dict[str, Any] = {
            "action": "drag_select" if start_x is not None else "drag",
            "x": int(x),
            "y": int(y),
            "button": button,
            "status": "success",
        }
        if start_x is not None and start_y is not None:
            result["start_x"] = int(start_x)
            result["start_y"] = int(start_y)
        return result

    @classmethod
    async def click_element(
        cls, name: str, hwnd: int = 0, button: str = "left", clicks: int = 1
    ) -> dict[str, Any]:
        ok = await asyncio.to_thread(
            native_desktop_engine.click_uia_element, name, int(hwnd), button, int(clicks)
        )
        if not ok:
            raise RuntimeError(f"UIA element '{name}' not found or click blocked.")
        logger.info("mouse.uia_clicked", name=name, hwnd=hwnd, button=button, clicks=clicks)
        return {
            "action": "uia_click",
            "name": name,
            "hwnd": int(hwnd),
            "button": button,
            "clicks": int(clicks),
            "status": "success",
        }
