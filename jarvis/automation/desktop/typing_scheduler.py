"""
Jarvis OS — Real-Time Character-by-Character Typing Scheduler & Streaming Pipeline.

Implements:
- Bounded character queue with backpressure
- Typing profiles (slow, natural, fast, turbo, custom WPM)
- Natural sentence & paragraph pauses, whitespace & code formatting preservation
- UTF-16 surrogate-safe character iteration (never falls back to clipboard paste)
- Focus protection, target window/PID verification, password-field blocking
- Pause, resume, cancellation & immediate emergency stop
- Streaming LLM text -> Unicode-safe buffer -> character queue -> SendInput pipeline
"""

from __future__ import annotations

import asyncio
import secrets
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import structlog

from jarvis.automation.desktop.native_engine import NativeDesktopEngine, native_desktop_engine
from jarvis.events.bus import Event, get_event_bus
from jarvis.security.policy import policy_engine

logger = structlog.get_logger(__name__)

TYPING_PROFILES: dict[str, dict[str, float]] = {
    "slow": {"wpm": 35.0, "sentence_pause_ms": 220.0, "paragraph_pause_ms": 380.0},
    "natural": {"wpm": 65.0, "sentence_pause_ms": 130.0, "paragraph_pause_ms": 240.0},
    "fast": {"wpm": 115.0, "sentence_pause_ms": 55.0, "paragraph_pause_ms": 110.0},
    "turbo": {"wpm": 240.0, "sentence_pause_ms": 15.0, "paragraph_pause_ms": 30.0},
}


@dataclass
class TypingConfig:
    profile: str = "natural"
    wpm: float | None = None
    sentence_pause_ms: float | None = None
    paragraph_pause_ms: float | None = None
    max_queue_size: int = 4096
    allow_password_field: bool = False

    def resolved_delays(self) -> tuple[float, float, float, float]:
        preset = TYPING_PROFILES.get(self.profile.lower(), TYPING_PROFILES["natural"])
        wpm = max(10.0, min(600.0, float(self.wpm if self.wpm is not None else preset["wpm"])))
        chars_per_sec = (wpm * 5.0) / 60.0
        base_char_delay_s = 1.0 / chars_per_sec
        sent_pause_s = (
            float(
                self.sentence_pause_ms
                if self.sentence_pause_ms is not None
                else preset["sentence_pause_ms"]
            )
            / 1000.0
        )
        para_pause_s = (
            float(
                self.paragraph_pause_ms
                if self.paragraph_pause_ms is not None
                else preset["paragraph_pause_ms"]
            )
            / 1000.0
        )
        return wpm, base_char_delay_s, sent_pause_s, para_pause_s


@dataclass
class TypingSessionState:
    session_id: str
    state: str = (
        "idle"  # idle | typing | paused | completed | cancelled | error | emergency_stopped
    )
    profile: str = "natural"
    wpm_target: float = 65.0
    chars_queued: int = 0
    chars_typed: int = 0
    target_hwnd: int = 0
    target_pid: int = 0
    target_process: str = ""
    target_title: str = ""
    error: str | None = None
    started_at: float = field(default_factory=time.perf_counter)
    finished_at: float | None = None

    def to_dict(self) -> dict[str, Any]:
        elapsed = (self.finished_at or time.perf_counter()) - self.started_at
        actual_wpm = (
            ((self.chars_typed / 5.0) / (elapsed / 60.0))
            if elapsed > 0.1 and self.chars_typed
            else 0.0
        )
        return {
            "session_id": self.session_id,
            "state": self.state,
            "profile": self.profile,
            "wpm_target": self.wpm_target,
            "wpm_actual": round(actual_wpm, 1),
            "chars_queued": self.chars_queued,
            "chars_typed": self.chars_typed,
            "progress_pct": round((self.chars_typed / self.chars_queued) * 100.0, 1)
            if self.chars_queued
            else 0.0,
            "target_hwnd": self.target_hwnd,
            "target_pid": self.target_pid,
            "target_process": self.target_process,
            "target_title": self.target_title,
            "error": self.error,
        }


