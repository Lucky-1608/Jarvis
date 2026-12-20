"""Tests for Phase 1: Speaker Biometrics (Voice ID), Echo Suppression, STT Cleanup & Tray Orb."""

from __future__ import annotations

import hashlib
import io
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest

from jarvis.voice import voice_id
from jarvis.voice.assistant import (
    VoiceAssistant,
    VoiceState,
    _fix_heard,
    clear_said_history,
    is_own_echo,
    remember_said,
)
from jarvis.voice.tray_orb import (
    JarvisTrayOrb,
    load_tray_settings,
    render_orb_icon,
)


def _sine_clip(seconds: float = 1.6, freq: float = 220.0, sr: int = 16000) -> np.ndarray:
    t = np.arange(int(seconds * sr), dtype=np.float32) / sr
    return (0.4 * np.sin(2.0 * np.pi * freq * t)).astype(np.float32)


def _wav_bytes(clip: np.ndarray, sr: int = 16000) -> bytes:
    pcm16 = (np.clip(clip, -1.0, 1.0) * 32767.0).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm16.tobytes())
    return buf.getvalue()


class _FakeOnnxSession:
    """Deterministic fake WeSpeaker session keyed on mean energy / spectral centroid."""

    def run(self, _outputs, inputs):
        feats = inputs["feats"][0]  # (frames, 80)
        low = float(feats[:, :20].mean())
        high = float(feats[:, 40:].mean())
        vec = np.zeros(256, dtype=np.float32)
        vec[0] = 1.0 + low
        vec[1] = 1.0 + high
        return [vec[None, :]]


# ---------------------------------------------------------------------------
# Voice ID unit tests
# ---------------------------------------------------------------------------


def test_mel_bank_and_fbank_shapes() -> None:
    bank = voice_id._mel_bank()
    assert bank.shape == (80, 256)
    assert np.all(bank >= 0.0)
    assert np.isfinite(bank).all()

    clip = _sine_clip(1.0)
    feats = voice_id.fbank(clip)
    assert feats.ndim == 2
    assert feats.shape[1] == 80
    assert feats.dtype == np.float32
    assert np.isfinite(feats).all()

    # Very short clips should pad cleanly instead of crashing
    tiny = voice_id.fbank(np.zeros(50, dtype=np.float32))
    assert tiny.shape == (1, 80)


def test_speech_seconds_and_short_clip_passthrough(tmp_path: Path) -> None:
    mgr = voice_id.VoiceIDManager(data_dir=tmp_path, threshold=0.3)
    mgr.model_path.write_bytes(b"fake-onnx")
    mgr._session_cache = (mgr.model_path, _FakeOnnxSession())

    # Without onnxruntime installed or with it mocked, patch active() to True
    with patch.object(mgr, "active", return_value=True):
        owner_clip = _sine_clip(1.5, freq=220.0)
        mgr.enroll([owner_clip, owner_clip, owner_clip])
        assert mgr.voiceprint_path.exists()

        # Short clip (< 0.8s) returns None score -> allowed through
        short = _sine_clip(0.4, freq=880.0)
        assert voice_id._speech_seconds(short) < voice_id.MIN_SECONDS
        assert mgr.score(short) is None
        assert mgr.is_owner(short) is True


def test_voice_id_enroll_verify_forget_and_threshold(tmp_path: Path) -> None:
    mgr = voice_id.VoiceIDManager(data_dir=tmp_path, threshold=0.5)
    mgr.model_path.write_bytes(b"fake-onnx")

    owner_vec = np.zeros(256, dtype=np.float32)
    owner_vec[0] = 1.0
    impostor_vec = np.zeros(256, dtype=np.float32)
    impostor_vec[1] = 1.0

    def fake_embed(audio: np.ndarray) -> np.ndarray:
        return owner_vec if float(audio[10]) >= 0 else impostor_vec

    owner_audio = _sine_clip(1.5, freq=220.0)
    owner_audio[10] = 0.25
    impostor_audio = _sine_clip(1.5, freq=440.0)
    impostor_audio[10] = -0.25

    with (
        patch.object(mgr, "embed", side_effect=fake_embed),
        patch.object(mgr, "active", return_value=True),
    ):
        unit = mgr.enroll([owner_audio, owner_audio, owner_audio])
        assert pytest.approx(float(np.linalg.norm(unit)), rel=1e-4) == 1.0
        assert mgr.is_enrolled()
        assert mgr.score(owner_audio) == pytest.approx(1.0, abs=1e-4)
        assert mgr.is_owner(owner_audio) is True
        assert mgr.score(impostor_audio) == pytest.approx(0.0, abs=1e-4)
        assert mgr.is_owner(impostor_audio) is False

    assert mgr.forget() is True
    assert mgr.forget() is False
    assert not mgr.is_enrolled()


def test_voice_id_ensure_model_sha256_verification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mgr = voice_id.VoiceIDManager(data_dir=tmp_path)
    payload = b"verified-wespeaker-weights"
    good_sha = hashlib.sha256(payload).hexdigest()
    monkeypatch.setattr(voice_id, "SHA256", good_sha)

    # Corrupted cached file is deleted and re-downloaded
    mgr.model_path.write_bytes(b"corrupted-bytes")

    good_resp = MagicMock()
    good_resp.content = payload
    good_resp.raise_for_status = MagicMock()
    with patch("httpx.get", return_value=good_resp):
        assert mgr.ensure_model() is True
        assert mgr.model_path.read_bytes() == payload

    # Bad download checksum is rejected and cleaned up
    mgr.model_path.unlink()
    bad_resp = MagicMock()
    bad_resp.content = b"tampered-weights"
    bad_resp.raise_for_status = MagicMock()
    with patch("httpx.get", return_value=bad_resp):
        assert mgr.ensure_model() is False
        assert not mgr.model_path.exists()


