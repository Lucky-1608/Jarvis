"""
Jarvis OS — Text-to-Speech Engine.

Converts Jarvis's text responses into spoken audio.
"""

from __future__ import annotations

import asyncio
import os
import tempfile
from pathlib import Path

import httpx
import structlog

from jarvis.config.settings import get_settings
from jarvis.events.bus import Event, EventTypes, get_event_bus
from jarvis.providers.base import APIKeyRotator

logger = structlog.get_logger(__name__)

# Default voice
DEFAULT_VOICE = "en-US-GuyNeural"
ALTERNATIVE_VOICES = {}


class TextToSpeech:
    """
    Text-to-speech engine.
    Primary TTS is currently disabled/stubbed.
    Edge-TTS is used as the fallback.
    """

    def __init__(
        self,
        voice: str = DEFAULT_VOICE,
        rate: str = "+0%",
        volume: str = "+0%",
        user_id: int | None = None,
        organization_id: int | None = None,
    ) -> None:
        self._voice = voice
        self._rate = rate
        self._volume = volume
        self._bus = get_event_bus()
        self._is_speaking = False
        self._stop_requested = False
        self.output_device: int | None = None
        self.user_id = user_id
        self.organization_id = organization_id
        self.last_status = "idle"
        self.last_backend: str | None = None
        self.text_sent_to_cloud = False
        self._settings = get_settings()

        # Gather all ElevenLabs API keys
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

    @property
    def output_suffix(self) -> str:
        if self._settings.tts_provider in {"offline", "piper", "pyttsx3", "kokoro"}:
            return ".wav"
        return ".mp3"

    async def speak(self, text: str) -> None:
        """Speak the text, falling back to Edge-TTS."""
        if not text or not text.strip():
            return

        self._is_speaking = True
        self._stop_requested = False
        self.last_status = "speaking"
        self.last_backend = None
        self.text_sent_to_cloud = False

        await self._bus.publish(
            Event(
                type=EventTypes.TTS_STARTED,
                data={"voice": self._voice},
                source="tts",
                user_id=self.user_id,
                organization_id=self.organization_id,
            )
        )

        try:
            await self._speak_primary(text)
        except asyncio.CancelledError:
            self.last_status = "cancelled"
            raise
        except Exception as exc:
            if self.last_backend not in {"azure", "edge_tts", "elevenlabs"}:
                self.last_status = "failed"
                logger.error("tts.offline_failed", error_type=type(exc).__name__)
                return
            logger.warning("tts.primary_failed_using_edge", error_type=type(exc).__name__)
            try:
                self.last_backend = "edge_tts"
                self.text_sent_to_cloud = True
                await self._speak_edge_tts(text)
                self.last_status = "cancelled" if self._stop_requested else "completed"
            except Exception as fallback_exc:
                self.last_status = "failed"
                logger.error("tts.all_failed", error_type=type(fallback_exc).__name__)
        else:
            self.last_status = "cancelled" if self._stop_requested else "completed"
        finally:
            self._is_speaking = False
            await self._bus.publish(
                Event(
                    type=EventTypes.TTS_COMPLETED,
                    data={
                        "status": self.last_status,
                        "backend": self.last_backend,
                        "text_sent_to_cloud": self.text_sent_to_cloud,
                    },
                    source="tts",
                    user_id=self.user_id,
                    organization_id=self.organization_id,
                )
            )

    async def _speak_primary(self, text: str) -> None:
        """Primary TTS implementation based on configured provider."""
        provider = self._settings.tts_provider
        self.last_backend = (
            provider
            if provider
            in {"azure", "edge_tts", "elevenlabs", "offline", "piper", "pyttsx3", "kokoro"}
            else "unknown"
        )
        self.text_sent_to_cloud = self.last_backend in {"azure", "edge_tts", "elevenlabs"}
        if provider == "azure":
            await self._speak_azure(text)
        elif provider == "edge_tts":
            await self._speak_edge_tts(text)
        elif provider == "elevenlabs":
            await self._speak_elevenlabs(text)
        elif provider in ("offline", "piper", "pyttsx3", "kokoro"):
            await self._speak_offline(text)
        else:
            raise ValueError("Unknown speech provider")

    async def _speak_offline(self, text: str) -> None:
        from jarvis.voice.audio import AudioPlayer
        from jarvis.voice.offline import OfflineSpeechEngine

        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp_path = Path(tmp.name)
        try:
            engine = OfflineSpeechEngine()
            await engine.synthesize_to_file(text, tmp_path, backend=self._settings.tts_provider)
            self.last_backend = engine.last_backend
            if self._stop_requested:
                return
            await AudioPlayer.play_file(
                tmp_path,
                device=self.output_device,
                user_id=self.user_id,
                organization_id=self.organization_id,
            )
        finally:
            tmp_path.unlink(missing_ok=True)

    async def _speak_azure(self, text: str) -> None:
        """Synthesize and play speech using Azure Speech."""
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
            tmp_path = tmp.name

        try:
            await self._synthesize_azure_to_file(text, Path(tmp_path))
            if self._stop_requested:
                return
            from jarvis.voice.audio import AudioPlayer

            await AudioPlayer.play_file(
                tmp_path,
                device=self.output_device,
                user_id=self.user_id,
                organization_id=self.organization_id,
            )
        finally:
            Path(tmp_path).unlink(missing_ok=True)

    async def _synthesize_azure_to_file(self, text: str, output_path: Path) -> Path:
        """Synthesize speech using Azure Cognitive Services Speech SDK."""

        import azure.cognitiveservices.speech as speechsdk

        speech_key = os.environ.get("AZURE_SPEECH_KEY") or (
            self._settings.azure_speech.key if hasattr(self._settings, "azure_speech") else ""
        )
        service_region = os.environ.get("AZURE_SPEECH_REGION") or (
            self._settings.azure_speech.region
            if hasattr(self._settings, "azure_speech")
            else "centralindia"
        )

        if not speech_key:
            raise ValueError("Azure Speech key not configured (AZURE_SPEECH_KEY).")

        speech_config = speechsdk.SpeechConfig(subscription=speech_key, region=service_region)
        speech_config.speech_synthesis_voice_name = self._voice or "en-US-GuyNeural"
        speech_config.set_speech_synthesis_output_format(
            speechsdk.SpeechSynthesisOutputFormat.Audio16Khz32KBitRateMonoMp3
        )

        loop = asyncio.get_running_loop()

        def _synthesize():
            synthesizer = speechsdk.SpeechSynthesizer(
                speech_config=speech_config,
                audio_config=None,
            )
            result = synthesizer.speak_text_async(text).get()
            if result.reason == speechsdk.ResultReason.SynthesizingAudioCompleted:
                with open(str(output_path), "wb") as f:
                    f.write(result.audio_data)
                return output_path
            elif result.reason == speechsdk.ResultReason.Canceled:
                cancellation = result.cancellation_details
                err = f"Azure TTS canceled: {cancellation.reason} - {cancellation.error_details}"
                raise RuntimeError(err)
            else:
                raise RuntimeError(f"Azure TTS failed: {result.reason}")

        await loop.run_in_executor(None, _synthesize)
        logger.info("tts.synthesized_azure_to_file", path=str(output_path))
        return output_path

    async def _speak_elevenlabs(self, text: str) -> None:
        """ElevenLabs TTS implementation."""
        voice_id = getattr(self, "_voice_id", None) or self._settings.elevenlabs.voice_id
        url = f"{self._settings.elevenlabs.base_url.rstrip('/')}/v1/text-to-speech/{voice_id}"

        payload = {"text": text, "voice_settings": {"stability": 0.5, "similarity_boost": 0.75}}
        if self._settings.elevenlabs.model:
            payload["model_id"] = self._settings.elevenlabs.model

        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
            tmp_path = tmp.name

        try:
            for attempt in range(self._settings.elevenlabs.max_retries):
                api_key = self._elevenlabs_rotator.get_key()
                if not api_key:
                    raise ValueError("ElevenLabs API key not configured.")

                headers = {"xi-api-key": api_key, "Content-Type": "application/json"}

                try:
                    async with httpx.AsyncClient(
                        timeout=self._settings.elevenlabs.timeout
                    ) as client:
                        response = await client.post(url, headers=headers, json=payload)
                        response.raise_for_status()
                        with open(tmp_path, "wb") as f:
                            f.write(response.content)
                        break  # Success, exit retry loop
                except httpx.HTTPStatusError as e:
                    if (
                        e.response.status_code == 401
                        and attempt < self._settings.elevenlabs.max_retries - 1
                    ):
                        logger.debug(
                            "tts.elevenlabs.rotator",
                            status=e.response.status_code,
                            msg="Rotating key",
                        )
                        self._elevenlabs_rotator.rotate()
                        continue

                    logger.error("tts.elevenlabs.error", status=e.response.status_code)
                    raise e

            if self._stop_requested:
                return

            from jarvis.voice.audio import AudioPlayer

            await AudioPlayer.play_file(
                tmp_path,
                device=self.output_device,
                user_id=self.user_id,
                organization_id=self.organization_id,
            )
            logger.debug("tts.elevenlabs_done")

        finally:
            Path(tmp_path).unlink(missing_ok=True)

    async def _speak_edge_tts(self, text: str) -> None:
        """Fallback: Synthesize and play speech using Edge-TTS."""
        try:
            import edge_tts
        except ImportError:
            raise RuntimeError(
                "edge-tts is required for fallback speech synthesis. "
                "Install with: pip install edge-tts"
            )

        # Create a temp file for the audio
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
            tmp_path = tmp.name

        try:
            communicate = edge_tts.Communicate(
                text,
                voice=self._voice,
                rate=self._rate,
                volume=self._volume,
            )
            await communicate.save(tmp_path)

            if self._stop_requested:
                return

            # Play the audio
            from jarvis.voice.audio import AudioPlayer

            await AudioPlayer.play_file(
                tmp_path,
                device=self.output_device,
                user_id=self.user_id,
                organization_id=self.organization_id,
            )

        finally:
            Path(tmp_path).unlink(missing_ok=True)

        logger.debug("tts.edge_tts_done")

    async def synthesize_to_file(
        self,
        text: str,
        output_path: str | Path,
    ) -> Path:
        """Generate local WAV or provider audio. Local requests never leave this host."""

        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        preferred = self._settings.tts_provider or "azure"
        self.last_backend = None
        self.text_sent_to_cloud = False
        providers = [preferred]
        if preferred in {"azure", "edge_tts", "elevenlabs"}:
            for p in ["offline", "azure", "edge_tts", "elevenlabs"]:
                if p not in providers:
                    providers.append(p)

        last_error = None
        for provider in providers:
            try:
                if provider in ("offline", "piper", "pyttsx3", "kokoro"):
                    from jarvis.voice.offline import OfflineSpeechEngine

                    engine = OfflineSpeechEngine()
                    self.last_backend = provider
                    path = await engine.synthesize_to_file(text, output_path, backend=provider)
                    self.last_backend = engine.last_backend
                    return path
                has_azure = bool(
                    os.environ.get("AZURE_SPEECH_KEY")
                    or (hasattr(self._settings, "azure_speech") and self._settings.azure_speech.key)
                )
                if provider == "azure" and has_azure:
                    self.last_backend = "azure"
                    self.text_sent_to_cloud = True
                    return await self._synthesize_azure_to_file(text, output_path)
                elif provider == "edge_tts":
                    self.last_backend = "edge_tts"
                    self.text_sent_to_cloud = True
                    return await self._synthesize_edge_tts_to_file(text, output_path)
                elif provider == "elevenlabs" and self._elevenlabs_rotator.keys:
                    self.last_backend = "elevenlabs"
                    self.text_sent_to_cloud = True
                    return await self._synthesize_elevenlabs_to_file(text, output_path)
            except Exception as exc:
                logger.warning(
                    "tts.provider_failed", provider=provider, error_type=type(exc).__name__
                )
                last_error = exc
                continue

        if last_error:
            raise last_error
        raise RuntimeError("Speech synthesis backend is unavailable")

    async def _synthesize_elevenlabs_to_file(self, text: str, output_path: Path) -> Path:
        """Synthesize using ElevenLabs."""
        voice_id = getattr(self, "_voice_id", None) or self._settings.elevenlabs.voice_id
        url = f"{self._settings.elevenlabs.base_url.rstrip('/')}/v1/text-to-speech/{voice_id}"

        payload = {"text": text, "voice_settings": {"stability": 0.5, "similarity_boost": 0.75}}
        if self._settings.elevenlabs.model:
            payload["model_id"] = self._settings.elevenlabs.model

        for attempt in range(self._settings.elevenlabs.max_retries):
            api_key = self._elevenlabs_rotator.get_key()
            if not api_key:
                raise ValueError("ElevenLabs API key not configured.")

            headers = {"xi-api-key": api_key, "Content-Type": "application/json"}

            try:
                async with httpx.AsyncClient(timeout=self._settings.elevenlabs.timeout) as client:
                    response = await client.post(url, headers=headers, json=payload)
                    response.raise_for_status()
                    with open(output_path, "wb") as f:
                        f.write(response.content)
                    break
            except httpx.HTTPStatusError as e:
                if (
                    e.response.status_code == 401
                    and attempt < self._settings.elevenlabs.max_retries - 1
                ):
                    logger.debug(
                        "tts.elevenlabs.rotator",
                        status=e.response.status_code,
                        msg="Rotating key",
                    )
                    self._elevenlabs_rotator.rotate()
                    continue

                logger.error("tts.elevenlabs.error", status=e.response.status_code)
                raise e

        logger.info("tts.synthesized_elevenlabs_to_file", path=str(output_path))
        return output_path

    async def _synthesize_edge_tts_to_file(
        self,
        text: str,
        output_path: Path,
    ) -> Path:
        """Fallback: Synthesize speech to an audio file using Edge-TTS."""
        try:
            import edge_tts
        except ImportError:
            raise RuntimeError("edge-tts is required for speech synthesis.")

        communicate = edge_tts.Communicate(
            text,
            voice=self._voice,
            rate=self._rate,
            volume=self._volume,
        )
        await communicate.save(str(output_path))

        logger.info("tts.synthesized_edge_tts_to_file", path=str(output_path))
        return output_path

    def stop(self) -> None:
        """Interrupt speech playback."""
        self._stop_requested = True
        self._is_speaking = False
        logger.debug("tts.interrupted")

    @property
    def is_speaking(self) -> bool:
        return self._is_speaking

    def set_voice(self, voice: str) -> None:
        """Change the TTS voice."""
        self._voice = voice
        logger.info("tts.voice_changed", voice=voice)

    def set_rate(self, rate: str) -> None:
        """Change speech rate."""
        self._rate = rate

    @staticmethod
    async def list_voices(language: str = "en") -> list[dict[str, str]]:
        """List available Edge-TTS voices."""
        try:
            import edge_tts

            voices = await edge_tts.list_voices()
            return [
                {
                    "name": v["ShortName"],
                    "gender": v["Gender"],
                    "locale": v["Locale"],
                }
                for v in voices
                if v["Locale"].startswith(language)
            ]
        except ImportError:
            return []
