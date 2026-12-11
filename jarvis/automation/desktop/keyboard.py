"""
Jarvis OS — Desktop Keyboard Automation (Native Win32 SendInput + Typing Scheduler).
"""

from __future__ import annotations

import asyncio
from typing import Any

import structlog

from jarvis.automation.desktop.native_engine import native_desktop_engine
from jarvis.automation.desktop.typing_scheduler import TypingConfig, typing_scheduler

logger = structlog.get_logger(__name__)


class KeyboardController:
    """Controls the physical keyboard via NativeDesktopEngine (never clipboard paste)."""

    @classmethod
    async def type_text(
        cls,
        text: str,
        interval: float | None = None,
        *,
        profile: str = "natural",
        wpm: float | None = None,
        expected_hwnd: int | None = None,
        expected_process: str | None = None,
        expected_title: str | None = None,
        allow_password_field: bool = False,
    ) -> dict[str, Any]:
        resolved_wpm = wpm
        if resolved_wpm is None and interval is not None and interval > 0:
            resolved_wpm = max(10.0, min(600.0, (1.0 / interval) * 60.0 / 5.0))
        cfg = TypingConfig(
            profile=profile,
            wpm=resolved_wpm,
            allow_password_field=allow_password_field,
        )
        res = await typing_scheduler.type_text(
            text,
            config=cfg,
            expected_hwnd=expected_hwnd,
            expected_process=expected_process,
            expected_title_substr=expected_title,
        )
        logger.info("keyboard.typed", chars_typed=res.get("chars_typed"), state=res.get("state"))
        if res.get("state") in ("error", "emergency_stopped") and res.get("error"):
            raise RuntimeError(str(res["error"]))
        return {"action": "type", **res}

    @classmethod
    async def press_key(cls, key: str) -> dict[str, Any]:
        ok = await asyncio.to_thread(native_desktop_engine.press_virtual_key, key)
        if not ok:
            raise RuntimeError(f"Native SendInput failed for key '{key}'")
        logger.info("keyboard.pressed", key=key)
        return {"action": "press", "key": key, "status": "success"}

    @classmethod
    async def hotkey(cls, *keys: str) -> dict[str, Any]:
        ok = await asyncio.to_thread(native_desktop_engine.send_hotkey, list(keys))
        if not ok:
            raise RuntimeError(f"Native SendInput failed for hotkey {keys}")
        logger.info("keyboard.hotkey", keys=keys)
        return {"action": "hotkey", "keys": list(keys), "status": "success"}
