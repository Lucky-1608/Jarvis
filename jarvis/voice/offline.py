"""
Jarvis OS — Configurable Offline-First Speech & Wake-Word Capabilities.

Probes and wraps optional local speech engines optimized for CPU-only hardware
(e.g., Intel Core Ultra 7, integrated graphics, 16 GB RAM, no dedicated GPU):
- STT: faster-whisper (CPU int8 / OpenVINO-compatible settings)
- TTS: Kokoro, Piper CLI/module, or pyttsx3
- Wake-word: openWakeWord

Never fabricates transcriptions or audio when optional engines are uninstalled;
reports real runtime availability so callers can cleanly fall back to cloud
providers or text mode.
"""

from __future__ import annotations

import asyncio
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from typing import Any

import structlog

logger = structlog.get_logger(__name__)

# Hardware-tuned defaults for Intel Core Ultra 7 / 16 GB RAM (no discrete GPU required)
DEFAULT_OFFLINE_WHISPER_MODEL = "base.en"
DEFAULT_OFFLINE_COMPUTE_TYPE = "int8"
DEFAULT_OFFLINE_CPU_THREADS = 4


def _module_available(module_name: str) -> bool:
    try:
        return importlib.util.find_spec(module_name) is not None
    except Exception:
        return False


def get_offline_speech_capabilities() -> dict[str, Any]:
    """Return honest runtime availability of offline STT, TTS, and wake-word backends."""
    has_faster_whisper = _module_available("faster_whisper")
    from jarvis.voice.intel_speech import configured_model

    has_openvino = _module_available("openvino")
    intel_ready = configured_model() is not None
    has_kokoro = (
        _module_available("kokoro_onnx")
        and Path(os.getenv("KOKORO_MODEL_PATH", "")).is_file()
        and Path(os.getenv("KOKORO_VOICES_PATH", "")).is_file()
    )
    has_piper_bin = bool(
        shutil.which("piper") and Path(os.getenv("PIPER_MODEL_PATH", "")).is_file()
    )
    has_pyttsx3 = _module_available("pyttsx3")
    has_openwakeword = _module_available("openwakeword")
    has_edge_tts = _module_available("edge_tts")
    has_azure_speech = _module_available("azure.cognitiveservices.speech")

    return {
        "hardware_profile": {
            "target": "CPU / Integrated Graphics (Intel Core Ultra 7, 16 GB RAM)",
            "gpu_required": False,
            "recommended_whisper_model": DEFAULT_OFFLINE_WHISPER_MODEL,
            "recommended_compute_type": DEFAULT_OFFLINE_COMPUTE_TYPE,
            "recommended_cpu_threads": DEFAULT_OFFLINE_CPU_THREADS,
            "openvino_available": has_openvino,
        },
        "stt": {
            "offline_available": has_faster_whisper or intel_ready,
            "backends": {
                "faster_whisper": has_faster_whisper,
                "openvino": intel_ready,
                "groq_cloud": True,
                "azure_speech": has_azure_speech,
                "elevenlabs_cloud": True,
            },
            "text_fallback_supported": True,
        },
        "tts": {
            "offline_available": has_kokoro or has_piper_bin or has_pyttsx3,
            "backends": {
                "kokoro": has_kokoro,
                "piper": has_piper_bin,
                "pyttsx3": has_pyttsx3,
                "edge_tts": has_edge_tts,
                "azure_speech": has_azure_speech,
                "elevenlabs_cloud": True,
            },
            "text_fallback_supported": True,
        },
        "wake_word": {
            "offline_available": intel_ready or has_faster_whisper,
            "backends": {
                "openwakeword": has_openwakeword,
                "local_transcript": intel_ready or has_faster_whisper,
            },
            "opt_in_required": True,
        },
    }


