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
            "inputs": [{"index": 2}],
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
