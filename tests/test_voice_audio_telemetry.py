"""Hardware-independent voice audio measurement and device-selection tests."""

from __future__ import annotations

import asyncio
import io
import sys
import wave
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi import HTTPException

from jarvis.server.auth import local_owner_principal
from jarvis.server.routes import voice as voice_routes
from jarvis.voice import assistant as voice_module
from jarvis.voice import audio as audio_module
from jarvis.voice.assistant import VoiceStateMachine
from jarvis.voice.audio import AudioPlayer, AudioRecorder, _audio_activity


def test_audio_activity_reports_measured_amplitude_and_frequency() -> None:
    sample_rate = 16_000
    time_axis = np.arange(sample_rate) / sample_rate
    samples = (np.sin(2 * np.pi * 440 * time_axis) * 16_384).astype(np.int16)

    activity = _audio_activity(samples, sample_rate)

    assert activity["rms"] == pytest.approx(0.3535, abs=0.002)
    assert activity["peak"] == pytest.approx(0.5, abs=0.001)
    assert activity["dominant_frequency_hz"] == pytest.approx(440, abs=1)


@pytest.mark.asyncio
async def test_selected_devices_are_applied_and_unavailable_devices_rejected(monkeypatch) -> None:
    state = VoiceStateMachine()
    recorder = SimpleNamespace(device=None)
    tts = SimpleNamespace(output_device=None)
    assistant = SimpleNamespace(state_machine=state, _recorder=recorder, _tts=tts)
    monkeypatch.setattr(
        voice_module,
        "list_audio_devices",
        lambda: {
            "available": True,
            "inputs": [{"index": 2}, {"index": 3}],
            "outputs": [{"index": 4}],
        },
    )
    monkeypatch.setattr(voice_module, "voice_assistant", assistant)

    selected = await voice_routes.select_voice_device(
        voice_routes.SelectAudioDeviceRequest(input_device=2, output_device=4),
        local_owner_principal(),
    )
    assert selected["selected_input_device"] == recorder.device == 2
    assert selected["selected_output_device"] == tts.output_device == 4

    with pytest.raises(HTTPException) as error:
        await voice_routes.select_voice_device(
            voice_routes.SelectAudioDeviceRequest(input_device=99),
            local_owner_principal(),
        )
    assert error.value.status_code == 422

    with pytest.raises(HTTPException):
        await voice_routes.select_voice_device(
            voice_routes.SelectAudioDeviceRequest(input_device=3, output_device=99),
            local_owner_principal(),
        )
    assert recorder.device == 2 and tts.output_device == 4


