"""Verify the optional local audit models. Network downloads require --download."""

from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "build" / "models"
SOURCES = {
    "whisper-small.en-fp16-ov": (
        "https://huggingface.co/OpenVINO/whisper-small.en-fp16-ov/"
        "resolve/12c7b47492597de0a3b5b552cdb0e62c81d3679a/"
    ),
    "Qwen2.5-Coder-0.5B-Instruct-int4-ov": (
        "https://huggingface.co/OpenVINO/Qwen2.5-Coder-0.5B-Instruct-int4-ov/"
        "resolve/339876973306da551969e2d88991b7053be2029c/"
    ),
    "whisper-tiny.en-fp16-ov": (
        "https://huggingface.co/OpenVINO/whisper-tiny.en-fp16-ov/"
        "resolve/82b00e6b7ce190802f654f891257ccdbc50faadb/"
    ),
    "faster-whisper-tiny.en": (
        "https://huggingface.co/Systran/faster-whisper-tiny.en/"
        "resolve/0d3d19a32d3338f10357c0889762bd8d64bbdeba/"
    ),
    "face_detection_yunet_2023mar.onnx": (
        "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/"
        "face_detection_yunet/"
    ),
    "face_recognition_sface_2021dec.onnx": (
        "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/"
        "face_recognition_sface/"
    ),
}


def verify(target: Path, size: int, digest: str) -> None:
    if target.stat().st_size != size:
        raise ValueError(f"Incorrect length for {target.name}")
    with target.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != digest:
            raise ValueError(f"Incorrect SHA256 for {target.name}")


def download(url: str, target: Path, size: int, digest: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as stream:
        temp = Path(stream.name)
    try:
        with urllib.request.urlopen(url, timeout=90) as source, temp.open("wb") as out:
            if not source.geturl().startswith("https://"):
                raise ValueError("Model redirects must use HTTPS")
            while chunk := source.read(1024 * 1024):
                if out.tell() + len(chunk) > size:
                    raise ValueError("Model exceeds manifest size")
                out.write(chunk)
        verify(temp, size, digest)
        # Hard link creation never replaces a file created by another process.
        target.hardlink_to(temp)
    finally:
        temp.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true", help="Fetch missing public models")
    parser.add_argument("--speech-small", action="store_true", help="Include Whisper Small English")
    args = parser.parse_args()
    manifest = json.loads(Path(__file__).with_suffix(".json").read_text("utf8"))
    if args.speech_small:
        manifest.update(
            json.loads(Path(__file__).with_name("audit_speech_small.json").read_text("utf8"))
        )
    missing = 0
    total = 0
    for relative, (size, digest) in manifest.items():
        path = Path(relative)
        base = SOURCES[path.parts[0]]
        target = DEST / path
        if (
            target.resolve() != target
            or not target.is_relative_to(DEST)
            or ".." in path.parts
            or not (0 < size <= 700_000_000)
        ):
            raise ValueError("Unsafe destination or file size")
        if not target.exists():
            if not args.download:
                missing += 1
                continue
            print("Fetching", relative, flush=True)
            download(base + path.name, target, size, digest)
        verify(target, size, digest)
        total += size
    if missing:
        raise SystemExit(f"{missing} files missing. Review licenses and pass --download to fetch.")
    print(len(manifest), "files verified", total, "bytes")


if __name__ == "__main__":
    main()