class OfflineSpeechEngine:
    """Lazy-loaded offline speech adapter (faster-whisper + piper/pyttsx3)."""

    def __init__(
        self,
        whisper_model: str = DEFAULT_OFFLINE_WHISPER_MODEL,
        compute_type: str = DEFAULT_OFFLINE_COMPUTE_TYPE,
        cpu_threads: int = DEFAULT_OFFLINE_CPU_THREADS,
    ) -> None:
        self.whisper_model_name = os.getenv("FASTER_WHISPER_PATH") or whisper_model
        self.compute_type = compute_type
        self.cpu_threads = cpu_threads
        self._whisper_model: Any = None
        self.last_backend: str | None = None

    def _load_whisper(self) -> Any:
        if self._whisper_model is not None:
            return self._whisper_model
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise RuntimeError(
                "Offline STT requires `faster-whisper` (pip install faster-whisper)."
            ) from exc

        self._whisper_model = WhisperModel(
            self.whisper_model_name,
            device="cpu",
            compute_type=self.compute_type,
            cpu_threads=self.cpu_threads,
            local_files_only=True,
        )
        return self._whisper_model

    async def transcribe_bytes(
        self,
        audio_bytes: bytes,
        language: str | None = None,
        suffix: str = ".wav",
    ) -> str:
        """Transcribe audio bytes locally using faster-whisper on CPU."""
        if not audio_bytes:
            return ""

        def _run() -> str:
            model = self._load_whisper()
            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
                tmp.write(audio_bytes)
                tmp_path = Path(tmp.name)
            try:
                lang = language.split("-")[0] if language else None
                segments, _info = model.transcribe(
                    str(tmp_path),
                    language=lang,
                    beam_size=1,
                    vad_filter=True,
                )
                return " ".join((seg.text or "").strip() for seg in segments).strip()
            finally:
                tmp_path.unlink(missing_ok=True)

        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, _run)

    async def synthesize_to_file(
        self,
        text: str,
        output_path: Path,
        piper_model_path: str | None = None,
        *,
        backend: str = "offline",
    ) -> Path:
        """Synthesize speech locally using Piper or pyttsx3."""
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        self.last_backend = backend
        if backend == "kokoro":
            model = Path(os.getenv("KOKORO_MODEL_PATH", ""))
            voices = Path(os.getenv("KOKORO_VOICES_PATH", ""))
            if not model.is_file() or not voices.is_file() or not _module_available("kokoro_onnx"):
                raise RuntimeError("Kokoro ONNX requires a local model and voices file")

            def synthesize_kokoro() -> Path:
                import numpy as np
                from kokoro_onnx import Kokoro

                samples, rate = Kokoro(str(model), str(voices)).create(
                    text,
                    voice=os.getenv("KOKORO_VOICE") or "af_sarah",
                    speed=1.0,
                    lang="en-us",
                )
                if not len(samples) or not np.isfinite(samples).all():
                    raise RuntimeError("Kokoro returned no valid audio")
                with wave.open(str(output_path), "wb") as stream:
                    stream.setparams((1, 2, int(rate), 0, "NONE", "not compressed"))
                    stream.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
                return output_path

            return await asyncio.to_thread(synthesize_kokoro)

        piper_model_path = piper_model_path or os.getenv("PIPER_MODEL_PATH")
        piper_bin = shutil.which("piper") if backend in {"offline", "piper"} else None
        if piper_bin and piper_model_path and Path(piper_model_path).is_file():
            self.last_backend = "piper"

            def _run_piper() -> Path:
                proc = subprocess.run(
                    [piper_bin, "--model", piper_model_path, "--output_file", str(output_path)],
                    input=text.encode("utf-8"),
                    capture_output=True,
                    timeout=30,
                    check=False,
                )
                if (
                    proc.returncode != 0
                    or not output_path.is_file()
                    or not output_path.stat().st_size
                ):
                    raise RuntimeError(
                        "Piper synthesis failed: "
                        f"{proc.stderr.decode('utf-8', errors='replace')[:200]}"
                    )
                return output_path

            loop = asyncio.get_running_loop()
            return await loop.run_in_executor(None, _run_piper)

        if backend in {"offline", "pyttsx3"} and _module_available("pyttsx3"):
            self.last_backend = "pyttsx3"

            # SAPI uses COM. A native driver failure must not terminate the server.
            proc = await asyncio.create_subprocess_exec(
                sys.executable,
                "-I",
                str(Path(__file__).with_name("local_synthesis.py")),
                str(output_path.resolve()),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            try:
                async with asyncio.timeout(30):
                    await proc.communicate(text.encode("utf-8"))
            finally:
                if proc.returncode is None:
                    proc.kill()
                    await proc.wait()
            if proc.returncode or not output_path.is_file() or output_path.stat().st_size <= 44:
                raise RuntimeError("System speech driver did not return audio")
            return output_path

        raise RuntimeError(
            "No offline TTS backend available. Install `piper-tts` or `pyttsx3`, "
            "or use cloud/text fallback."
        )
