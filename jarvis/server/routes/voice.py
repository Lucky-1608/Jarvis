"""
Jarvis OS — Voice API Routes.

POST /api/voice/transcribe  — Upload audio and get transcription
POST /api/voice/speak       — Synthesize speech from text
GET  /api/voice/voices      — List available TTS voices
"""

from __future__ import annotations

import asyncio
import base64
import tempfile
from pathlib import Path

import structlog
from fastapi import APIRouter, Depends, File, UploadFile, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from jarvis.server.auth import (
    AuthPrincipal,
    authenticate_websocket,
    credential_active,
    get_current_principal,
    workspace_owner,
)

logger = structlog.get_logger(__name__)
router = APIRouter()


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------
class SpeakRequest(BaseModel):
    text: str = Field(..., max_length=10_000, description="Text to speak")
    voice: str = Field("en-US-GuyNeural", description="TTS voice name")


class TranscriptionResponse(BaseModel):
    text: str
    language: str = ""
    duration_s: float = 0.0
    backend: str | None = None
    audio_sent_to_cloud: bool = False


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@router.post("/voice/transcribe", response_model=TranscriptionResponse)
async def transcribe_audio(
    file: UploadFile = File(...),
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """
    Upload an audio file and receive a text transcription.

    Accepts WAV, MP3, or raw PCM audio.
    """
    from jarvis.voice.stt import SpeechToText

    stt = SpeechToText(model_size="base")

    # Save uploaded file to temp
    from jarvis.server.limits import read_upload_limited

    content = await read_upload_limited(file)
    suffix = Path(file.filename or "audio.wav").suffix or ".wav"

    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(content)
        tmp_path = tmp.name

    try:
        text = await stt.transcribe_file(tmp_path)
        return TranscriptionResponse(
            text=text,
            backend=stt.last_backend,
            audio_sent_to_cloud=stt.audio_sent_to_cloud,
        )
    finally:
        Path(tmp_path).unlink(missing_ok=True)


def _audio_format(data: bytes) -> str:
    if data.startswith(b"RIFF") and data[8:12] == b"WAVE" and len(data) > 44:
        return "wav"
    if data.startswith(b"ID3") or (len(data) > 2 and data[0] == 255 and data[1] & 224 == 224):
        return "mp3"
    raise ValueError("Invalid synthesized audio")


@router.post("/voice/speak")
async def speak_text(
    request: SpeakRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """
    Synthesize text to speech and return base64 audio with its actual format.
    """
    from jarvis.voice.tts import TextToSpeech

    tts = TextToSpeech(
        voice=request.voice,
        user_id=principal.user_id,
        organization_id=principal.organization_id,
    )

    with tempfile.NamedTemporaryFile(suffix=tts.output_suffix, delete=False) as tmp:
        tmp_path = tmp.name

    try:
        await tts.synthesize_to_file(request.text, tmp_path)

        with open(tmp_path, "rb") as f:
            audio_bytes = f.read()

        audio_b64 = base64.b64encode(audio_bytes).decode("utf-8")

        return {
            "audio_base64": audio_b64,
            "format": _audio_format(audio_bytes),
            "backend": tts.last_backend,
            "text_sent_to_cloud": tts.text_sent_to_cloud,
            "voice": request.voice if tts.last_backend in {"azure", "edge_tts"} else None,
            "size_bytes": len(audio_bytes),
            "text_fallback": False,
        }
    except Exception as exc:
        logger.warning("voice.synthesis_failed", error_type=type(exc).__name__)
        return {
            "audio_base64": None,
            "format": "text",
            "voice": request.voice if tts.last_backend in {"azure", "edge_tts"} else None,
            "size_bytes": 0,
            "text_fallback": True,
            "text": request.text,
            "fallback_reason": "TTS synthesis unavailable",
            "backend": tts.last_backend,
            "text_sent_to_cloud": tts.text_sent_to_cloud,
        }
    finally:
        Path(tmp_path).unlink(missing_ok=True)


@router.get("/voice/capabilities")
async def voice_capabilities(principal: AuthPrincipal = Depends(get_current_principal)):
    """Report real offline and cloud STT/TTS/wake-word capabilities and privacy mode."""
    from jarvis.config.settings import get_settings
    from jarvis.voice.offline import get_offline_speech_capabilities

    settings = get_settings()
    caps = get_offline_speech_capabilities()
    caps["stt_engine"] = settings.stt_provider
    caps["tts_engine"] = settings.tts_provider
    caps["cloud_fallback_disclosed"] = True
    return caps


class WakeDraft(BaseModel):
    detected: bool
    command: str = ""


@router.post("/voice/wake", response_model=WakeDraft)
async def review_voice_note(
    file: UploadFile = File(...),
    principal: AuthPrincipal = Depends(get_current_principal),
) -> WakeDraft:
    """Start a review-only voice turn. No live capture, cloud STT or tool execution."""
    import io
    import wave

    from fastapi import HTTPException

    from jarvis.server.limits import read_upload_limited
    from jarvis.voice.wake_word import WakeWordDetector

    await workspace_owner(principal)
    clip = await read_upload_limited(file, maximum=6 * 1024 * 1024)
    try:
        with wave.open(io.BytesIO(clip)) as wav:
            frames = wav.getnframes()
            if (
                not 8000 <= wav.getframerate() <= 48000
                or not 0 < frames <= 30 * wav.getframerate()
                or wav.getnchannels() not in (1, 2)
                or wav.getsampwidth() != 2
                or len(wav.readframes(frames)) != frames * 2 * wav.getnchannels()
            ):
                raise ValueError
    except (EOFError, wave.Error, ValueError) as exc:
        raise HTTPException(422, "Use a 16-bit PCM WAV up to 30 seconds, 8 to 48 kHz") from exc

    detector = WakeWordDetector()
    heard: list[str] = []
    detector.on_wake(heard.append)
    try:
        async with asyncio.timeout(95):
            if not await detector.listen_once(clip) or not heard:
                return WakeDraft(detected=False)
    except TimeoutError as exc:
        raise HTTPException(504, "Local voice check timed out") from exc
    return WakeDraft(detected=True, command=detector.command_after_wake(heard[0]))


@router.get("/voice/state")
async def voice_state(principal: AuthPrincipal = Depends(get_current_principal)):
    await workspace_owner(principal)
    from jarvis.voice.assistant import voice_assistant

    return voice_assistant.state_machine.to_dict()


@router.post("/voice/interrupt")
async def interrupt_voice(principal: AuthPrincipal = Depends(get_current_principal)):
    """Interrupt active TTS playback (barge-in) and transition voice state to IDLE."""
    await workspace_owner(principal)
    from jarvis.voice.assistant import voice_assistant

    return voice_assistant.interrupt()


@router.get("/voice/devices")
async def voice_devices(principal: AuthPrincipal = Depends(get_current_principal)):
    await workspace_owner(principal)
    from jarvis.voice.assistant import list_audio_devices, voice_assistant

    devices = list_audio_devices()
    devices["selected_input_device"] = voice_assistant.state_machine.selected_input_device
    devices["selected_output_device"] = voice_assistant.state_machine.selected_output_device
    return devices


class SelectAudioDeviceRequest(BaseModel):
    input_device: int | None = None
    output_device: int | None = None


@router.post("/voice/devices/select")
async def select_voice_device(
    body: SelectAudioDeviceRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    await workspace_owner(principal)
    from fastapi import HTTPException

    from jarvis.voice.assistant import list_audio_devices, voice_assistant

    available = list_audio_devices()
    if not available["available"]:
        raise HTTPException(
            status_code=503, detail=available.get("error", "Audio devices unavailable")
        )
    if body.input_device is not None:
        if body.input_device not in {device["index"] for device in available["inputs"]}:
            raise HTTPException(
                status_code=422, detail="Selected input is not an available audio input"
            )
    if body.output_device is not None:
        if body.output_device not in {device["index"] for device in available["outputs"]}:
            raise HTTPException(
                status_code=422, detail="Selected output is not an available audio output"
            )
    # Validate both devices before changing either selection.
    if body.input_device is not None:
        voice_assistant.state_machine.selected_input_device = body.input_device
        if voice_assistant._recorder:
            voice_assistant._recorder.device = body.input_device
    if body.output_device is not None:
        voice_assistant.state_machine.selected_output_device = body.output_device
        if voice_assistant._tts:
            voice_assistant._tts.output_device = body.output_device
    return voice_assistant.state_machine.to_dict()


@router.get("/voice/voices")
async def list_voices(
    language: str = "en",
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """List available TTS voices for a language."""
    from jarvis.config.settings import get_settings
    from jarvis.voice.tts import TextToSpeech

    provider = get_settings().tts_provider
    if provider != "edge_tts":
        # Local engines select their own voice. Avoid unrelated cloud discovery.
        return {"language": language, "count": 0, "voices": [], "backend": provider}
    try:
        voices = await TextToSpeech.list_voices(language)
    except Exception:
        voices = []

    return {"language": language, "count": len(voices), "voices": voices}


@router.websocket("/voice/stream")
async def transcribe_stream(ws: WebSocket):
    """
    WebSocket endpoint for real-time transcription.
    Client sends binary audio (webm/mp4/wav) chunks.
    Server processes with ultra-fast STT and streams transcription text back.
    """
    if not await authenticate_websocket(ws):
        return
    await ws.accept()
    import json

    from jarvis.voice.stt import SpeechToText

    stt = SpeechToText(model_size="base")

    try:
        while True:
            # Receive either binary audio bytes or text command
            message = await ws.receive()
            if message.get("type") == "websocket.disconnect":
                break

            if not await credential_active(ws.state.principal, ws.url.path):
                await ws.close(code=1008, reason="Session revoked")
                return
            audio_bytes = message.get("bytes")
            text_data = message.get("text")

            if text_data:
                try:
                    payload = json.loads(text_data)
                    action = payload.get("action")
                    if action == "ping":
                        await ws.send_json({"type": "pong"})
                        continue
                except Exception:
                    pass

            if not audio_bytes or len(audio_bytes) < 100:
                continue
            from jarvis.server.limits import MAX_UPLOAD_BYTES

            if len(audio_bytes) > MAX_UPLOAD_BYTES:
                await ws.send_json({"error": "Audio chunk exceeds the size limit"})
                continue

            try:
                # Transcribe audio bytes directly (using Groq Whisper turbo or Azure)
                text = await stt.transcribe_bytes(audio_bytes, filename="audio.webm")
                await ws.send_json(
                    {
                        "text": text,
                        "done": False,
                        "interim": True,
                        "backend": stt.last_backend,
                        "audio_sent_to_cloud": stt.audio_sent_to_cloud,
                    }
                )
            except WebSocketDisconnect:
                raise
            except RuntimeError as e:
                if "close message has been sent" in str(e):
                    raise WebSocketDisconnect()
                logger.error("voice.stream.error", error=str(e))
                try:
                    await ws.send_json({"error": str(e), "text": ""})
                except Exception:
                    pass
            except Exception as e:
                logger.error("voice.stream.error", error=str(e))
                try:
                    await ws.send_json({"error": str(e), "text": ""})
                except Exception:
                    pass

    except WebSocketDisconnect:
        logger.debug("voice.stream.disconnected")
    except asyncio.CancelledError:
        pass
    except Exception as exc:
        logger.error("voice.stream.fatal", error=str(exc))


@router.websocket("/voice/tts_stream")
async def tts_stream(ws: WebSocket):
    """
    WebSocket endpoint for real-time TTS streaming.
    Client sends text sentences. Server streams back base64 audio chunks.
    """
    if not await authenticate_websocket(ws):
        return
    await ws.accept()

    from jarvis.voice.tts import TextToSpeech

    tts = TextToSpeech(
        voice="en-US-GuyNeural",
        user_id=ws.state.principal.user_id,
        organization_id=ws.state.principal.organization_id,
    )

    try:
        while True:
            data = await ws.receive_json()
            if not await credential_active(ws.state.principal, ws.url.path):
                await ws.close(code=1008, reason="Session revoked")
                return
            text = data.get("text", "")
            from jarvis.server.limits import MAX_TTS_CHARACTERS

            if not isinstance(text, str):
                await ws.send_json({"error": "Text must be a string"})
                continue
            if len(text) > MAX_TTS_CHARACTERS:
                await ws.send_json({"error": "Text exceeds the synthesis size limit"})
                continue
            if not text:
                continue

            with tempfile.NamedTemporaryFile(suffix=tts.output_suffix, delete=False) as tmp:
                tmp_path = tmp.name

            try:
                # In a true streaming TTS (like ElevenLabs or Azure), we would yield chunks.
                # Here we synthesize the sentence chunk and return it.
                await tts.synthesize_to_file(text, tmp_path)

                with open(tmp_path, "rb") as f:
                    audio_bytes = f.read()

                audio_b64 = base64.b64encode(audio_bytes).decode("utf-8")
                await ws.send_json(
                    {
                        "audio_base64": audio_b64,
                        "text": text,
                        "format": _audio_format(audio_bytes),
                        "backend": tts.last_backend,
                        "text_sent_to_cloud": tts.text_sent_to_cloud,
                    }
                )
            except WebSocketDisconnect:
                raise
            except RuntimeError as e:
                if "close message has been sent" in str(e):
                    raise WebSocketDisconnect()
                logger.error("voice.tts_stream.error", error=str(e))
                try:
                    await ws.send_json({"error": str(e)})
                except Exception:
                    pass
            except Exception as e:
                logger.error("voice.tts_stream.error", error=str(e))
                try:
                    await ws.send_json({"error": str(e)})
                except Exception:
                    pass
            finally:
                Path(tmp_path).unlink(missing_ok=True)

    except WebSocketDisconnect:
        logger.debug("voice.tts_stream.disconnected")
    except asyncio.CancelledError:
        pass
    except Exception as exc:
        logger.error("voice.tts_stream.fatal", error=str(exc))
        try:
            await ws.send_json({"error": str(exc)})
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Speaker Biometrics (Voice ID) Endpoints
# ---------------------------------------------------------------------------
@router.get("/voice/id")
async def get_voice_id_status(
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Return owner Voice ID enrollment status, threshold, and read-aloud lines."""
    await workspace_owner(principal)
    from jarvis.voice.voice_id import voice_id_manager

    return voice_id_manager.status()


@router.post("/voice/id/enroll")
async def enroll_voice_id(
    files: list[UploadFile] = File(...),
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Enroll the owner's voiceprint from 3+ audio recordings (>= 1.5s each)."""
    from fastapi import HTTPException

    from jarvis.server.limits import read_upload_limited
    from jarvis.voice.voice_id import SR, pcm16_to_float32, voice_id_manager

    await workspace_owner(principal)
    if len(files) < 3 or len(files) > 5:
        raise HTTPException(
            status_code=422,
            detail="Provide between 3 and 5 audio recordings (16-bit PCM WAV or raw PCM)",
        )

    clips = []
    for upload in files:
        raw = await read_upload_limited(upload, maximum=5_000_000)
        try:
            clip = await asyncio.to_thread(pcm16_to_float32, raw)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if len(clip) < int(SR * 1.5):
            raise HTTPException(
                status_code=422,
                detail="Each enrollment recording must be at least 1.5 seconds long",
            )
        clips.append(clip)

    if not await asyncio.to_thread(voice_id_manager.ensure_model):
        raise HTTPException(status_code=503, detail="Voice ID ONNX model unavailable")

    await asyncio.to_thread(voice_id_manager.enroll, clips)
    return {"enrolled": True, "clips": len(clips), "threshold": voice_id_manager.threshold}


@router.post("/voice/id/verify")
async def verify_voice_id(
    file: UploadFile = File(...),
    rate: int = 16000,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Verify whether an uploaded 16-bit PCM/WAV clip matches the enrolled owner."""
    from fastapi import HTTPException

    from jarvis.server.limits import read_upload_limited
    from jarvis.voice.voice_id import pcm16_to_float32, voice_id_manager

    await workspace_owner(principal)
    if not 8000 <= rate <= 96000:
        raise HTTPException(status_code=422, detail="Sample rate must be between 8000 and 96000 Hz")
    if not voice_id_manager.active():
        return {
            "owner": True,
            "score": None,
            "active": False,
            "threshold": voice_id_manager.threshold,
        }

    raw = await read_upload_limited(file, maximum=rate * 2 * 30)
    try:
        clip = await asyncio.to_thread(pcm16_to_float32, raw, rate)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    sim = await asyncio.to_thread(voice_id_manager.score, clip)
    owner = sim is None or sim >= voice_id_manager.threshold
    return {
        "owner": owner,
        "score": sim,
        "active": True,
        "threshold": voice_id_manager.threshold,
    }


@router.delete("/voice/id")
async def forget_voice_id(
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Delete the enrolled owner voiceprint."""
    await workspace_owner(principal)
    from jarvis.voice.voice_id import voice_id_manager

    return {"forgot": voice_id_manager.forget()}