@pytest.mark.asyncio
async def test_local_playback_emits_measured_speaker_activity(tmp_path: Path, monkeypatch) -> None:
    class CallbackStopError(Exception):
        pass

    class OutputStream:
        def __init__(self, *, samplerate, channels, dtype, device, callback):
            assert samplerate == 16_000
            assert channels == 1
            assert dtype == "int16"
            assert device == 4
            self.callback = callback

        def __enter__(self):
            import numpy as np

            remaining = 1600
            while remaining:
                frames = min(1024, remaining)
                outdata = np.zeros((frames, 1), dtype=np.int16)
                try:
                    self.callback(outdata, frames, None, None)
                except CallbackStopError:
                    break
                remaining -= frames
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

    monkeypatch.setitem(
        sys.modules,
        "sounddevice",
        SimpleNamespace(OutputStream=OutputStream, CallbackStop=CallbackStopError),
    )
    observed = []
    monkeypatch.setattr(
        audio_module,
        "_publish_audio_activity",
        lambda loop, source, sample_rate, metrics, user_id, organization_id: observed.append(
            {
                "source": source,
                "sample_rate": sample_rate,
                "user_id": user_id,
                "organization_id": organization_id,
                **metrics,
            }
        ),
    )
    path = tmp_path / "tone.wav"
    tone = (np.sin(2 * np.pi * 440 * np.arange(1600) / 16_000) * 16_384).astype(np.int16)
    with wave.open(str(path), "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(16_000)
        stream.writeframes(tone.tobytes())

    await AudioPlayer.play_file(path, device=4, user_id=11, organization_id=2)

    assert len(observed) == 2
    assert all(item["source"] == "speaker" for item in observed)
    assert all(item["user_id"] == 11 and item["organization_id"] == 2 for item in observed)
    assert all(item["dominant_frequency_hz"] == pytest.approx(440, abs=20) for item in observed)


@pytest.mark.asyncio
async def test_selected_device_decodes_tts_mp3_before_playback(tmp_path: Path, monkeypatch) -> None:
    class CallbackStopError(Exception):
        pass

    class OutputStream:
        def __init__(self, *, samplerate, channels, dtype, device, callback):
            assert samplerate == 16_000
            assert channels == 1
            assert dtype == "int16"
            assert device == 4
            self.callback = callback

        def __enter__(self):
            output = np.zeros((1600, 1), dtype=np.int16)
            with pytest.raises(CallbackStopError):
                self.callback(output, 1600, None, None)
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

    class DecoderProcess:
        returncode = 0

        async def communicate(self):
            return audio_wav.getvalue(), b""

    audio_wav = io.BytesIO()
    tone = (np.sin(2 * np.pi * 440 * np.arange(1600) / 16_000) * 16_384).astype(np.int16)
    with wave.open(audio_wav, "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(16_000)
        stream.writeframes(tone.tobytes())

    monkeypatch.setitem(
        sys.modules,
        "sounddevice",
        SimpleNamespace(OutputStream=OutputStream, CallbackStop=CallbackStopError),
    )
    monkeypatch.setattr("shutil.which", lambda name: "ffmpeg.exe")

    async def create_process(*args, **kwargs):
        assert kwargs["stdout"] == asyncio.subprocess.PIPE
        assert kwargs["stderr"] == asyncio.subprocess.PIPE
        return DecoderProcess()

    monkeypatch.setattr(audio_module.asyncio, "create_subprocess_exec", create_process)
    monkeypatch.setattr(audio_module, "_publish_audio_activity", lambda *args: None)
    mp3_path = tmp_path / "response.mp3"
    mp3_path.write_bytes(b"synthetic test source")

    await AudioPlayer.play_file(mp3_path, device=4)


@pytest.mark.asyncio
async def test_cancelled_recording_releases_capture_state(monkeypatch) -> None:
    class InputStream:
        def __init__(self, *, device, **kwargs):
            assert device == 2

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

    monkeypatch.setitem(sys.modules, "sounddevice", SimpleNamespace(InputStream=InputStream))
    recorder = AudioRecorder(device=2)
    recording = asyncio.create_task(recorder.record_until_silence(max_duration=30))
    await asyncio.sleep(0)
    recording.cancel()
    with pytest.raises(asyncio.CancelledError):
        await recording
    assert recorder._recording is False


@pytest.mark.asyncio
async def test_cancelled_voice_session_stops_capture_and_recovers_idle() -> None:
    from jarvis.voice.assistant import VoiceAssistant, VoiceState

    stopped = SimpleNamespace(recorder=False, tts=False)

    class Recorder:
        device = None

        async def record_until_silence(self, **kwargs):
            await asyncio.Event().wait()

        def stop(self):
            stopped.recorder = True

    class TTS:
        output_device = None
        user_id = None
        organization_id = None

        def stop(self):
            stopped.tts = True

    voice = VoiceAssistant()
    voice._brain = object()
    voice._recorder = Recorder()
    voice._stt = object()
    voice._tts = TTS()
    session = asyncio.create_task(voice.listen_and_respond())
    await asyncio.sleep(0)
    session.cancel()
    with pytest.raises(asyncio.CancelledError):
        await session

    assert stopped.recorder is True
    assert stopped.tts is True
    assert voice.state_machine.state is VoiceState.IDLE


@pytest.mark.asyncio
async def test_tts_events_disclose_backend_without_recording_spoken_text(monkeypatch) -> None:
    from jarvis.events.bus import EventBus, EventTypes
    from jarvis.voice.tts import TextToSpeech

    tts = TextToSpeech(user_id=11, organization_id=2)
    bus = EventBus()
    tts._bus = bus

    async def speak_offline(text: str) -> None:
        assert text == "private spoken text"
        tts.last_backend = "offline"
        tts.text_sent_to_cloud = False

    monkeypatch.setattr(tts, "_speak_primary", speak_offline)
    await tts.speak("private spoken text")

    started = bus.get_history(EventTypes.TTS_STARTED)[0]
    completed = bus.get_history(EventTypes.TTS_COMPLETED)[0]
    assert "private spoken text" not in str(started.data)
    assert "private spoken text" not in str(completed.data)
    assert completed.data == {
        "status": "completed",
        "backend": "offline",
        "text_sent_to_cloud": False,
    }


@pytest.mark.asyncio
async def test_tts_stop_reports_cancelled_status(monkeypatch) -> None:
    from jarvis.events.bus import EventBus, EventTypes
    from jarvis.voice.tts import TextToSpeech

    tts = TextToSpeech()
    bus = EventBus()
    tts._bus = bus

    async def stop_during_synthesis(text: str) -> None:
        tts.stop()

    monkeypatch.setattr(tts, "_speak_primary", stop_during_synthesis)
    await tts.speak("cancel this speech")

    completed = bus.get_history(EventTypes.TTS_COMPLETED)[0]
    assert completed.data["status"] == "cancelled"


@pytest.mark.asyncio
async def test_offline_tts_failure_does_not_send_text_to_cloud(monkeypatch) -> None:
    from jarvis.events.bus import EventBus, EventTypes
    from jarvis.voice.tts import TextToSpeech

    tts = TextToSpeech()
    bus = EventBus()
    tts._bus = bus

    async def offline_failure(text: str) -> None:
        tts.last_backend = "offline"
        raise RuntimeError("offline engine unavailable")

    async def cloud_fallback(text: str) -> None:
        pytest.fail("offline TTS failure must not fall back to a cloud provider")

    monkeypatch.setattr(tts, "_speak_primary", offline_failure)
    monkeypatch.setattr(tts, "_speak_edge_tts", cloud_fallback)
    await tts.speak("private text")

    completed = bus.get_history(EventTypes.TTS_COMPLETED)[0]
    assert completed.data["status"] == "failed"
    assert completed.data["text_sent_to_cloud"] is False


@pytest.mark.parametrize("phase", ["listening", "transcribing", "processing", "speaking"])
async def test_voice_interrupt_releases_session_and_preserves_identity(phase):
    from unittest.mock import AsyncMock, Mock

    from jarvis.events.bus import EventBus
    from jarvis.server.auth import AuthPrincipal
    from jarvis.voice.assistant import VoiceAssistant, VoiceState

    voice = VoiceAssistant()
    voice._bus = EventBus()
    actor = AuthPrincipal(27, "member", "user", 42)
    entered = asyncio.Event()

    async def hold(*args, **kwargs):
        entered.set()
        await asyncio.Event().wait()

    answer = SimpleNamespace(
        content="reply", plan=None, provider="local", model="unit", latency_ms=5
    )
    voice._brain = SimpleNamespace(process=AsyncMock(return_value=answer))
    voice._stt = SimpleNamespace(transcribe_bytes=AsyncMock(return_value="Question"))
    voice._recorder = SimpleNamespace(
        record_until_silence=AsyncMock(return_value=b"0" * 32000), stop=Mock()
    )
    voice._tts = SimpleNamespace(speak=AsyncMock(), stop=Mock())
    operations = {
        "listening": voice._recorder.record_until_silence,
        "transcribing": voice._stt.transcribe_bytes,
        "processing": voice._brain.process,
        "speaking": voice._tts.speak,
    }
    operations[phase].side_effect = hold
    session = asyncio.create_task(voice.listen_and_respond(actor))
    try:
        await asyncio.wait_for(entered.wait(), 2)
        if phase in ("processing", "speaking"):
            voice._brain.process.assert_awaited_once_with(
                "Question", channel="voice", principal=actor
            )
        voice.interrupt()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(session, 1)
        assert voice.state_machine.state == VoiceState.IDLE
        assert voice._recorder.stop.called and voice._tts.stop.called
        events = voice._bus.get_history("voice.state_changed")
        assert events and all((e.user_id, e.organization_id) == (27, 42) for e in events)
        assert events[-1].data["state"] == "idle"
        operations[phase].side_effect = None
        assert (await voice.listen_and_respond(actor))["response"] == "reply"
    finally:
        if not session.done():
            session.cancel()
            await asyncio.gather(session, return_exceptions=True)


def test_voice_host_routes_refuse_foreign_and_device_sessions():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from jarvis.server.auth import AuthPrincipal, get_current_principal

    app = FastAPI()
    app.include_router(voice_routes.router)
    with TestClient(app) as client:
        for actor in [
            AuthPrincipal(2, "other", "admin", 2),
            AuthPrincipal(1, "paired", "admin", 1, device_id="phone"),
            AuthPrincipal(1, "member", "user", 1),
        ]:
            app.dependency_overrides[get_current_principal] = lambda: actor
            assert client.get("/voice/state").status_code == 403
            assert client.get("/voice/devices").status_code == 403
            assert client.post("/voice/devices/select", json={"input_device": 1}).status_code == 403
            assert client.post("/voice/interrupt").status_code == 403
            assert (
                client.post("/voice/wake", files={"file": ("bad.wav", b"not audio")}).status_code
                == 403
            )


def test_wake_clip_rejects_invalid_and_truncated_wav_without_stt():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from jarvis.server.auth import get_current_principal

    app = FastAPI()
    app.include_router(voice_routes.router)
    app.dependency_overrides[get_current_principal] = local_owner_principal
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", ""))
        wav.writeframes(bytes(16000))
    with TestClient(app) as client:
        for data in (b"", b"RIFF", buf.getvalue()[:-2]):
            res = client.post("/voice/wake", files={"file": ("invalid.wav", data)})
            assert res.status_code == 422


async def test_companion_cannot_inject_commands_into_local_wake(monkeypatch):
    from unittest.mock import Mock

    from jarvis.events.bus import Event, EventBus, EventTypes
    from jarvis.server.auth import AuthPrincipal
    from jarvis.server.routes.hud import event_visible
    from jarvis.voice.wake_word import WakeWordDetector

    detector = WakeWordDetector()
    detector._bus = EventBus()
    show = Mock()
    handler = Mock()
    detector.on_wake(handler)
    monkeypatch.setattr(detector, "_activate_pc_window", show)
    event = Event(
        type=EventTypes.WAKE_WORD_DETECTED,
        source="companion",
        data={"text": "Jarvis, open notes"},
        user_id=1,
        organization_id=1,
    )

    async def emit():
        await detector._bus.publish(event)

    monkeypatch.setattr(detector, "_listen", emit)
    await detector.start()
    assert not detector.is_active
    await emit()
    show.assert_called_once()
    handler.assert_not_called()
    assert not event_visible(event, AuthPrincipal(1, "device", "admin", 1, device_id="phone"))
    assert event_visible(event, local_owner_principal())
    assert detector.command_after_wake("Hey, Jarvis. Open notes") == "Open notes"
    assert not detector.command_after_wake("I told Jarvis to open notes")
    assert not detector.command_after_wake("Jarvisson opens notes")
