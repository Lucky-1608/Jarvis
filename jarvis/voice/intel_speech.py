"""Opt-in, local-only OpenVINO Whisper transcription of bounded audio clips."""

from __future__ import annotations

import importlib.util
import io
import os
import threading
from pathlib import Path
from typing import Any

_lock = threading.Lock()
_model: tuple[Path, str, Any] | None = None


def configured_model() -> Path | None:
    raw = os.getenv("OPENVINO_WHISPER_PATH", "").strip()
    if not raw or not all(importlib.util.find_spec(m) for m in ("av", "openvino_genai")):
        return None
    path = Path(raw).resolve()
    if not all(
        (path / name).is_file()
        for name in (
            "openvino_encoder_model.xml",
            "openvino_decoder_model.xml",
            "openvino_encoder_model.bin",
            "openvino_decoder_model.bin",
            "openvino_detokenizer.xml",
            "openvino_detokenizer.bin",
            "generation_config.json",
        )
    ):
        return None
    return path


def decode_clip(data: bytes) -> Any:
    import av
    import numpy as np

    if not 0 < len(data) <= 16 * 1024 * 1024:
        raise ValueError("Expected up to 16 MiB of audio")
    chunks = []
    samples = 0
    with av.open(io.BytesIO(data), options={"protocol_whitelist": "pipe"}) as source:
        if not source.streams.audio:
            raise ValueError("No audio track")
        resampler = av.AudioResampler(format="flt", layout="mono", rate=16000)
        for frame in source.decode(audio=0):
            for block in resampler.resample(frame):
                samples += block.samples
                if samples > 16000 * 120:
                    raise ValueError("Clip exceeds 120 seconds")
                chunks.append(block.to_ndarray().reshape(-1))
        for block in resampler.resample(None):
            chunks.append(block.to_ndarray().reshape(-1))
    if not chunks:
        raise ValueError("No decoded samples")
    pcm = np.concatenate(chunks)
    if len(pcm) > 16000 * 120 or not np.isfinite(pcm).all():
        raise ValueError("Invalid audio samples")
    return pcm.clip(-1, 1)


def transcribe(data: bytes, language: str | None, stop: threading.Event) -> str:
    """Keep at most one compiled speech model. Never download missing files."""
    global _model
    path = configured_model()
    if path is None:
        raise RuntimeError("Install the intel extra and configure OPENVINO_WHISPER_PATH")
    device = os.getenv("OPENVINO_WHISPER_DEVICE", "CPU").upper()
    if device not in {"CPU", "GPU", "AUTO"}:
        raise ValueError("Unknown OpenVINO speech device")
    if not _lock.acquire(blocking=False):
        raise RuntimeError("Speech inference is busy")
    try:
        import openvino_genai as genai

        pcm = decode_clip(data)
        if stop.is_set() or max(abs(pcm.min()), abs(pcm.max())) < 0.001:
            return ""
        if _model is None or _model[:2] != (path, device):
            options = {"INFERENCE_NUM_THREADS": 4} if device == "CPU" else {}
            _model = (path, device, genai.WhisperPipeline(path, device, **options))
        engine = _model[2]
        options = {}
        if language and engine.get_generation_config().is_multilingual:
            options["language"] = f"<|{language.split('-')[0].lower()}|>"
        if stop.is_set():
            return ""
        result = engine.generate(
            pcm,
            max_new_tokens=448,
            streamer=lambda _: (
                genai.StreamingStatus.CANCEL if stop.is_set() else genai.StreamingStatus.RUNNING
            ),
            **options,
        )
        return str(result).strip()
    finally:
        _lock.release()
