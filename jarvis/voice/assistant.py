"""
Jarvis OS — Voice Assistant Loop.

The complete voice interaction pipeline that ties together:
  Wake Word → STT → Brain → TTS

Spec Volume 7 Audio Pipeline:
  Microphone → Wake Word → STT → Router → Planner → Executor → TTS

This module provides the high-level ``VoiceAssistant`` class
that manages the entire conversational voice loop.
"""

from __future__ import annotations

import asyncio
import re
import time
from collections import deque
from enum import Enum, StrEnum
from typing import Any

import structlog

from jarvis.events.bus import Event, get_event_bus
from jarvis.server.auth import AuthPrincipal
from jarvis.voice import voice_id

logger = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# TTS echo suppression & STT mishearing cleanup (OpenUltron parity)
# ---------------------------------------------------------------------------
_SAID: deque[tuple[float, str]] = deque(maxlen=40)

_HEARD_FIXES: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(r"\b(bug|buck|bag|bugs)\s+(boundary|boundaries|boundry|bunty)\b", re.I),
        "bug bounty",
    ),
    (re.compile(r"\babove\s+boundary\s+(?=program|report|hunt)", re.I), "bug bounty "),
    (
        re.compile(r"\b(?:sentinal|centinel|centennial|sentinel's)\b(?=\s+mode)", re.I),
        "sentinel",
    ),
    (
        re.compile(r"\b(?:jarvas|jarviss|jarves|javis|garvis)\b", re.I),
        "Jarvis",
    ),
    (
        re.compile(r"\b(?:pie\s+test|pi\s+test)\b", re.I),
        "pytest",
    ),
]

_LEARN_VOICE_RE = re.compile(
    r"^\s*(?:please\s+)?(?:learn|train on|record|set up|remember)"
    r"\s+my\s+voice(?:\s+please)?[.!]?\s*$",
    re.I,
)
_FORGET_VOICE_RE = re.compile(
    r"^\s*(?:please\s+)?(?:forget|delete|reset)\s+my\s+voice(?:\s+please)?[.!]?\s*$",
    re.I,
)


def remember_said(text: str) -> None:
    """Record a recently spoken Jarvis utterance for echo suppression."""
    if text and text.strip():
        _SAID.append((time.time(), text.strip()))


def clear_said_history() -> None:
    """Clear recorded TTS utterances (used in tests and session resets)."""
    _SAID.clear()


def is_own_echo(heard: str, *, window_s: float = 20.0) -> bool:
    """Return True if *heard* is largely Jarvis's own recent TTS output echoed back.

    Requires at least 4 heard words with >= 70% covered by 3+ consecutive word
    runs matching utterances spoken within the last ``window_s`` seconds
    (using 4-character prefix matching to tolerate minor STT drift).
    """
    h = re.findall(r"[a-z0-9']+", (heard or "").lower())
    if len(h) < 4:
        return False
    now = time.time()
    recent = " ".join(t for at, t in _SAID if now - at < window_s).lower()
    p = re.findall(r"[a-z0-9']+", recent)
    if len(p) < 3:
        return False

    def _same(a: str, b: str) -> bool:
        return a == b or (len(a) >= 4 and b.startswith(a[:4]))

    matched = [False] * len(h)
    for i in range(len(h)):
        for j in range(len(p)):
            k = 0
            while i + k < len(h) and j + k < len(p) and _same(h[i + k], p[j + k]):
                k += 1
            if k >= 3:
                matched[i : i + k] = [True] * k
    return sum(matched) >= 0.7 * len(h)


def _fix_heard(text: str) -> str:
    """Apply deterministic regex corrections for common STT mishearings."""
    if not text:
        return text
    cleaned = text
    for pattern, replacement in _HEARD_FIXES:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned


fix_heard = _fix_heard


class VoiceState(StrEnum):
    __str__ = Enum.__str__
    IDLE = "idle"
    LISTENING = "listening"
    TRANSCRIBING = "transcribing"
    PROCESSING = "processing"
    EXECUTING = "executing"
    SPEAKING = "speaking"
    ERROR = "error"


