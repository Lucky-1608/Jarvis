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
import math
import secrets
import time
from collections.abc import AsyncIterator
from contextlib import nullcontext
from dataclasses import dataclass, field
from typing import Any

import structlog

from jarvis.automation.desktop.native_engine import NativeDesktopEngine, native_desktop_engine
from jarvis.events.bus import Event, get_event_bus
from jarvis.security.policy import policy_engine

logger = structlog.get_logger(__name__)

TYPING_PROFILES: dict[str, dict[str, float]] = {
    "custom": {"wpm": 65.0, "sentence_pause_ms": 130.0, "paragraph_pause_ms": 240.0},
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
    expected_focus_id: str | None = None

    def resolved_delays(self) -> tuple[float, float, float, float]:
        if self.profile.lower() not in TYPING_PROFILES or not 1 <= self.max_queue_size <= 4096:
            raise ValueError("Invalid typing profile or queue size")
        if self.allow_password_field:
            raise ValueError("Password input is never automated")
        for value, low, high in (
            (self.wpm, 10, 600),
            (self.sentence_pause_ms, 0, 3000),
            (self.paragraph_pause_ms, 0, 5000),
        ):
            if value is not None and (not math.isfinite(value) or not low <= value <= high):
                raise ValueError("Invalid typing speed or pause")
        preset = TYPING_PROFILES[self.profile.lower()]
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


async def unicode_characters(chunks: AsyncIterator[str]) -> AsyncIterator[str]:
    """Reassemble UTF-16 pairs across stream boundaries and emit a single LF per CRLF."""
    high = 0
    after_cr = False
    size = 0
    async for chunk in chunks:
        if not isinstance(chunk, str):
            raise ValueError("Text chunks must be strings")
        size += len(chunk)
        if size > 100_000:
            raise ValueError("Typing budget exceeded")
        for char in chunk:
            value = ord(char)
            if high:
                if not 0xDC00 <= value <= 0xDFFF:
                    raise ValueError("Incomplete UTF-16 surrogate pair")
                char = chr(0x10000 + ((high - 0xD800) << 10) + value - 0xDC00)
                high = 0
            elif 0xD800 <= value <= 0xDBFF:
                high = value
                continue
            elif 0xDC00 <= value <= 0xDFFF or (value < 32 and char not in "\r\n\t"):
                raise ValueError("Unsupported input character")
            if after_cr and char == "\n":
                after_cr = False
                continue
            after_cr = char == "\r"
            yield "\n" if after_cr else char
    if high:
        raise ValueError("Truncated UTF-16 input")


class TypingScheduler:
    """Deterministic bounded-queue character-by-character typing scheduler."""

    def __init__(self, engine: NativeDesktopEngine | None = None) -> None:
        self._engine = engine or native_desktop_engine
        self._bus = get_event_bus()
        self._pause_event = asyncio.Event()
        self._pause_event.set()  # set = running, cleared = paused
        self._cancel_requested = False
        self._active_lock = asyncio.Lock()
        self._stop_event = asyncio.Event()
        self._status: TypingSessionState = TypingSessionState(session_id="none", state="idle")
        if self._engine is native_desktop_engine:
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
        self._stop_event.set()
        self._pause_event.set()
        if self._status.state in ("typing", "paused"):
            self._status.state = "cancelled"
        return self.status

    def emergency_stop(self) -> None:
        self._cancel_requested = True
        self._stop_event.set()
        self._pause_event.set()
        if self._status.state in ("typing", "paused"):
            self._status.state = "emergency_stopped"
            self._status.error = "Halted by emergency stop"

    async def _emit(
        self, event_type: str, user_id: int | None, organization_id: int | None
    ) -> None:
        await self._bus.publish(
            Event(
                type=event_type,
                data={k: v for k, v in self._status.to_dict().items() if k != "target_title"},
                source="desktop_typing",
                user_id=user_id,
                organization_id=organization_id,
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
        organization_id: int | None = None,
    ) -> dict[str, Any]:
        """Stream text character-by-character into the verified target window with backpressure."""
        cfg = config or TypingConfig()
        if self._active_lock.locked():
            raise RuntimeError("Another typing session owns the keyboard")
        guard = (
            self._engine.keyboard_session()
            if isinstance(self._engine, NativeDesktopEngine)
            else nullcontext()
        )
        with guard:
            return await self._run_stream(
                text_chunks,
                cfg,
                expected_hwnd,
                expected_pid,
                expected_process,
                expected_title_substr,
                user_id,
                organization_id,
            )

    async def _run_stream(
        self,
        text_chunks: AsyncIterator[str],
        cfg: TypingConfig,
        expected_hwnd: int | None,
        expected_pid: int | None,
        expected_process: str | None,
        expected_title_substr: str | None,
        user_id: int | None,
        organization_id: int | None,
    ) -> dict[str, Any]:
        wpm, base_delay, sent_pause, para_pause = cfg.resolved_delays()
        async with self._active_lock:
            self._stop_event = asyncio.Event()
            self._cancel_requested = False
            self._pause_event.set()

            ok, reason, fg = await asyncio.to_thread(
                self._engine.verify_target,
                expected_hwnd=expected_hwnd,
                expected_pid=expected_pid,
                expected_process=expected_process,
                expected_title_substr=expected_title_substr,
                allow_password_field=cfg.allow_password_field,
            )
            if ok and cfg.expected_focus_id and fg.get("focus_id") != cfg.expected_focus_id:
                ok, reason = False, "Focused element differs from the approved target"
            if ok and isinstance(self._engine, NativeDesktopEngine):
                process = str(fg["process"]).casefold()
                if process in {
                    "cmd.exe",
                    "powershell.exe",
                    "pwsh.exe",
                    "windowsterminal.exe",
                    "conhost.exe",
                    "wsl.exe",
                    "mintty.exe",
                    "bash.exe",
                }:
                    ok, reason = False, "Automated terminal input is disabled"
                if process == "code.exe" and not fg.get("local_code_editor"):
                    ok, reason = False, "Select the VS Code document editor"
                if fg.get("control_type") not in (50004, 50030):
                    ok, reason = False, "Select an editable text element"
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
                await self._emit("desktop.typing_error", user_id, organization_id)
                return self.status

            locked_hwnd = self._status.target_hwnd
            locked_pid = self._status.target_pid
            queue: asyncio.Queue[str | None] = asyncio.Queue(maxsize=cfg.max_queue_size)
            await self._emit("desktop.typing_started", user_id, organization_id)

            async def producer() -> None:
                async for ch in unicode_characters(text_chunks):
                    if self._cancel_requested or self._engine.is_emergency_stopped:
                        return
                    await queue.put(ch)
                    self._status.chars_queued += 1
                # Never await a sentinel during cancellation. The reader may have exited.
                await queue.put(None)

            def send_checked(ch: str) -> tuple[bool, str]:
                if self._cancel_requested:
                    return False, "Session stopped"
                valid, problem, current = self._engine.verify_target(
                    expected_hwnd=locked_hwnd or expected_hwnd,
                    expected_pid=locked_pid or expected_pid,
                    expected_process=expected_process,
                    expected_title_substr=expected_title_substr,
                    allow_password_field=False,
                )
                if not valid:
                    return False, problem
                if ch in {"\n", "\t"} and isinstance(self._engine, NativeDesktopEngine):
                    if current.get("process", "").lower() not in {"notepad.exe", "code.exe"}:
                        return False, "Enter and Tab are restricted to verified local editors"
                if current.get("process", "").lower() == "code.exe" and not current.get(
                    "local_code_editor"
                ):
                    return False, "Cannot verify VS Code document editor"
                if current.get("focus_id") != fg.get("focus_id"):
                    return False, "Focused element changed"
                if self._cancel_requested or self._engine.is_emergency_stopped:
                    return False, "Session stopped"
                if not self._engine.send_character(ch):
                    return False, "Win32 SendInput failed or was blocked by OS/UIPI"
                return True, ""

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

                        injection = asyncio.create_task(asyncio.to_thread(send_checked, ch))
                        try:
                            sent_ok, problem = await asyncio.shield(injection)
                        except asyncio.CancelledError:
                            # Never release exclusive keyboard ownership with a native call in
                            # flight.
                            await injection
                            raise
                        if not sent_ok:
                            if not self._cancel_requested:
                                self._status.state = "error"
                                self._status.error = problem
                            self._cancel_requested = True
                            break

                        self._status.chars_typed += 1
                        if self._status.chars_typed % 25 == 0:
                            await self._emit("desktop.typing_progress", user_id, organization_id)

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

            writer = asyncio.create_task(producer(), name="desktop.producer")
            reader = asyncio.create_task(consumer(), name="desktop.consumer")
            stopper = asyncio.create_task(self._stop_event.wait(), name="desktop.stop")
            try:
                done, _ = await asyncio.wait(
                    (writer, reader, stopper), return_when=asyncio.FIRST_COMPLETED
                )
                if writer in done:
                    writer.result()
                    if not self._cancel_requested and not self._engine.is_emergency_stopped:
                        await asyncio.wait((reader, stopper), return_when=asyncio.FIRST_COMPLETED)
                if reader.done():
                    reader.result()
                if not self._status.chars_typed and self._status.state == "typing":
                    self._status.state = "error"
                    self._status.error = "No input was delivered"
            except asyncio.CancelledError:
                self.cancel()
                raise
            except Exception as exc:
                self._cancel_requested = True
                self._status.state = "error"
                self._status.error = (
                    f"Typing interrupted ({type(exc).__name__}). No automatic replay."
                )
                logger.warning("desktop.stream_interrupted", error_type=type(exc).__name__)
            finally:
                for job in (writer, reader, stopper):
                    if not job.done():
                        job.cancel()
                await asyncio.gather(writer, reader, stopper, return_exceptions=True)
                self._status.finished_at = time.perf_counter()
            if self._status.state == "typing":
                self._status.state = (
                    "emergency_stopped"
                    if self._engine.is_emergency_stopped
                    else ("cancelled" if self._cancel_requested else "completed")
                )
            event = (
                "desktop.typing_error"
                if self._status.state == "error"
                else "desktop.typing_completed"
            )
            await self._emit(event, user_id, organization_id)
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
        organization_id: int | None = None,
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
            organization_id=organization_id,
        )


typing_scheduler = TypingScheduler()
