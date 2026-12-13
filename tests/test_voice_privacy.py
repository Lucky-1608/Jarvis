"""Offline speech must not leave the machine when a local engine fails."""

from pathlib import Path

import pytest

from jarvis.voice.offline import OfflineSpeechEngine
from jarvis.voice.stt import SpeechToText
from jarvis.voice.tts import TextToSpeech


async def unavailable(*args, **kwargs):
    raise RuntimeError("local engine unavailable")


async def cloud_forbidden(*args, **kwargs):
    pytest.fail("Cloud processing is forbidden for a local request")


async def test_local_transcription_never_uses_configured_cloud(monkeypatch):
    stt = SpeechToText()
    monkeypatch.setattr(stt._settings, "stt_provider", "offline")
    monkeypatch.setenv("GROQ_API_KEY", "fixture")
    monkeypatch.setattr(OfflineSpeechEngine, "transcribe_bytes", unavailable)
    monkeypatch.setattr(stt, "_transcribe_groq", cloud_forbidden)
    assert await stt.transcribe_bytes(bytes(300)) == ""
    assert not stt.audio_sent_to_cloud


@pytest.mark.parametrize("backend", ["offline", "piper", "pyttsx3", "kokoro"])
async def test_local_file_synthesis_never_falls_through(monkeypatch, tmp_path: Path, backend):
    tts = TextToSpeech()
    monkeypatch.setattr(tts._settings, "tts_provider", backend)
    monkeypatch.setattr(OfflineSpeechEngine, "synthesize_to_file", unavailable)
    monkeypatch.setattr(tts, "_synthesize_azure_to_file", cloud_forbidden)
    monkeypatch.setattr(tts, "_synthesize_edge_tts_to_file", cloud_forbidden)
    monkeypatch.setattr(tts, "_synthesize_elevenlabs_to_file", cloud_forbidden)
    with pytest.raises(RuntimeError, match="local engine unavailable"):
        await tts.synthesize_to_file("private note", tmp_path / "speech.wav")
    assert not tts.text_sent_to_cloud


async def test_file_failure_reports_text_and_no_leaked_details(monkeypatch):
    from jarvis.config.settings import get_settings
    from jarvis.server.auth import local_owner_principal
    from jarvis.server.routes.voice import SpeakRequest, speak_text

    monkeypatch.setattr(get_settings(), "tts_provider", "offline")
    monkeypatch.setattr(OfflineSpeechEngine, "synthesize_to_file", unavailable)
    result = await speak_text(SpeakRequest(text="my draft"), local_owner_principal())
    assert result["text_fallback"] and result["audio_base64"] is None
    assert result["text_sent_to_cloud"] is False and result["backend"] == "offline"
    assert "local engine" not in result["fallback_reason"]