class VoiceStateMachine:
    """Explicit state machine managing voice session transitions, barge-in, and recovery."""

    _VALID_TRANSITIONS: dict[VoiceState, set[VoiceState]] = {
        VoiceState.IDLE: {
            VoiceState.LISTENING,
            VoiceState.PROCESSING,
            VoiceState.SPEAKING,
            VoiceState.ERROR,
        },
        VoiceState.LISTENING: {VoiceState.TRANSCRIBING, VoiceState.IDLE, VoiceState.ERROR},
        VoiceState.TRANSCRIBING: {VoiceState.PROCESSING, VoiceState.IDLE, VoiceState.ERROR},
        VoiceState.PROCESSING: {
            VoiceState.EXECUTING,
            VoiceState.SPEAKING,
            VoiceState.IDLE,
            VoiceState.ERROR,
        },
        VoiceState.EXECUTING: {VoiceState.SPEAKING, VoiceState.IDLE, VoiceState.ERROR},
        VoiceState.SPEAKING: {VoiceState.IDLE, VoiceState.LISTENING, VoiceState.ERROR},
        VoiceState.ERROR: {VoiceState.IDLE},
    }

    def __init__(self) -> None:
        self.state: VoiceState = VoiceState.IDLE
        self.last_error: str | None = None
        self.selected_input_device: int | None = None
        self.selected_output_device: int | None = None
        self.interrupted: bool = False

    def transition(self, target: VoiceState, *, error: str | None = None) -> VoiceState:
        if target != self.state and target not in self._VALID_TRANSITIONS.get(self.state, set()):
            # Always allow recovery back to IDLE or ERROR
            if target not in (VoiceState.IDLE, VoiceState.ERROR):
                raise ValueError(f"Invalid voice transition: {self.state.value} -> {target.value}")
        self.state = target
        self.last_error = error if target == VoiceState.ERROR else None
        if target != VoiceState.SPEAKING:
            self.interrupted = False
        return self.state

    def cancel_to_idle(self) -> VoiceState:
        self.interrupted = True
        self.state = VoiceState.IDLE
        self.last_error = None
        return self.state

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": self.state.value,
            "last_error": self.last_error,
            "selected_input_device": self.selected_input_device,
            "selected_output_device": self.selected_output_device,
            "interrupted": self.interrupted,
        }


def list_audio_devices() -> dict[str, Any]:
    """Enumerate local audio input/output devices cleanly without crashing if sounddevice is
    absent."""
    try:
        import sounddevice as sd

        devices = sd.query_devices()
        inputs = []
        outputs = []
        for idx, d in enumerate(devices):
            entry = {
                "index": idx,
                "name": str(d.get("name", f"Device {idx}")),
                "max_input_channels": int(d.get("max_input_channels", 0)),
                "max_output_channels": int(d.get("max_output_channels", 0)),
                "default_samplerate": float(d.get("default_samplerate", 16000.0)),
            }
            if entry["max_input_channels"] > 0:
                inputs.append(entry)
            if entry["max_output_channels"] > 0:
                outputs.append(entry)
        return {"available": True, "inputs": inputs, "outputs": outputs}
    except Exception as exc:
        return {"available": False, "inputs": [], "outputs": [], "error": str(exc)}


