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
    ) -> None:
        self._voice = voice
        self._rate = rate
        self._volume = volume
        self._bus = get_event_bus()
        self._is_speaking = False
        self._stop_requested = False
        self._settings = get_settings()

        # Gather all ElevenLabs API keys
        api_keys = []
        if self._settings.elevenlabs.api_keys:
            api_keys.extend([k.strip() for k in self._settings.elevenlabs.api_keys.split(",") if k.strip()])

        for key in [
            self._settings.elevenlabs.api_key_1,
            self._settings.elevenlabs.api_key_2,
            self._settings.elevenlabs.api_key_3,
            self._settings.elevenlabs.api_key_4,
        ]:
            if key and key.strip():
                api_keys.append(key.strip())

        self._elevenlabs_rotator = APIKeyRotator(
            api_keys,
            self._settings.elevenlabs.api_key
        )

    async def speak(self, text: str) -> None:
        """Speak the text, falling back to Edge-TTS."""
        if not text or not text.strip():
            return

        self._is_speaking = True
        self._stop_requested = False

        await self._bus.publish(Event(
            type=EventTypes.TTS_STARTED,
            data={"text": text, "preview": text[:100], "voice": self._voice},
            source="tts",
        ))

        try:
            await self._speak_primary(text)
        except Exception as exc:
            logger.warning("tts.elevenlabs_failed_using_edge", error=str(exc), msg="ElevenLabs failed, falling back to Edge TTS")
            try:
                await self._speak_edge_tts(text)
            except Exception as fallback_exc:
                logger.error("tts.all_failed", error=str(fallback_exc))
        finally:
            self._is_speaking = False
            await self._bus.publish(Event(
                type=EventTypes.TTS_COMPLETED,
                data={"text": text[:100]},
                source="tts",
            ))

    async def _speak_primary(self, text: str) -> None:
        """Primary TTS implementation based on configured provider."""
        provider = self._settings.tts_provider
        if provider == "azure":
            await self._speak_azure(text)
        elif provider == "edge_tts":
            await self._speak_edge_tts(text)
        elif provider == "elevenlabs":
            await self._speak_elevenlabs(text)
        else:
            await self._speak_azure(text)

    async def _speak_azure(self, text: str) -> None:
        """Synthesize and play speech using Azure Speech."""
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
            tmp_path = tmp.name

        try:
            await self._synthesize_azure_to_file(text, Path(tmp_path))
            if self._stop_requested:
                return
            from jarvis.voice.audio import AudioPlayer
            await AudioPlayer.play_file(tmp_path)
        finally:
            Path(tmp_path).unlink(missing_ok=True)

    async def _synthesize_azure_to_file(self, text: str, output_path: Path) -> Path:
        """Synthesize speech using Azure Cognitive Services Speech SDK."""
        import os

        import azure.cognitiveservices.speech as speechsdk

        speech_key = os.environ.get("AZURE_SPEECH_KEY") or (
            self._settings.azure_speech.key if hasattr(self._settings, "azure_speech") else ""
        )
        service_region = os.environ.get("AZURE_SPEECH_REGION") or (
            self._settings.azure_speech.region if hasattr(self._settings, "azure_speech") else "centralindia"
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

        payload = {
            "text": text,
            "voice_settings": {
                "stability": 0.5,
                "similarity_boost": 0.75
            }
        }
        if self._settings.elevenlabs.model:
            payload["model_id"] = self._settings.elevenlabs.model

        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
            tmp_path = tmp.name

        try:
            for attempt in range(self._settings.elevenlabs.max_retries):
                api_key = self._elevenlabs_rotator.get_key()
                if not api_key:
                    raise ValueError("ElevenLabs API key not configured.")

                headers = {
                    "xi-api-key": api_key,
                    "Content-Type": "application/json"
                }

                try:
                    async with httpx.AsyncClient(timeout=self._settings.elevenlabs.timeout) as client:
                        response = await client.post(url, headers=headers, json=payload)
                        response.raise_for_status()
                        with open(tmp_path, "wb") as f:
                            f.write(response.content)
                        break  # Success, exit retry loop
                except httpx.HTTPStatusError as e:
                    error_msg = e.response.text
                    try:
                        error_data = e.response.json()
                        error_msg = error_data.get("detail", {}).get("message", error_msg) if isinstance(error_data.get("detail"), dict) else str(error_data)
                    except Exception:
                        pass

                    if e.response.status_code == 401 and attempt < self._settings.elevenlabs.max_retries - 1:
                        logger.debug("tts.elevenlabs.rotator", status=e.response.status_code, error=error_msg, msg="Rotating key")
                        self._elevenlabs_rotator.rotate()
                        continue

                    logger.error("tts.elevenlabs.error", status=e.response.status_code, error=error_msg)
                    raise e

            if self._stop_requested:
                return

            from jarvis.voice.audio import AudioPlayer
            await AudioPlayer.play_file(tmp_path)
            logger.debug("tts.elevenlabs_done", text_preview=text[:50])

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
            await AudioPlayer.play_file(tmp_path)

        finally:
            Path(tmp_path).unlink(missing_ok=True)

        logger.debug("tts.edge_tts_done", text_preview=text[:50])

    async def synthesize_to_file(
        self,
        text: str,
        output_path: str | Path,
    ) -> Path:
        """Synthesize speech to an audio file (MP3) without playing, using multi-tier fallback."""
        import os
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        preferred = self._settings.tts_provider or "azure"
        providers = [preferred]
        for p in ["offline", "azure", "edge_tts", "elevenlabs"]:
            if p not in providers:
                providers.append(p)

        last_error = None
        for provider in providers:
            try:
                if provider in ("offline", "piper", "pyttsx3", "kokoro"):
                    from jarvis.voice.offline import OfflineSpeechEngine

                    engine = OfflineSpeechEngine()
                    return await engine.synthesize_to_file(text, output_path)
                has_azure = bool(
                    os.environ.get("AZURE_SPEECH_KEY")
                    or (hasattr(self._settings, "azure_speech") and self._settings.azure_speech.key)
                )
                if provider == "azure" and has_azure:
                    return await self._synthesize_azure_to_file(text, output_path)
                elif provider == "edge_tts":
                    return await self._synthesize_edge_tts_to_file(text, output_path)
                elif provider == "elevenlabs" and self._elevenlabs_rotator.keys:
                    return await self._synthesize_elevenlabs_to_file(text, output_path)
            except Exception as exc:
                logger.warning("tts.provider_failed", provider=provider, error=str(exc))
                last_error = exc
                continue

        if last_error:
            raise last_error
        return output_path

    async def _synthesize_elevenlabs_to_file(self, text: str, output_path: Path) -> Path:
        """Synthesize using ElevenLabs."""
        voice_id = getattr(self, "_voice_id", None) or self._settings.elevenlabs.voice_id
        url = f"{self._settings.elevenlabs.base_url.rstrip('/')}/v1/text-to-speech/{voice_id}"

        payload = {
            "text": text,
            "voice_settings": {
                "stability": 0.5,
                "similarity_boost": 0.75
            }
        }
        if self._settings.elevenlabs.model:
            payload["model_id"] = self._settings.elevenlabs.model

        for attempt in range(self._settings.elevenlabs.max_retries):
            api_key = self._elevenlabs_rotator.get_key()
            if not api_key:
                raise ValueError("ElevenLabs API key not configured.")

            headers = {
                "xi-api-key": api_key,
                "Content-Type": "application/json"
            }

            try:
                async with httpx.AsyncClient(timeout=self._settings.elevenlabs.timeout) as client:
                    response = await client.post(url, headers=headers, json=payload)
                    response.raise_for_status()
                    with open(output_path, "wb") as f:
                        f.write(response.content)
                    break
            except httpx.HTTPStatusError as e:
                error_msg = e.response.text
                try:
                    error_data = e.response.json()
                    error_msg = error_data.get("detail", {}).get("message", error_msg) if isinstance(error_data.get("detail"), dict) else str(error_data)
                except Exception:
                    pass

                if e.response.status_code == 401 and attempt < self._settings.elevenlabs.max_retries - 1:
                    logger.debug("tts.elevenlabs.rotator", status=e.response.status_code, error=error_msg, msg="Rotating key")
                    self._elevenlabs_rotator.rotate()
                    continue

                logger.error("tts.elevenlabs.error", status=e.response.status_code, error=error_msg)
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
