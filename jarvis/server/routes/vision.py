"""
Jarvis OS — Vision API Routes.

POST /api/vision/analyze     — Upload image for analysis
POST /api/vision/screenshot  — Capture and analyze screen
POST /api/vision/find        — Find a UI element on screen
POST /api/vision/errors      — Check screen for errors
"""

from __future__ import annotations

import base64

import structlog
from fastapi import APIRouter, Depends, File, Query, UploadFile
from pydantic import BaseModel, Field

from jarvis.server.auth import AuthPrincipal, get_current_principal

logger = structlog.get_logger(__name__)

router = APIRouter()


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------
class AnalyzeRequest(BaseModel):
    query: str = Field(
        "Describe what's in this image.",
        max_length=2_000,
        description="Question about the image",
    )


class AnalyzeImageRequest(BaseModel):
    query: str = Field("Describe what's in this image.", max_length=2_000)
    image_b64: str = Field(..., description="Base64 encoded image")


class FindElementRequest(BaseModel):
    description: str = Field(
        "primary action button",
        max_length=2_000,
        description="Description of the UI element to find",
    )


class VisionResponse(BaseModel):
    summary: str = ""
    elements: list[dict] = []
    application: str = ""
    errors_detected: list[str] = []
    recommended_actions: list[str] = []
    confidence: float = 0.0


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
try:
    import python_multipart  # noqa: F401

    HAS_MULTIPART = True
except ImportError:
    HAS_MULTIPART = False


if HAS_MULTIPART:

    @router.post("/vision/analyze", response_model=VisionResponse)
    async def analyze_image(
        query: str = Query("Describe what's in this image.", max_length=2_000),
        file: UploadFile = File(...),
        principal: AuthPrincipal = Depends(get_current_principal),
    ):
        """Upload an image file and analyze it with AI vision."""
        from jarvis.server.limits import read_upload_limited
        from jarvis.vision.analyzer import VisionAnalyzer

        try:
            content = await read_upload_limited(file)
            image_b64 = base64.b64encode(content).decode("utf-8")

            analyzer = VisionAnalyzer()
            result = await analyzer.analyze_screenshot(image_b64, query=query)

            return VisionResponse(**result.to_dict())
        except Exception as exc:
            logger.error("vision.analyze_failed", error=str(exc))
            return VisionResponse(
                summary=f"Image analysis failed: {exc}",
                errors_detected=[str(exc)],
                confidence=0.0,
            )
else:

    @router.post("/vision/analyze", response_model=VisionResponse)
    async def analyze_image(
        request: AnalyzeImageRequest,
        principal: AuthPrincipal = Depends(get_current_principal),
    ):
        """Analyze base64 image data with AI vision."""
        from jarvis.vision.analyzer import VisionAnalyzer

        try:
            analyzer = VisionAnalyzer()
            result = await analyzer.analyze_screenshot(request.image_b64, query=request.query)

            return VisionResponse(**result.to_dict())
        except Exception as exc:
            logger.error("vision.analyze_failed", error=str(exc))
            return VisionResponse(
                summary=f"Image analysis failed: {exc}",
                errors_detected=[str(exc)],
                confidence=0.0,
            )


