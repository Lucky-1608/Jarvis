"""
Jarvis OS — Desktop Keyboard Automation (Native Win32 SendInput + Typing Scheduler).
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import AsyncIterator
from typing import Any

import structlog

from jarvis.automation.desktop.native_engine import native_desktop_engine
from jarvis.automation.desktop.typing_scheduler import TypingConfig, typing_scheduler

logger = structlog.get_logger(__name__)


async def generated_text(prompt: str, user_id: int | None) -> AsyncIterator[str]:
    """Only forward text deltas. Never restart a partly typed generation."""
    from jarvis.providers.base import Message
    from jarvis.server.dependencies import get_brain

    if re.search(
        r"(?i)\b(password|passcode|credit card|secret|api[_ -]?key|token|purchase|checkout)\b",
        prompt,
    ):
        raise ValueError("Sensitive work requires a reviewed literal draft")
    async for chunk in get_brain().router.chat_stream(
        [
            Message(
                role="system",
                content="Generate plain document text only. No actions or credentials.",
            ),
            Message(role="user", content=prompt),
        ],
        max_tokens=1500,
        user_id=user_id,
    ):
        if chunk.type in {"error", "cancelled", "tool_call"} or chunk.error or chunk.tool_calls:
            raise RuntimeError("Generation interrupted")
        if chunk.content:
            yield chunk.content
        if chunk.done:
            return
    raise ConnectionError("Generation ended without a terminal event")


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
        expected_pid: int | None = None,
        expected_focus_id: str | None = None,
        expected_process: str | None = None,
        expected_title: str | None = None,
        allow_password_field: bool = False,
    ) -> dict[str, Any]:
        from jarvis.tools.execution_context import tool_actor

        actor = tool_actor.get()
        resolved_wpm = wpm
        if resolved_wpm is None and interval is not None and interval > 0:
            resolved_wpm = max(10.0, min(600.0, (1.0 / interval) * 60.0 / 5.0))
        cfg = TypingConfig(
            profile=profile,
            expected_focus_id=expected_focus_id,
            wpm=resolved_wpm,
            allow_password_field=allow_password_field,
        )
        res = await typing_scheduler.type_text(
            text,
            config=cfg,
            expected_hwnd=expected_hwnd,
            expected_pid=expected_pid,
            user_id=actor.user_id if actor else None,
            organization_id=actor.organization_id if actor else None,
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
