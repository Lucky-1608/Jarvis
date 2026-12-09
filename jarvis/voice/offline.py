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
import shutil
import subprocess
import tempfile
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
    has_openvino = _module_available("openvino")
    has_kokoro = _module_available("kokoro") or _module_available("kokoro_onnx")
    has_piper_py = _module_available("piper")
    has_piper_bin = shutil.which("piper") is not None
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
            "offline_available": has_faster_whisper,
            "backends": {
                "faster_whisper": has_faster_whisper,
                "groq_cloud": True,
                "azure_speech": has_azure_speech,
                "elevenlabs_cloud": True,
            },
            "text_fallback_supported": True,
        },
        "tts": {
            "offline_available": has_kokoro or has_piper_py or has_piper_bin or has_pyttsx3,
            "backends": {
                "kokoro": has_kokoro,
                "piper": has_piper_py or has_piper_bin,
                "pyttsx3": has_pyttsx3,
                "edge_tts": has_edge_tts,
                "azure_speech": has_azure_speech,
                "elevenlabs_cloud": True,
            },
            "text_fallback_supported": True,
        },
        "wake_word": {
            "offline_available": has_openwakeword,
            "backends": {
                "openwakeword": has_openwakeword,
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
        self.whisper_model_name = whisper_model
        self.compute_type = compute_type
        self.cpu_threads = cpu_threads
        self._whisper_model: Any = None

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
    ) -> Path:
        """Synthesize speech locally using Piper or pyttsx3."""
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        piper_bin = shutil.which("piper")
        if piper_bin and piper_model_path and Path(piper_model_path).is_file():
            def _run_piper() -> Path:
                proc = subprocess.run(
                    [piper_bin, "--model", piper_model_path, "--output_file", str(output_path)],
                    input=text.encode("utf-8"),
                    capture_output=True,
                    timeout=30,
                    check=False,
                )
                if proc.returncode != 0 or not output_path.exists():
                    raise RuntimeError(
                        f"Piper synthesis failed: {proc.stderr.decode('utf-8', errors='replace')[:200]}"
                    )
                return output_path

            loop = asyncio.get_running_loop()
            return await loop.run_in_executor(None, _run_piper)

        if _module_available("pyttsx3"):
            def _run_pyttsx3() -> Path:
                import pyttsx3

                engine = pyttsx3.init()
                engine.save_to_file(text, str(output_path))
                engine.runAndWait()
                if not output_path.exists():
                    raise RuntimeError("pyttsx3 failed to create output audio file.")
                return output_path

            loop = asyncio.get_running_loop()
            return await loop.run_in_executor(None, _run_pyttsx3)

        raise RuntimeError(
            "No offline TTS backend available. Install `piper-tts` or `pyttsx3`, "
            "or use cloud/text fallback."
        )
