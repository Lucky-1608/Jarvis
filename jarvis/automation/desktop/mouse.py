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
    """Controls the physical mouse via NativeDesktopEngine."""

    @classmethod
    async def move_to(cls, x: int, y: int, duration: float = 0.0) -> dict[str, Any]:
        ok = await asyncio.to_thread(native_desktop_engine.move_mouse, int(x), int(y))
        if not ok:
            raise RuntimeError("Native SendInput mouse move failed or emergency stop is active.")
        logger.info("mouse.moved", x=x, y=y)
        return {"action": "move", "x": x, "y": y, "status": "success"}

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
        cls, x: int, y: int, duration: float = 0.25, button: str = "left"
    ) -> dict[str, Any]:
        try:
            import pyautogui
        except ImportError as exc:
            raise RuntimeError("pyautogui is required for interpolated drag_to.") from exc
        if native_desktop_engine.is_emergency_stopped:
            raise RuntimeError("Emergency stop is active.")
        await asyncio.to_thread(pyautogui.dragTo, x, y, duration, button=button)
        logger.info("mouse.dragged", x=x, y=y, button=button)
        return {"action": "drag", "x": x, "y": y, "button": button, "status": "success"}
