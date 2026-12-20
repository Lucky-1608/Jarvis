"""
Jarvis OS — Zero-SDK Thin Azure Speech & Azure OpenAI Whisper Adapter.

Eliminates the need to host local C++/ONNX speech binaries (whisper.cpp, local TTS)
when the backend runs in Azure:
- STT: Azure OpenAI Whisper REST API (``AZURE_OPENAI_ENDPOINT`` + ``AZURE_OPENAI_API_KEY``
  + ``AZURE_OPENAI_WHISPER_DEPLOYMENT``) or Azure AI Speech REST STT
  (``AZURE_SPEECH_KEY`` + ``AZURE_SPEECH_REGION``).
- TTS: Azure AI Speech Neural TTS REST endpoint (SSML -> MP3/PCM16 bytes).

Degrades cleanly (``available == False``) whenever Azure credentials are absent.
"""

from __future__ import annotations

import os
from xml.sax.saxutils import escape

import httpx


class AzureSpeechAdapter:
    """Thin zero-SDK HTTP adapter for Azure OpenAI Whisper & Azure AI Speech."""

    def __init__(
        self,
        *,
        openai_endpoint: str | None = None,
        openai_api_key: str | None = None,
        whisper_deployment: str | None = None,
        openai_api_version: str | None = None,
        speech_key: str | None = None,
        speech_region: str | None = None,
        timeout_s: float = 30.0,
    ) -> None:
        self.openai_endpoint = (
            openai_endpoint
            if openai_endpoint is not None
            else os.getenv("AZURE_OPENAI_ENDPOINT", "")
        ).strip().rstrip("/")
        self.openai_api_key = (
            openai_api_key
            if openai_api_key is not None
            else os.getenv("AZURE_OPENAI_API_KEY", "")
        ).strip()
        self.whisper_deployment = (
            whisper_deployment
            if whisper_deployment is not None
            else os.getenv("AZURE_OPENAI_WHISPER_DEPLOYMENT", "whisper")
        ).strip()
        self.openai_api_version = (
            openai_api_version
            if openai_api_version is not None
            else os.getenv("AZURE_OPENAI_API_VERSION", "2024-06-01")
        ).strip()
        self.speech_key = (
            speech_key if speech_key is not None else os.getenv("AZURE_SPEECH_KEY", "")
        ).strip()
        self.speech_region = (
            speech_region if speech_region is not None else os.getenv("AZURE_SPEECH_REGION", "")
        ).strip()
        self.timeout_s = float(timeout_s)

    @property
    def stt_available(self) -> bool:
        has_whisper = bool(
            self.openai_endpoint and self.openai_api_key and self.whisper_deployment
        )
        has_speech = bool(self.speech_key and self.speech_region)
        return has_whisper or has_speech

    @property
    def tts_available(self) -> bool:
        return bool(self.speech_key and self.speech_region)

    @property
    def available(self) -> bool:
        return self.stt_available or self.tts_available

    async def transcribe(
        self,
        audio_bytes: bytes,
        *,
        filename: str = "audio.wav",
        language: str = "en-US",
        client: httpx.AsyncClient | None = None,
    ) -> str:
        """Transcribe WAV/PCM audio via Azure OpenAI Whisper or Azure AI Speech REST."""
        if not audio_bytes:
            return ""
        if not self.stt_available:
            raise RuntimeError(
                "Azure Speech STT is not configured (set AZURE_OPENAI_* or AZURE_SPEECH_*)"
            )

        owns_client = client is None
        http = client or httpx.AsyncClient(timeout=self.timeout_s)
        try:
            if self.openai_endpoint and self.openai_api_key and self.whisper_deployment:
                url = (
                    f"{self.openai_endpoint}/openai/deployments/{self.whisper_deployment}"
                    f"/audio/transcriptions?api-version={self.openai_api_version}"
                )
                resp = await http.post(
                    url,
                    headers={"api-key": self.openai_api_key},
                    files={"file": (filename, audio_bytes, "audio/wav")},
                )
                resp.raise_for_status()
                return str(resp.json().get("text", "")).strip()

            # Fallback to Azure AI Speech short-audio REST STT
            url = (
                f"https://{self.speech_region}.stt.speech.microsoft.com"
                f"/speech/recognition/conversation/cognitiveservices/v1?language={language}"
            )
            resp = await http.post(
                url,
                headers={
                    "Ocp-Apim-Subscription-Key": self.speech_key,
                    "Content-Type": "audio/wav; codecs=audio/pcm; samplerate=16000",
                },
                content=audio_bytes,
            )
            resp.raise_for_status()
            data = resp.json()
            return str(data.get("DisplayText") or data.get("text") or "").strip()
        finally:
            if owns_client:
                await http.aclose()

    async def synthesize(
        self,
        text: str,
        *,
        voice: str = "en-US-GuyNeural",
        output_format: str = "audio-24khz-48kbitrate-mono-mp3",
        client: httpx.AsyncClient | None = None,
    ) -> bytes:
        """Synthesize speech via Azure AI Speech Neural TTS REST API."""
        cleaned = str(text or "").strip()
        if not cleaned:
            return b""
        if not self.tts_available:
            raise RuntimeError(
                "Azure Speech TTS is not configured (set AZURE_SPEECH_KEY and AZURE_SPEECH_REGION)"
            )
        lang = "-".join(voice.split("-")[:2]) if "-" in voice else "en-US"
        ssml = (
            f"<speak version='1.0' xml:lang='{escape(lang)}'>"
            f"<voice name='{escape(voice)}'>{escape(cleaned)}</voice>"
            f"</speak>"
        )
        url = f"https://{self.speech_region}.tts.speech.microsoft.com/cognitiveservices/v1"
        owns_client = client is None
        http = client or httpx.AsyncClient(timeout=self.timeout_s)
        try:
            resp = await http.post(
                url,
                headers={
                    "Ocp-Apim-Subscription-Key": self.speech_key,
                    "Content-Type": "application/ssml+xml",
                    "X-Microsoft-OutputFormat": output_format,
                    "User-Agent": "JarvisOS",
                },
                content=ssml.encode("utf-8"),
            )
            resp.raise_for_status()
            return bytes(resp.content)
        finally:
            if owns_client:
                await http.aclose()