@router.post("/vision/screenshot", response_model=VisionResponse)
async def analyze_screen(
    request: AnalyzeRequest | None = None,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Capture the current screen and analyze it."""
    from jarvis.vision.analyzer import VisionAnalyzer

    try:
        analyzer = VisionAnalyzer()
        query = (
            request.query
            if request and request.query
            else (
                "What application is open? What's happening on screen? Describe all visible "
                "elements."
            )
        )
        result = await analyzer.read_screen(query=query)
        return VisionResponse(**result.to_dict())
    except Exception as exc:
        logger.error("vision.screenshot_failed", error=str(exc))
        return VisionResponse(
            summary=f"Screen capture or analysis failed: {exc}",
            errors_detected=[str(exc)],
            confidence=0.0,
        )


@router.get("/vision/uia-inspect")
async def vision_uia_inspect(
    hwnd: int = 0,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Prefer deterministic Win32 UI Automation & local OCR before expensive vision-model calls."""
    from jarvis.vision.analyzer import VisionAnalyzer

    analyzer = VisionAnalyzer()
    return await analyzer.inspect_uia_and_ocr(hwnd=hwnd)


@router.post("/vision/find", response_model=VisionResponse)
async def find_element(
    request: FindElementRequest | None = None,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Find a specific UI element on screen."""
    from jarvis.vision.analyzer import VisionAnalyzer

    try:
        analyzer = VisionAnalyzer()
        description = request.description if request and request.description else "main UI element"
        result = await analyzer.find_element(description)
        return VisionResponse(**result.to_dict())
    except Exception as exc:
        logger.error("vision.find_element_failed", error=str(exc))
        return VisionResponse(
            summary=f"Find element failed: {exc}",
            errors_detected=[str(exc)],
            confidence=0.0,
        )


@router.post("/vision/errors", response_model=VisionResponse)
async def check_errors(principal: AuthPrincipal = Depends(get_current_principal)):
    """Capture screen and check for error messages."""
    from jarvis.vision.analyzer import VisionAnalyzer

    try:
        analyzer = VisionAnalyzer()
        result = await analyzer.read_error()
        return VisionResponse(**result.to_dict())
    except Exception as exc:
        logger.error("vision.check_errors_failed", error=str(exc))
        return VisionResponse(
            summary=f"Error check failed: {exc}",
            errors_detected=[str(exc)],
            confidence=0.0,
        )


class TrackObjectRequest(BaseModel):
    description: str = Field(default="target object", description="Object to track")


class CompareScenesRequest(BaseModel):
    image1_b64: str | None = None
    image2_b64: str | None = None


@router.post("/vision/track", response_model=VisionResponse)
async def track_object(
    request: TrackObjectRequest | None = None,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Continuous background visual tracking is disabled without explicit camera/frame opt-in."""
    from fastapi import HTTPException

    desc = request.description if request and request.description else "target object"
    raise HTTPException(
        status_code=501,
        detail=(
            f"Continuous background object tracking for '{desc}' is not enabled. "
            "Covert monitoring is disabled; submit explicit opt-in frames via "
            "/api/multimodal/ingest "
            "or /api/vision/analyze."
        ),
    )


@router.post("/vision/compare", response_model=VisionResponse)
async def compare_scenes(
    request: CompareScenesRequest | None = None,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Compare two base64-encoded images using real pixel-level structural diff."""
    import io

    from fastapi import HTTPException
    from PIL import Image, ImageChops, ImageStat

    if not request or not request.image1_b64 or not request.image2_b64:
        raise HTTPException(
            status_code=400,
            detail="Both image1_b64 and image2_b64 are required for scene comparison.",
        )

    try:
        raw1 = base64.b64decode(request.image1_b64, validate=False)
        raw2 = base64.b64decode(request.image2_b64, validate=False)
        img1 = Image.open(io.BytesIO(raw1)).convert("RGB")
        img2 = Image.open(io.BytesIO(raw2)).convert("RGB")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid image payload: {exc}") from exc

    orig_sizes = {"image1": [img1.width, img1.height], "image2": [img2.width, img2.height]}
    resized = img1.size != img2.size
    if resized:
        img2 = img2.resize(img1.size)

    diff = ImageChops.difference(img1, img2)
    stat = ImageStat.Stat(diff)
    mean_diff = sum(stat.mean) / (len(stat.mean) * 255.0)
    bbox = diff.getbbox()
    diff_pct = round(mean_diff * 100.0, 4)

    elements = [
        {
            "type": "scene_diff",
            "mean_diff_percent": diff_pct,
            "dimensions": orig_sizes,
            "resized_for_comparison": resized,
            "changed_bbox": list(bbox) if bbox else None,
        }
    ]
    summary = f"Real pixel comparison complete: {diff_pct}% mean pixel difference" + (
        f", changed region bbox={list(bbox)}." if bbox else ", images are pixel-identical."
    )
    return VisionResponse(
        summary=summary,
        elements=elements,
        confidence=1.0,
    )
