"""
Jarvis OS — Speech-to-Text Engine.

Converts spoken audio into text.
"""

from __future__ import annotations

import asyncio
import os
import re
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import structlog

from jarvis.config.settings import get_settings
from jarvis.events.bus import get_event_bus
from jarvis.providers.base import APIKeyRotator

logger = structlog.get_logger(__name__)

# Common Whisper hallucinations produced on silent or low-energy audio chunks
_WHISPER_HALLUCINATIONS = {
    "thank you",
    "thank you very much",
    "thanks",
    "thanks for watching",
    "thank you for watching",
    "thanks for listening",
    "thank you for listening",
    "please subscribe",
    "like and subscribe",
    "subtitles by the amara org community",
    "subtitles by",
    "transcribed by",
    "you",
    "bye",
    "bye bye",
    "mbc",
}


def _clean_whisper_output(text: str, segments: list[dict[str, Any]] | None = None) -> str:
    """Filter out common Whisper silence hallucinations (such as 'Thank you.')."""
    if segments:
        kept_parts: list[str] = []
        for seg in segments:
            seg_text = (seg.get("text") or "").strip()
            if not seg_text:
                continue
            norm = re.sub(r"[^\w\s]", "", seg_text.lower()).strip()
            no_speech_prob = float(seg.get("no_speech_prob", 0.0) or 0.0)
            avg_logprob = float(seg.get("avg_logprob", 0.0) or 0.0)

            # Drop segments with high no-speech probability and low confidence
            if no_speech_prob > 0.7 and avg_logprob < -0.7:
                continue

            # Drop known silence hallucinations
            if norm in _WHISPER_HALLUCINATIONS:
                continue

            kept_parts.append(seg_text)
        text = " ".join(kept_parts).strip()

    if not text:
        return ""

    norm_full = re.sub(r"[^\w\s]", "", text.lower()).strip()
    if norm_full in _WHISPER_HALLUCINATIONS:
        return ""

    # Strip leading "Thank you." prefix if Whisper prepended it from initial silence before the
    # command
    cleaned = re.sub(
        r"^(?:thank you(?: very much)?|thanks(?: for watching)?)[.,!?\s]+(?=\w)",
        "",
        text.strip(),
        flags=re.IGNORECASE,
    ).strip()
    return cleaned or text.strip()


