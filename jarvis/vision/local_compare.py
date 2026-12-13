"""Bounded local image comparison. No cameras, recognition gallery or identity decisions."""

from __future__ import annotations

import base64
import io
import math
import os
import threading
from pathlib import Path
from typing import Any

_face_lock = threading.Lock()


def decode_image(encoded: str) -> Any:
    from PIL import Image, ImageOps

    if not 0 < len(encoded) <= 4_194_304:
        raise ValueError("Use an image up to 3 MiB")
    try:
        data = base64.b64decode(encoded, validate=True)
        with Image.open(io.BytesIO(data), formats=["PNG", "JPEG"]) as source:
            if (
                source.width * source.height > 8_388_608
                or max(source.size) > 8192
                or getattr(source, "n_frames", 1) != 1
            ):
                raise ValueError("Use a single frame up to eight megapixels")
            return ImageOps.exif_transpose(source).convert("RGB")
    except (Image.DecompressionBombError, OSError, SyntaxError, ValueError) as exc:
        raise ValueError("Invalid or oversized JPEG or PNG") from exc


def compare_faces(first: str, second: str, *, consent: bool) -> float:
    """A similarity score for a consenting subject's two uploads. No authentication use."""
    if consent is not True:
        raise PermissionError("Consent is required for each comparison")
    detector_path = Path(os.getenv("JARVIS_YUNET_MODEL", ""))
    recognizer_path = Path(os.getenv("JARVIS_SFACE_MODEL", ""))
    if not all(
        path.is_file() and path.suffix == ".onnx" for path in (detector_path, recognizer_path)
    ):
        raise RuntimeError("Set the local YuNet and SFace ONNX model paths")
    if not _face_lock.acquire(blocking=False):
        raise BlockingIOError("A comparison is already active")
    try:
        import cv2
        import numpy as np

        detector = cv2.FaceDetectorYN.create(str(detector_path), "", (320, 320), 0.9)
        recognizer = cv2.FaceRecognizerSF.create(str(recognizer_path), "")

        def features(payload: str) -> Any:
            image = decode_image(payload)
            image.thumbnail((1024, 1024))
            if min(image.size) < 64:
                raise ValueError("Use an image at least 64 pixels on each side")
            bgr = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)
            detector.setInputSize(image.size)
            _, faces = detector.detect(bgr)
            if faces is None or len(faces) != 1:
                raise ValueError("Provide exactly one clearly visible face per image")
            return recognizer.feature(recognizer.alignCrop(bgr, faces[0])).copy()

        score = float(
            recognizer.match(features(first), features(second), cv2.FaceRecognizerSF_FR_COSINE)
        )
        if not math.isfinite(score) or abs(score) > 1.0001:
            raise RuntimeError("Invalid model output")
        return round(max(-1.0, min(score, 1.0)), 5)
    finally:
        _face_lock.release()
