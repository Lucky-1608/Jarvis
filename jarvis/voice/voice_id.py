"""
Jarvis OS — Local Speaker Biometrics (Voice ID).

Verifies that spoken utterances match the enrolled owner's voice using the
WeSpeaker ResNet34 ONNX model (``voxceleb_resnet34_LM.onnx``) and 80-band
Kaldi-style log-mel filterbanks computed directly in NumPy.

Graceful degradation:
- If ``onnxruntime`` is not installed, the model is not downloaded, or no
  voiceprint is enrolled, Voice ID is inactive and all utterances pass through.
- Short confirmation clips (< ``MIN_SECONDS`` = 0.8 s of speech) cannot be
  reliably verified and are let through.
"""

from __future__ import annotations

import hashlib
import io
import os
import wave
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import structlog

logger = structlog.get_logger(__name__)

SR = 16000
MIN_SECONDS = 0.8  # shorter clips ("yes", "stop", "cancel") pass through
URL = (
    "https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM"
    "/resolve/main/voxceleb_resnet34_LM.onnx"
)
SHA256 = "7bb2f06e9df17cdf1ef14ee8a15ab08ed28e8d0ef5054ee135741560df2ec068"

LINES: list[str] = [
    "Jarvis, what's the weather like today?",
    "Jarvis, open my email and read the latest message.",
    "Jarvis, set a timer for ten minutes and remind me to stretch.",
]


def get_voice_id_dir() -> Path:
    """Resolve the Voice ID storage directory (default ``~/.jarvis/voiceid``)."""
    configured = os.environ.get("JARVIS_VOICE_ID_DIR", "").strip()
    if configured:
        return Path(configured).expanduser()
    return Path.home() / ".jarvis" / "voiceid"


def get_threshold() -> float:
    """Return the configured cosine similarity threshold (default 0.3)."""
    raw = os.environ.get("JARVIS_VOICE_ID_THRESHOLD", "0.3").strip()
    try:
        return float(raw)
    except ValueError:
        return 0.3


DIR = get_voice_id_dir()
MODEL = DIR / "voxceleb_resnet34_LM.onnx"
PRINT = DIR / "owner.npy"
THRESHOLD = get_threshold()


@lru_cache(maxsize=1)
def _mel_bank() -> np.ndarray:
    """Kaldi-style 80 triangular mel filters over 256 FFT bins (20 Hz to 8 kHz)."""

    def mel(freq: Any) -> np.ndarray:
        return 1127.0 * np.log(1.0 + np.asarray(freq, dtype=np.float64) / 700.0)

    edges = np.linspace(float(mel(20.0)), float(mel(SR / 2)), 82)
    bins = mel(np.arange(256, dtype=np.float64) * SR / 512.0)
    lo, mid, hi = edges[:-2, None], edges[1:-1, None], edges[2:, None]
    up = (bins - lo) / (mid - lo)
    down = (hi - bins) / (hi - mid)
    return np.maximum(0.0, np.minimum(up, down))  # (80, 256)


def fbank(audio: np.ndarray) -> np.ndarray:
    """Compute ``(frames, 80)`` mean-normalized Kaldi log-mel features."""
    x = np.asarray(audio, dtype=np.float64).reshape(-1) * 32768.0
    if len(x) < 400:
        x = np.pad(x, (0, 400 - len(x)), mode="constant")
    n = 1 + (len(x) - 400) // 160
    frames = x[np.arange(400)[None, :] + 160 * np.arange(n)[:, None]]
    frames = frames - frames.mean(axis=1, keepdims=True)
    frames[:, 1:] -= 0.97 * frames[:, :-1].copy()
    frames[:, 0] *= 0.03
    window = (0.5 - 0.5 * np.cos(2.0 * np.pi * np.arange(400) / 399.0)) ** 0.85
    power = np.abs(np.fft.rfft(frames * window, 512)) ** 2
    feats = np.log(np.maximum(power[:, :256] @ _mel_bank().T, 1.19e-7))
    return (feats - feats.mean(axis=0)).astype(np.float32)