def _detect_container_and_prepare(audio_bytes: bytes, filename: str) -> tuple[bytes, str, str]:
    """Ensure audio bytes have a valid container and matching filename/MIME type."""
    if not audio_bytes:
        return audio_bytes, filename, "audio/webm"

    if audio_bytes[:4] == b"RIFF":
        return audio_bytes, "audio.wav", "audio/wav"
    if audio_bytes[:4] == b"\x1a\x45\xdf\xa3":
        return audio_bytes, "audio.webm", "audio/webm"
    if audio_bytes[:4] == b"OggS":
        return audio_bytes, "audio.ogg", "audio/ogg"
    if audio_bytes[:3] == b"ID3" or audio_bytes[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return audio_bytes, "audio.mp3", "audio/mpeg"
    if len(audio_bytes) > 8 and audio_bytes[4:8] == b"ftyp":
        return audio_bytes, "audio.mp4", "audio/mp4"

    # If filename already has a known extension and we didn't match raw PCM, check if it's raw PCM
    # Raw PCM from AudioRecorder has no header; wrap it in a WAV container for cloud STT APIs
    from jarvis.voice.audio import pcm_to_wav

    wav_bytes = pcm_to_wav(audio_bytes)
    return wav_bytes, "audio.wav", "audio/wav"


class SpeechToText:
    """
    Speech-to-text engine using Azure Cognitive Services.
    """

    def __init__(self, model_size: str = "base") -> None:
        self._model_size = model_size
        self._offline_engine = None
        self.last_backend: str | None = None
        self.audio_sent_to_cloud = False
        self._bus = get_event_bus()
        self._settings = get_settings()
        api_keys = []
        if self._settings.elevenlabs.api_keys:
            api_keys.extend(
                [k.strip() for k in self._settings.elevenlabs.api_keys.split(",") if k.strip()]
            )

        for key in [
            self._settings.elevenlabs.api_key_1,
            self._settings.elevenlabs.api_key_2,
            self._settings.elevenlabs.api_key_3,
            self._settings.elevenlabs.api_key_4,
        ]:
            if key and key.strip():
                api_keys.append(key.strip())

        self._elevenlabs_rotator = APIKeyRotator(api_keys, self._settings.elevenlabs.api_key)

        groq_keys = []
        if self._settings.groq.api_keys:
            groq_keys.extend(
                [k.strip() for k in self._settings.groq.api_keys.split(",") if k.strip()]
            )
        if self._settings.groq.api_key:
            groq_keys.append(self._settings.groq.api_key.strip())
        env_groq = os.environ.get("GROQ_API_KEYS", "") or os.environ.get("GROQ_API_KEY", "")
        if env_groq:
            groq_keys.extend([k.strip() for k in env_groq.split(",") if k.strip()])
        groq_keys = list(dict.fromkeys(groq_keys))

        self._groq_rotator = APIKeyRotator(groq_keys)

    def _get_speech_config(self, language: str | None = None) -> Any:
        import azure.cognitiveservices.speech as speechsdk

        speech_key = os.environ.get("AZURE_SPEECH_KEY") or (
            self._settings.azure_speech.key if hasattr(self._settings, "azure_speech") else ""
        )
        service_region = os.environ.get("AZURE_SPEECH_REGION") or (
            self._settings.azure_speech.region
            if hasattr(self._settings, "azure_speech")
            else "centralindia"
        )
        if not speech_key or not service_region:
            logger.error(
                "stt.azure_missing_credentials",
                msg="AZURE_SPEECH_KEY or AZURE_SPEECH_REGION not set",
            )
            raise ValueError(
                "Missing Azure Speech credentials (AZURE_SPEECH_KEY, AZURE_SPEECH_REGION)"
            )

        speech_config = speechsdk.SpeechConfig(subscription=speech_key, region=service_region)
        if language:
            speech_config.speech_recognition_language = language
        return speech_config

    async def _transcribe_azure_bytes(
        self,
        audio_bytes: bytes,
        language: str | None = None,
    ) -> str:
        """Transcribe audio bytes using Azure STT."""
        try:
            import azure.cognitiveservices.speech as speechsdk

            speech_config = self._get_speech_config(language)

            # Note: Azure expects a specific audio format, typically 16kHz 16-bit mono.
            push_stream = speechsdk.audio.PushAudioInputStream()
            audio_config = speechsdk.audio.AudioConfig(stream=push_stream)
            speech_recognizer = speechsdk.SpeechRecognizer(
                speech_config=speech_config, audio_config=audio_config
            )

            push_stream.write(audio_bytes)
            push_stream.close()

            loop = asyncio.get_running_loop()
            result = await loop.run_in_executor(None, speech_recognizer.recognize_once)

            if result.reason == speechsdk.ResultReason.RecognizedSpeech:
                return result.text
            elif result.reason == speechsdk.ResultReason.NoMatch:
                logger.warning("stt.nomatch", msg="No speech could be recognized.")
            elif result.reason == speechsdk.ResultReason.Canceled:
                cancellation_details = result.cancellation_details
                logger.error("stt.canceled", reason=cancellation_details.reason)
            return ""
        except Exception as e:
            logger.error("stt.azure_error", error_type=type(e).__name__)
            raise

    async def _transcribe_groq(
        self,
        audio_bytes: bytes,
        language: str | None = None,
        filename: str = "audio.webm",
        *,
        offline_only: bool = False,
    ) -> str:
        """Transcribe audio bytes using Groq Whisper API (whisper-large-v3-turbo)."""
        url = "https://api.groq.com/openai/v1/audio/transcriptions"
        prepared_bytes, resolved_filename, mime_type = _detect_container_and_prepare(
            audio_bytes, filename
        )
        files = {"file": (resolved_filename, prepared_bytes, mime_type)}
        data: dict[str, Any] = {
            "model": "whisper-large-v3-turbo",
            "response_format": "verbose_json",
            "temperature": "0.0",
        }
        if language:
            data["language"] = language.split("-")[0]

        max_attempts = max(1, len(self._groq_rotator.keys))
        for _ in range(max_attempts):
            api_key = self._groq_rotator.get_key()
            if not api_key:
                raise ValueError("No Groq API keys configured.")

            headers = {"Authorization": f"Bearer {api_key}"}
            try:
                async with httpx.AsyncClient(timeout=15.0) as client:
                    resp = await client.post(url, headers=headers, files=files, data=data)
                    resp.raise_for_status()
                    result = resp.json()
                    raw_text = result.get("text", "").strip()
                    segments = (
                        result.get("segments") if isinstance(result.get("segments"), list) else None
                    )
                    return _clean_whisper_output(raw_text, segments)
            except httpx.HTTPStatusError as e:
                logger.warning("stt.groq_key_error", status=e.response.status_code)
                # Never rotate keys on 429 to evade rate limits; only rotate on 401 auth failure.
                if e.response.status_code == 401 and len(self._groq_rotator.keys) > 1:
                    self._groq_rotator.rotate()
                    continue
                raise
            except Exception as e:
                logger.warning("stt.groq_failed", error_type=type(e).__name__)
                if len(self._groq_rotator.keys) > 1:
                    self._groq_rotator.rotate()
                    continue
                raise
        return ""

    async def _transcribe_elevenlabs(
        self, audio_bytes: bytes, language: str | None = None, filename: str = "audio.wav"
    ) -> str:
        """Transcribe audio bytes using ElevenLabs STT."""
        url = f"{self._settings.elevenlabs.base_url.rstrip('/')}/v1/speech-to-text"

        prepared_bytes, resolved_filename, mime_type = _detect_container_and_prepare(
            audio_bytes, filename
        )
        files = {"file": (resolved_filename, prepared_bytes, mime_type)}

        data = {"model_id": "scribe_v1"}

        if language:
            data["language_code"] = language.split("-")[0]

        for attempt in range(self._settings.elevenlabs.max_retries):
            api_key = self._elevenlabs_rotator.get_key()
            if not api_key:
                raise ValueError("ElevenLabs API key not configured.")

            headers = {"xi-api-key": api_key}

            try:
                async with httpx.AsyncClient(timeout=self._settings.elevenlabs.timeout) as client:
                    response = await client.post(url, headers=headers, files=files, data=data)
                    response.raise_for_status()
                    result = response.json()
                    return _clean_whisper_output(result.get("text", ""))
            except httpx.HTTPStatusError as e:
                if (
                    e.response.status_code == 401
                    and attempt < self._settings.elevenlabs.max_retries - 1
                ):
                    logger.debug(
                        "stt.elevenlabs.rotator", status=e.response.status_code, msg="Rotating key"
                    )
                    self._elevenlabs_rotator.rotate()
                    continue

                logger.error("stt.elevenlabs.error", status=e.response.status_code)
                raise e

        return ""

    async def transcribe_bytes(
        self,
        audio_bytes: bytes,
        language: str | None = None,
        filename: str = "audio.webm",
        *,
        offline_only: bool = False,
    ) -> str:
        """Transcribe audio bytes using configured STT provider with multi-tier fallback."""
        self.last_backend = None
        self.audio_sent_to_cloud = False
        if not audio_bytes or len(audio_bytes) < 200:
            return ""

        preferred = self._settings.stt_provider or "groq"
        if offline_only and preferred not in ("openvino", "offline", "faster_whisper"):
            preferred = "offline"
        if preferred in {"openvino", "offline", "faster_whisper"}:
            # The microphone recorder produces 16 kHz mono PCM, unlike MediaRecorder.
            # Both decoders need a container and an accurate suffix.
            audio_bytes, filename, _ = _detect_container_and_prepare(audio_bytes, filename)
        providers = [preferred]
        if preferred in {"groq", "azure", "elevenlabs"}:
            for p in ["offline", "groq", "azure", "elevenlabs"]:
                if p not in providers:
                    providers.append(p)

        last_error = None
        for provider in providers:
            try:
                if provider == "openvino":
                    import threading

                    from jarvis.voice.intel_speech import transcribe

                    self.last_backend = "openvino"
                    stop = threading.Event()
                    try:
                        async with asyncio.timeout(90):
                            text = await asyncio.to_thread(transcribe, audio_bytes, language, stop)
                        return _clean_whisper_output(text)
                    finally:
                        stop.set()
                if provider in ("offline", "faster_whisper"):
                    self.last_backend = "faster_whisper"
                    from jarvis.voice.offline import OfflineSpeechEngine

                    if self._offline_engine is None:
                        self._offline_engine = OfflineSpeechEngine()
                    engine = self._offline_engine
                    suffix = Path(filename or "audio.wav").suffix or ".wav"
                    text = await engine.transcribe_bytes(
                        audio_bytes, language=language, suffix=suffix
                    )
                    if text and text.strip():
                        return _clean_whisper_output(text.strip())
                    continue
                has_groq = bool(
                    self._groq_rotator.keys
                    or os.environ.get("GROQ_API_KEYS")
                    or os.environ.get("GROQ_API_KEY")
                )
                if provider == "groq" and has_groq:
                    self.last_backend = "groq"
                    self.audio_sent_to_cloud = True
                    text = await self._transcribe_groq(audio_bytes, language, filename)
                    return text.strip()
                has_azure = bool(
                    os.environ.get("AZURE_SPEECH_KEY")
                    or (hasattr(self._settings, "azure_speech") and self._settings.azure_speech.key)
                )
                if provider == "azure" and has_azure:
                    self.last_backend = "azure"
                    self.audio_sent_to_cloud = True
                    text = await self._transcribe_azure_bytes(audio_bytes, language)
                    if text and text.strip():
                        return text.strip()
                elif provider == "elevenlabs" and self._elevenlabs_rotator.keys:
                    self.last_backend = "elevenlabs"
                    self.audio_sent_to_cloud = True
                    text = await self._transcribe_elevenlabs(audio_bytes, language, filename)
                    return text.strip()
            except Exception as e:
                logger.debug(
                    "stt.provider_fallback", provider=provider, error_type=type(e).__name__
                )
                last_error = e
                continue

        if last_error:
            logger.error("stt.all_providers_failed", error_type=type(last_error).__name__)
        return ""

    async def transcribe_file(
        self,
        filepath: str | Path,
        language: str | None = None,
    ) -> str:
        """Transcribe an audio file."""
        filepath = Path(filepath)
        with open(filepath, "rb") as f:
            audio_bytes = f.read()
        return await self.transcribe_bytes(audio_bytes, language, filename=filepath.name)

    async def transcribe_stream(
        self,
        audio_bytes: bytes,
        chunk_duration_s: float = 2.0,
        language: str | None = None,
    ) -> AsyncIterator[str]:
        """Transcribe an audio stream using Azure STT."""
        # For simplicity, falling back to transcribe_bytes for the chunk
        text = await self.transcribe_bytes(audio_bytes, language)
        if text:
            yield text

    async def detect_language(self, audio_bytes: bytes) -> dict[str, Any]:
        """
        Language detection is disabled to ensure we stay strictly within the Azure Free (F0) tier.
        Auto-language detection can incur additional costs or require standard tier capabilities.
        Defaulting to English (en-US).
        """
        return {
            "language": "en-US",
            "probability": 1.0,
        }