def test_pcm16_to_float32_wav_and_raw() -> None:
    clip = _sine_clip(0.5, sr=16000)
    wav = _wav_bytes(clip, sr=16000)
    decoded = voice_id.pcm16_to_float32(wav)
    assert len(decoded) == len(clip)
    assert decoded.dtype == np.float32


# ---------------------------------------------------------------------------
# Echo suppression & STT cleanup tests
# ---------------------------------------------------------------------------


def test_is_own_echo_and_fix_heard() -> None:
    clear_said_history()
    remember_said("The current temperature in Hyderabad is twenty eight degrees and clear.")

    assert is_own_echo("current temperature in Hyderabad is twenty eight degrees") is True
    assert is_own_echo("open chrome and check my email right now") is False
    assert is_own_echo("yes please") is False  # < 4 words never blocked as echo

    clear_said_history()
    assert is_own_echo("current temperature in Hyderabad is twenty eight degrees") is False

    assert _fix_heard("check my bug boundary program") == "check my bug bounty program"
    assert _fix_heard("switch to sentinal mode please") == "switch to sentinel mode please"
    assert _fix_heard("hey jarvas run pie test") == "hey Jarvis run pytest"


# ---------------------------------------------------------------------------
# VoiceAssistant integration tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_voice_assistant_gates_non_owner_and_echo() -> None:
    clear_said_history()
    assistant = VoiceAssistant()
    assistant._brain = MagicMock()
    assistant._brain.process = AsyncMock(
        return_value=SimpleNamespace(
            content="Running pytest now.",
            plan=None,
            provider="local",
            model="test",
            latency_ms=12.0,
        )
    )
    assistant._stt = MagicMock()
    assistant._stt.transcribe_bytes = AsyncMock(return_value="jarvas run pie test")
    assistant._stt.last_backend = "offline"
    assistant._stt.audio_sent_to_cloud = False
    assistant._tts = MagicMock()
    assistant._tts.speak = AsyncMock()
    assistant._tts.last_backend = "pyttsx3"
    assistant._tts.text_sent_to_cloud = False
    assistant._recorder = MagicMock()
    raw_audio = _wav_bytes(_sine_clip(1.2))
    assistant._recorder.record_until_silence = AsyncMock(return_value=raw_audio)

    # 1. Non-owner rejected when voice_id is active
    with (
        patch.object(voice_id, "active", return_value=True),
        patch.object(voice_id, "is_owner", return_value=False),
    ):
        res = await assistant.listen_and_respond()
        assert res["ignored"] is True
        assert res["reason"] == "speaker_not_owner"
        assert assistant.state_machine.state == VoiceState.IDLE
        assistant._brain.process.assert_not_awaited()

    # 2. Owner allowed, STT mishearing fixed before reaching brain
    with (
        patch.object(voice_id, "active", return_value=True),
        patch.object(voice_id, "is_owner", return_value=True),
    ):
        res = await assistant.listen_and_respond()
        assert res["text"] == "Jarvis run pytest"
        assistant._brain.process.assert_awaited_once()
        assert assistant._brain.process.call_args[0][0] == "Jarvis run pytest"

    # 3. Own TTS echo suppressed
    remember_said("I have completed the full security audit report for you.")
    assistant._stt.transcribe_bytes = AsyncMock(
        return_value="completed the full security audit report for you"
    )
    assistant._brain.process.reset_mock()
    with patch.object(voice_id, "active", return_value=False):
        res = await assistant.listen_and_respond()
        assert res["ignored"] is True
        assert res["reason"] == "own_echo"
        assistant._brain.process.assert_not_awaited()


# ---------------------------------------------------------------------------
# Tray Orb unit tests
# ---------------------------------------------------------------------------


def test_tray_orb_state_menu_and_persistence(tmp_path: Path) -> None:
    cfg = tmp_path / "tray.json"
    observed: list[str] = []
    orb = JarvisTrayOrb(
        settings_path=cfg,
        on_state_change=observed.append,
        hud_url="http://127.0.0.1:8000/",
        api_base="http://127.0.0.1:8000",
    )
    assert orb.state == "idle"
    assert orb.set_state("hearing", publish=False) == "hearing"
    assert orb.set_state("thinking", publish=False) == "thinking"
    assert orb.set_state("speaking", publish=False) == "speaking"
    assert orb.set_state("error", publish=False) == "error"
    assert observed == ["hearing", "thinking", "speaking", "error"]

    with pytest.raises(ValueError):
        orb.set_state("unknown_state", publish=False)

    assert orb.toggle_listening() is False
    assert orb.state == "paused"
    assert orb.toggle_private_voice() is True
    assert orb.select_mic("USB Microphone") == "USB Microphone"
    assert orb.select_voice("offline (pyttsx3)") == "offline (pyttsx3)"

    reloaded = load_tray_settings(cfg)
    assert reloaded["listening"] is False
    assert reloaded["private_voice"] is True
    assert reloaded["mic"] == "USB Microphone"
    assert reloaded["voice"] == "offline (pyttsx3)"

    menu = orb.build_menu_spec()
    ids = {item["id"] for item in menu}
    assert {
        "launch_hud",
        "toggle_widget",
        "toggle_listening",
        "toggle_private_voice",
        "microphone",
        "voice",
        "quit",
    } <= ids

    try:
        img = render_orb_icon("hearing", 64)
        assert img.size == (64, 64)
    except ImportError:
        pytest.skip("Pillow not installed")