def pcm16_to_float32(audio: bytes, sample_rate: int = SR) -> np.ndarray:
    """Convert raw 16-bit mono PCM or WAV bytes to 16 kHz float32 in ``[-1, 1]``."""
    if not audio:
        return np.zeros(0, dtype=np.float32)

    rate = sample_rate
    raw_pcm = audio
    channels = 1
    if audio[:4] == b"RIFF" and len(audio) >= 44 and audio[8:12] == b"WAVE":
        with wave.open(io.BytesIO(audio), "rb") as wf:
            rate = wf.getframerate()
            channels = wf.getnchannels()
            if wf.getsampwidth() != 2:
                raise ValueError("Voice ID requires 16-bit PCM WAV audio")
            raw_pcm = wf.readframes(wf.getnframes())

    trimmed = raw_pcm[: (len(raw_pcm) // (2 * channels)) * (2 * channels)]
    if not trimmed:
        return np.zeros(0, dtype=np.float32)

    pcm = np.frombuffer(trimmed, dtype=np.int16).astype(np.float32) / 32768.0
    if channels > 1:
        pcm = pcm.reshape(-1, channels).mean(axis=1)

    if rate != SR and len(pcm) > 1:
        x_old = np.arange(len(pcm), dtype=np.float64)
        x_new = np.arange(0, len(pcm), rate / SR, dtype=np.float64)
        pcm = np.interp(x_new, x_old, pcm).astype(np.float32)
    return pcm.astype(np.float32)


def _speech_seconds(audio: np.ndarray) -> float:
    """Estimate active speech duration using 20 ms RMS frames above 15% peak."""
    arr = np.asarray(audio, dtype=np.float32).reshape(-1)
    n_frames = len(arr) // 320
    if n_frames <= 0:
        return 0.0
    frames = arr[: n_frames * 320].reshape(-1, 320)
    rms = np.sqrt((frames.astype(np.float64) ** 2).mean(axis=1))
    peak = float(rms.max()) if len(rms) else 0.0
    if peak <= 0.0:
        return 0.0
    return float((rms > 0.15 * peak).sum() * 0.02)


class VoiceIDManager:
    """Manages WeSpeaker ResNet34 ONNX verification and owner voiceprint storage."""

    def __init__(
        self,
        data_dir: Path | None = None,
        threshold: float | None = None,
    ) -> None:
        self._dir_override = data_dir
        self._threshold_override = threshold
        self._owner_cache: tuple[Path, np.ndarray | None] | None = None
        self._session_cache: tuple[Path, Any] | None = None

    @property
    def data_dir(self) -> Path:
        return self._dir_override if self._dir_override is not None else get_voice_id_dir()

    @property
    def model_path(self) -> Path:
        return self.data_dir / "voxceleb_resnet34_LM.onnx"

    @property
    def voiceprint_path(self) -> Path:
        return self.data_dir / "owner.npy"

    @property
    def threshold(self) -> float:
        return (
            self._threshold_override if self._threshold_override is not None else get_threshold()
        )

    def clear_cache(self) -> None:
        self._owner_cache = None
        self._session_cache = None

    def ensure_model(self, *, download: bool = True) -> bool:
        """Verify cached ONNX model SHA-256, downloading if missing and allowed."""
        model_path = self.model_path
        try:
            if model_path.exists():
                digest = hashlib.sha256(model_path.read_bytes()).hexdigest()
                if digest == SHA256:
                    return True
                logger.warning("voice_id.checksum_mismatch_cached", path=str(model_path))
                model_path.unlink(missing_ok=True)
                self._session_cache = None

            if not download:
                return False

            import httpx

            self.data_dir.mkdir(parents=True, exist_ok=True)
            tmp = model_path.with_suffix(".part")
            resp = httpx.get(URL, follow_redirects=True, timeout=120)
            resp.raise_for_status()
            tmp.write_bytes(resp.content)
            digest = hashlib.sha256(tmp.read_bytes()).hexdigest()
            if digest != SHA256:
                tmp.unlink(missing_ok=True)
                logger.warning("voice_id.checksum_mismatch_download")
                return False
            tmp.replace(model_path)
            self._session_cache = None
            return True
        except Exception as exc:
            logger.warning("voice_id.model_download_failed", error=str(exc))
            return False

    def _get_session(self) -> Any:
        model_path = self.model_path
        if self._session_cache is not None and self._session_cache[0] == model_path:
            return self._session_cache[1]
        import onnxruntime as ort

        session = ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
        self._session_cache = (model_path, session)
        return session

    def embed(self, audio: np.ndarray) -> np.ndarray:
        """Return unit-length speaker embedding for a 16 kHz float32 clip."""
        session = self._get_session()
        feats = fbank(audio)[None]
        out = np.asarray(session.run(None, {"feats": feats})[0][0], dtype=np.float32)
        norm = float(np.linalg.norm(out))
        return out / norm if norm > 0 else out

    def load_owner(self) -> np.ndarray | None:
        vp = self.voiceprint_path
        if self._owner_cache is not None and self._owner_cache[0] == vp:
            return self._owner_cache[1]
        if not vp.exists():
            self._owner_cache = (vp, None)
            return None
        vec = np.asarray(np.load(vp), dtype=np.float32)
        self._owner_cache = (vp, vec)
        return vec

    def enroll(self, clips: list[np.ndarray]) -> np.ndarray:
        """Average clip embeddings and persist normalized owner voiceprint."""
        if not clips:
            raise ValueError("At least one audio clip is required for enrollment")
        embeddings = [self.embed(c) for c in clips]
        mean = np.mean(embeddings, axis=0).astype(np.float32)
        norm = float(np.linalg.norm(mean))
        unit = mean / norm if norm > 0 else mean
        self.data_dir.mkdir(parents=True, exist_ok=True)
        np.save(self.voiceprint_path, unit)
        self._owner_cache = (self.voiceprint_path, unit)
        logger.info("voice_id.enrolled", clip_count=len(clips))
        return unit

    def forget(self) -> bool:
        """Delete stored owner voiceprint. Returns True if one existed."""
        vp = self.voiceprint_path
        had = vp.exists()
        vp.unlink(missing_ok=True)
        self._owner_cache = (vp, None)
        if had:
            logger.info("voice_id.forgotten")
        return had

    def is_enrolled(self) -> bool:
        return self.voiceprint_path.exists()

    def active(self) -> bool:
        """True only when both model and owner voiceprint exist and ONNX is usable."""
        if not self.model_path.exists() or self.load_owner() is None:
            return False
        try:
            import onnxruntime  # noqa: F401
        except ImportError:
            return False
        return True

    def score(self, audio: np.ndarray) -> float | None:
        """Cosine similarity to owner in [-1, 1], or None when unjudgeable."""
        if not self.active():
            return None
        if _speech_seconds(audio) < MIN_SECONDS:
            return None
        owner = self.load_owner()
        if owner is None:
            return None
        return float(self.embed(audio) @ owner)

    def is_owner(self, audio: np.ndarray) -> bool:
        """True unless Voice ID is active and clip scores below threshold."""
        try:
            sim = self.score(audio)
        except Exception as exc:
            logger.warning("voice_id.verification_failed", error=str(exc))
            return True
        if sim is not None:
            logger.info("voice_id.scored", score=round(sim, 3), threshold=self.threshold)
            return sim >= self.threshold
        return True

    def status(self) -> dict[str, Any]:
        return {
            "enrolled": self.is_enrolled(),
            "model_present": self.model_path.exists(),
            "active": self.active(),
            "threshold": self.threshold,
            "min_seconds": MIN_SECONDS,
            "voiceprint_path": str(self.voiceprint_path),
            "lines": list(LINES),
        }


voice_id_manager = VoiceIDManager()


def ensure_model(*, download: bool = True) -> bool:
    return voice_id_manager.ensure_model(download=download)


def embed(audio: np.ndarray) -> np.ndarray:
    return voice_id_manager.embed(audio)


def enroll(clips: list[np.ndarray]) -> np.ndarray:
    return voice_id_manager.enroll(clips)


def forget() -> bool:
    return voice_id_manager.forget()


def active() -> bool:
    return voice_id_manager.active()


def score(audio: np.ndarray) -> float | None:
    return voice_id_manager.score(audio)


def is_owner(audio: np.ndarray) -> bool:
    return voice_id_manager.is_owner(audio)


__all__ = [
    "DIR",
    "LINES",
    "MIN_SECONDS",
    "MODEL",
    "PRINT",
    "SHA256",
    "SR",
    "THRESHOLD",
    "URL",
    "VoiceIDManager",
    "_mel_bank",
    "_speech_seconds",
    "active",
    "embed",
    "enroll",
    "ensure_model",
    "fbank",
    "forget",
    "get_threshold",
    "get_voice_id_dir",
    "is_owner",
    "pcm16_to_float32",
    "score",
    "voice_id_manager",
]