class TypingScheduler:
    """Deterministic bounded-queue character-by-character typing scheduler."""

    def __init__(self, engine: NativeDesktopEngine | None = None) -> None:
        self._engine = engine or native_desktop_engine
        self._bus = get_event_bus()
        self._pause_event = asyncio.Event()
        self._pause_event.set()  # set = running, cleared = paused
        self._cancel_requested = False
        self._active_lock = asyncio.Lock()
        self._status: TypingSessionState = TypingSessionState(session_id="none", state="idle")
        policy_engine.register_emergency_stop_hook(self.emergency_stop)

    @property
    def status(self) -> dict[str, Any]:
        return self._status.to_dict()

    def pause(self) -> dict[str, Any]:
        self._pause_event.clear()
        if self._status.state == "typing":
            self._status.state = "paused"
        return self.status

    def resume(self) -> dict[str, Any]:
        if not self._engine.is_emergency_stopped and not self._cancel_requested:
            if self._status.state == "paused":
                self._status.state = "typing"
            self._pause_event.set()
        return self.status

    def cancel(self) -> dict[str, Any]:
        self._cancel_requested = True
        self._pause_event.set()
        if self._status.state in ("typing", "paused"):
            self._status.state = "cancelled"
        return self.status

    def emergency_stop(self) -> None:
        self._cancel_requested = True
        self._pause_event.set()
        if self._status.state in ("typing", "paused"):
            self._status.state = "emergency_stopped"
            self._status.error = "Halted by emergency stop"

    async def _emit(self, event_type: str, user_id: int | None = None) -> None:
        await self._bus.publish(
            Event(
                type=event_type,
                data=self._status.to_dict(),
                source="desktop_typing",
                user_id=user_id,
            )
        )

    async def _cancellable_sleep(self, seconds: float) -> bool:
        """Sleep in short slices so pause/cancel/emergency stop respond immediately."""
        deadline = time.perf_counter() + max(0.0, seconds)
        while True:
            if self._cancel_requested or self._engine.is_emergency_stopped:
                return False
            await self._pause_event.wait()
            if self._cancel_requested or self._engine.is_emergency_stopped:
                return False
            rem = deadline - time.perf_counter()
            if rem <= 0:
                return True
            await asyncio.sleep(min(0.025, rem))

    async def type_stream(
        self,
        text_chunks: AsyncIterator[str],
        *,
        config: TypingConfig | None = None,
        expected_hwnd: int | None = None,
        expected_pid: int | None = None,
        expected_process: str | None = None,
        expected_title_substr: str | None = None,
        user_id: int | None = None,
    ) -> dict[str, Any]:
        """Stream text character-by-character into the verified target window with backpressure."""
        cfg = config or TypingConfig()
        wpm, base_delay, sent_pause, para_pause = cfg.resolved_delays()

        async with self._active_lock:
            self._cancel_requested = False
            self._pause_event.set()

            ok, reason, fg = self._engine.verify_target(
                expected_hwnd=expected_hwnd,
                expected_pid=expected_pid,
                expected_process=expected_process,
                expected_title_substr=expected_title_substr,
                allow_password_field=cfg.allow_password_field,
            )
            session_id = f"type_{secrets.token_hex(6)}"
            self._status = TypingSessionState(
                session_id=session_id,
                state="typing" if ok else "error",
                profile=cfg.profile,
                wpm_target=wpm,
                target_hwnd=int(fg.get("hwnd") or expected_hwnd or 0),
                target_pid=int(fg.get("pid") or expected_pid or 0),
                target_process=str(fg.get("process") or expected_process or ""),
                target_title=str(fg.get("title") or expected_title_substr or ""),
                error=None if ok else reason,
            )
            if not ok:
                self._status.finished_at = time.perf_counter()
                await self._emit("desktop.typing_error", user_id=user_id)
                return self.status

            locked_hwnd = self._status.target_hwnd
            locked_pid = self._status.target_pid
            queue: asyncio.Queue[str | None] = asyncio.Queue(maxsize=max(64, cfg.max_queue_size))
            await self._emit("desktop.typing_started", user_id=user_id)

            async def producer() -> None:
                try:
                    async for chunk in text_chunks:
                        if self._cancel_requested or self._engine.is_emergency_stopped:
                            break
                        for ch in chunk:
                            if self._cancel_requested or self._engine.is_emergency_stopped:
                                break
                            # Bounded queue enforces backpressure if producer outpaces typing
                            await queue.put(ch)
                            self._status.chars_queued += 1
                finally:
                    await queue.put(None)

            async def consumer() -> None:
                prev_ch = ""
                while True:
                    ch = await queue.get()
                    try:
                        if ch is None:
                            break
                        if self._cancel_requested or self._engine.is_emergency_stopped:
                            self._status.state = (
                                "emergency_stopped"
                                if self._engine.is_emergency_stopped
                                else "cancelled"
                            )
                            break
                        await self._pause_event.wait()
                        if self._cancel_requested or self._engine.is_emergency_stopped:
                            self._status.state = (
                                "emergency_stopped"
                                if self._engine.is_emergency_stopped
                                else "cancelled"
                            )
                            break

                        # Focus & password guard before keystroke injection
                        focus_ok, focus_err, _ = self._engine.verify_target(
                            expected_hwnd=locked_hwnd or expected_hwnd,
                            expected_pid=locked_pid or expected_pid,
                            allow_password_field=cfg.allow_password_field,
                        )
                        if not focus_ok:
                            self._status.state = "error"
                            self._status.error = focus_err
                            self._cancel_requested = True
                            break

                        sent_ok = await asyncio.to_thread(self._engine.send_character, ch)
                        if not sent_ok:
                            self._status.state = "error"
                            self._status.error = "Win32 SendInput failed or was blocked by OS/UIPI"
                            self._cancel_requested = True
                            break

                        self._status.chars_typed += 1
                        if self._status.chars_typed % 25 == 0:
                            await self._emit("desktop.typing_progress", user_id=user_id)

                        delay = base_delay
                        if ch == "\n" and prev_ch == "\n":
                            delay += para_pause
                        elif ch in (".", "!", "?") and prev_ch not in (".", "!", "?"):
                            delay += sent_pause
                        prev_ch = ch
                        if not await self._cancellable_sleep(delay):
                            break
                    finally:
                        queue.task_done()

            await asyncio.gather(producer(), consumer())
            self._status.finished_at = time.perf_counter()
            if self._status.state == "typing":
                self._status.state = (
                    "emergency_stopped"
                    if self._engine.is_emergency_stopped
                    else ("cancelled" if self._cancel_requested else "completed")
                )
            await self._emit("desktop.typing_completed", user_id=user_id)
            return self.status

    async def type_text(
        self,
        text: str,
        *,
        config: TypingConfig | None = None,
        expected_hwnd: int | None = None,
        expected_pid: int | None = None,
        expected_process: str | None = None,
        expected_title_substr: str | None = None,
        user_id: int | None = None,
    ) -> dict[str, Any]:
        async def _chunks() -> AsyncIterator[str]:
            # Feed incrementally in small slices to exercise bounded queue & cancellation
            step = 16
            for i in range(0, len(text), step):
                yield text[i : i + step]

        return await self.type_stream(
            _chunks(),
            config=config,
            expected_hwnd=expected_hwnd,
            expected_pid=expected_pid,
            expected_process=expected_process,
            expected_title_substr=expected_title_substr,
            user_id=user_id,
        )


typing_scheduler = TypingScheduler()