class VoiceAssistant:
    """
    Full voice assistant combining wake word, STT, Brain, and TTS.

    Modes:
    - **Wake Word Mode**: Listens for "Jarvis", then processes one command.
    - **Push-to-Talk Mode**: Records when triggered, processes, responds.
    - **Continuous Mode**: Always listening (no wake word required).
    """

    def __init__(self) -> None:
        self._bus = get_event_bus()
        self._active = False
        self._mode = "push_to_talk"  # Default mode
        self.state_machine = VoiceStateMachine()
        self._session: asyncio.Task[Any] | None = None
        self._principal: AuthPrincipal | None = None

        # Lazy-loaded components
        self._brain: Any = None
        self._stt: Any = None
        self._tts: Any = None
        self._recorder: Any = None
        self._wake_word: Any = None

    async def _set_state(self, target: VoiceState, *, error: str | None = None) -> None:
        self.state_machine.transition(target, error=error)
        await self._publish_state()

    async def _publish_state(self) -> None:
        actor = self._principal
        await self._bus.publish(
            Event(
                type="voice.state_changed",
                user_id=actor.user_id if actor else None,
                organization_id=actor.organization_id if actor else None,
                data=self.state_machine.to_dict(),
                source="voice_assistant",
            )
        )

    async def _ensure_components(self) -> None:
        """Lazily initialize all voice components."""
        if self._brain is not None:
            return

        from jarvis.brain.jarvis_brain import JarvisBrain
        from jarvis.voice.audio import AudioRecorder
        from jarvis.voice.stt import SpeechToText
        from jarvis.voice.tts import TextToSpeech

        brain = JarvisBrain()
        await brain.initialize()
        self._brain = brain

        self._stt = SpeechToText(model_size="base")
        self._tts = TextToSpeech()
        self._recorder = AudioRecorder(device=self.state_machine.selected_input_device)
        self._tts.output_device = self.state_machine.selected_output_device

        logger.info("voice_assistant.initialized")

    # -- Push-to-Talk (default for CLI) -------------------------------------

    async def listen_and_respond(self, principal: AuthPrincipal | None = None) -> dict[str, Any]:
        """
        Single interaction cycle: Idle -> Listening -> Transcribing -> Processing -> Speaking ->
        Idle.
        """
        if self._session is not None:
            return {"text": "", "response": "", "error": "Voice session already active"}
        self._session = asyncio.current_task()
        self._principal = principal
        try:
            await self._ensure_components()
            await self._set_state(VoiceState.LISTENING)
            logger.info("voice_assistant.listening")
            self._recorder.device = self.state_machine.selected_input_device
            self._recorder.user_id = principal.user_id if principal else None
            self._recorder.organization_id = principal.organization_id if principal else None
            self._tts.output_device = self.state_machine.selected_output_device
            self._tts.user_id = principal.user_id if principal else None
            self._tts.organization_id = principal.organization_id if principal else None
            audio = await self._recorder.record_until_silence(
                silence_threshold=0.01,
                silence_duration=1.5,
                max_duration=30.0,
            )

            if not audio or len(audio) < 16000:  # Less than 1 second
                await self._set_state(VoiceState.IDLE)
                return {"text": "", "response": "", "error": "No speech detected"}

            # Speaker biometrics gate: ignore non-owner speech (TV, YouTube, other people)
            # when an owner voiceprint is enrolled; short confirmation clips (< 0.8s) pass.
            if voice_id.active():
                clip = voice_id.pcm16_to_float32(audio)
                if not voice_id.is_owner(clip):
                    logger.info("voice_assistant.ignored_non_owner")
                    await self._set_state(VoiceState.IDLE)
                    return {
                        "text": "",
                        "response": "",
                        "ignored": True,
                        "reason": "speaker_not_owner",
                        "voice_state": self.state_machine.state.value,
                    }

            await self._set_state(VoiceState.TRANSCRIBING)
            text = await self._stt.transcribe_bytes(audio)
            if not text or not text.strip():
                await self._set_state(VoiceState.IDLE)
                return {"text": "", "response": "", "error": "Could not understand audio"}

            text = _fix_heard(text.strip())
            if is_own_echo(text):
                logger.info("voice_assistant.ignored_own_echo", character_count=len(text))
                await self._set_state(VoiceState.IDLE)
                return {
                    "text": "",
                    "response": "",
                    "ignored": True,
                    "reason": "own_echo",
                    "voice_state": self.state_machine.state.value,
                }

            if _FORGET_VOICE_RE.match(text):
                had = voice_id.forget()
                reply = (
                    "Done. I've forgotten your voiceprint and will answer any voice again."
                    if had
                    else "I haven't learned your voice yet, so there's nothing to forget."
                )
                await self._set_state(VoiceState.SPEAKING)
                remember_said(reply)
                await self._tts.speak(reply)
                await self._set_state(VoiceState.IDLE)
                return {
                    "text": text,
                    "response": reply,
                    "provider": "local",
                    "model": "voice_id",
                    "latency_ms": 0.0,
                    "voice_state": self.state_machine.state.value,
                }

            if _LEARN_VOICE_RE.match(text):
                reply = (
                    "Voice enrollment is ready. Use the Voice ID setup in Jarvis or run "
                    "`jarvis voice-id enroll` to read the three enrollment phrases."
                )
                await self._set_state(VoiceState.SPEAKING)
                remember_said(reply)
                await self._tts.speak(reply)
                await self._set_state(VoiceState.IDLE)
                return {
                    "text": text,
                    "response": reply,
                    "provider": "local",
                    "model": "voice_id",
                    "latency_ms": 0.0,
                    "voice_state": self.state_machine.state.value,
                }

            logger.info("voice_assistant.transcription_completed", character_count=len(text))

            await self._set_state(VoiceState.PROCESSING)
            result = await self._brain.process(text, channel="voice", principal=principal)
            if result.plan:
                await self._set_state(VoiceState.EXECUTING)

            await self._set_state(VoiceState.SPEAKING)
            remember_said(result.content)
            await self._tts.speak(result.content)
            await self._set_state(VoiceState.IDLE)
            return {
                "text": text,
                "response": result.content,
                "provider": result.provider,
                "model": result.model,
                "latency_ms": round(result.latency_ms, 1),
                "transcription_backend": getattr(self._stt, "last_backend", None),
                "transcription_sent_to_cloud": getattr(self._stt, "audio_sent_to_cloud", False),
                "speech_backend": getattr(self._tts, "last_backend", None),
                "speech_text_sent_to_cloud": getattr(self._tts, "text_sent_to_cloud", False),
                "voice_state": self.state_machine.state.value,
            }
        except asyncio.CancelledError:
            if self._recorder:
                self._recorder.stop()
            if self._tts:
                self._tts.stop()
            self.state_machine.cancel_to_idle()
            await self._publish_state()
            raise
        except Exception as exc:
            logger.warning("voice_assistant.session_failed", error_type=type(exc).__name__)
            await self._set_state(VoiceState.ERROR, error="Voice session failed")
            await self._set_state(VoiceState.IDLE)
            return {"text": "", "response": "", "error": "Voice session failed"}
        finally:
            self._principal = None
            self._session = None

    # -- Wake Word Mode -----------------------------------------------------

    async def start_wake_word_mode(self) -> None:
        """
        Start the full wake-word-activated voice loop.

        Listens for "Jarvis" → records command → processes → speaks → repeats.
        """
        await self._ensure_components()

        from jarvis.voice.wake_word import WakeWordDetector

        self._active = True
        self._mode = "wake_word"

        self._wake_word = WakeWordDetector()
        self._wake_word.on_wake(self._on_wake_word_detected)

        logger.info("voice_assistant.wake_word_mode_started")

        # Greeting
        await self._tts.speak("Jarvis is ready. Say 'Jarvis' to begin.")

        # Start the wake word listener (this blocks)
        await self._wake_word.start()

    async def _on_wake_word_detected(self, text: str = "") -> None:
        """Called when the wake word is detected."""
        logger.info("voice_assistant.wake_word_triggered")

        from jarvis.voice.wake_word import WakeWordDetector

        command = _fix_heard(WakeWordDetector.command_after_wake(text))
        if command:
            if is_own_echo(command):
                logger.info("voice_assistant.wake_command_ignored_echo")
                return
            logger.info("voice_assistant.direct_command_received", character_count=len(command))
            result = await self._brain.process(command, channel="voice")
            remember_said(result.content)
            await self._tts.speak(result.content)
            return

        # Otherwise play a brief acknowledgment sound and listen for command
        await self._tts.speak("Yes?")

        # Listen for the actual command
        result = await self.listen_and_respond()

        if result.get("error"):
            await self._tts.speak("I didn't catch that. Try again.")

    # -- Continuous Mode ----------------------------------------------------

    async def start_continuous_mode(self) -> None:
        """
        Continuous conversation mode — no wake word needed.

        Keeps listening, processing, and responding until stopped.
        """
        await self._ensure_components()

        self._active = True
        self._mode = "continuous"

        logger.info("voice_assistant.continuous_mode_started")
        await self._tts.speak("Continuous mode active. I'm always listening.")

        while self._active:
            try:
                result = await self.listen_and_respond()

                if result.get("error"):
                    await asyncio.sleep(0.5)
                    continue

                # Check for stop commands
                text_lower = result.get("text", "").lower()
                if any(cmd in text_lower for cmd in ["stop listening", "exit", "quit", "goodbye"]):
                    await self._tts.speak("Goodbye.")
                    self.stop()
                    break

            except Exception as exc:
                logger.error("voice_assistant.continuous_error", error=str(exc))
                await asyncio.sleep(1.0)

    # -- Controls -----------------------------------------------------------

    def stop(self) -> None:
        """Stop the voice assistant."""
        self._active = False
        if self._wake_word:
            self._wake_word.stop()
        self.interrupt()
        logger.info("voice_assistant.stopped")

    def interrupt(self) -> dict[str, Any]:
        """Cancel all stages. Keep ownership until the session unwinds."""
        if self._session and not self._session.done():
            if not self._session.cancelling():
                self._session.cancel()
        if self._recorder:
            self._recorder.stop()
        if self._tts:
            self._tts.stop()
        self.state_machine.cancel_to_idle()
        return self.state_machine.to_dict()

    @property
    def is_active(self) -> bool:
        return self._active

    @property
    def mode(self) -> str:
        return self._mode

    async def shutdown(self) -> None:
        """Full shutdown of voice assistant and brain."""
        self.stop()
        if self._brain:
            await self._brain.shutdown()
        logger.info("voice_assistant.shutdown_complete")


voice_assistant = VoiceAssistant()
