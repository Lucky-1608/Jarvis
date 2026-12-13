"""
Jarvis OS — Vision API Routes.

POST /api/vision/analyze     — Upload image for analysis
POST /api/vision/screenshot  — Capture and analyze screen
POST /api/vision/find        — Find a UI element on screen
POST /api/vision/errors      — Check screen for errors
"""

from __future__ import annotations

import asyncio
import base64

import structlog
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, Field, StrictBool

from jarvis.server.auth import AuthPrincipal, get_current_principal, workspace_owner
from jarvis.server.routes.desktop import ScreenCaptureRequest, capture_authorized

logger = structlog.get_logger(__name__)

router = APIRouter()


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------
class VisionApproval(BaseModel):
    approval_id: str | None = Field(default=None, max_length=128)


class AnalyzeRequest(VisionApproval):
    query: str = Field(
        "Describe what's in this image.",
        max_length=2_000,
        description="Question about the image",
    )


class AnalyzeImageRequest(BaseModel):
    query: str = Field("Describe what's in this image.", max_length=2_000)
    image_b64: str = Field(..., description="Base64 encoded image")


class FindElementRequest(VisionApproval):
    description: str = Field(
        "primary action button",
        max_length=2_000,
        description="Description of the UI element to find",
    )


class VisionResponse(BaseModel):
    provider: str = ""
    model: str = ""
    image_b64: str | None = None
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

            if not result.provider:
                raise HTTPException(502, "Vision provider unavailable")
            return VisionResponse(**result.to_dict(), provider=result.provider, model=result.model)
        except HTTPException:
            raise
        except Exception as exc:
            logger.error("vision.analyze_failed", error_type=type(exc).__name__)
            raise HTTPException(502, "Image analysis failed") from exc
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

            if not result.provider:
                raise HTTPException(502, "Vision provider unavailable")
            return VisionResponse(**result.to_dict(), provider=result.provider, model=result.model)
        except HTTPException:
            raise
        except Exception as exc:
            logger.error("vision.analyze_failed", error_type=type(exc).__name__)
            raise HTTPException(502, "Image analysis failed") from exc


async def _screen(
    request: Request, principal: AuthPrincipal, query: str, approval_id: str | None
) -> dict:
    from jarvis.config.settings import get_settings
    from jarvis.vision.analyzer import VisionAnalyzer

    settings = get_settings()
    analysis = {
        "operation": request.url.path,
        "query": query,
        "provider": settings.effective_vision_provider,
        "model": settings.effective_vision_model or "",
    }
    capture = await capture_authorized(
        request, ScreenCaptureRequest(approval_id=approval_id), principal, analysis=analysis
    )
    if capture.get("status") == "awaiting_approval":
        return capture
    # Explicit provider selection prevents an approved frame from silently changing recipient.
    analyzer = VisionAnalyzer(provider=analysis["provider"], model=analysis["model"] or None)
    result = await analyzer.analyze_screenshot(capture["image_b64"], query=query)
    if not result.provider:
        raise HTTPException(502, "Configured vision provider did not return an analysis")
    return VisionResponse(
        **result.to_dict(),
        provider=result.provider,
        model=result.model,
        image_b64=capture["image_b64"],
    ).model_dump()


@router.post("/vision/screenshot", dependencies=[Depends(workspace_owner)])
async def analyze_screen(
    request: Request,
    body: AnalyzeRequest | None = None,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    item = body or AnalyzeRequest()
    return await _screen(request, principal, item.query, item.approval_id)


@router.get("/vision/uia-inspect", dependencies=[Depends(workspace_owner)])
async def vision_uia_inspect(
    hwnd: int = Query(default=0, ge=0, le=2**63 - 1),
    principal: AuthPrincipal = Depends(get_current_principal),
):
    from jarvis.vision.analyzer import VisionAnalyzer

    return await VisionAnalyzer().inspect_uia_and_ocr(hwnd=hwnd)


@router.post("/vision/find", dependencies=[Depends(workspace_owner)])
async def find_element(
    request: Request,
    body: FindElementRequest | None = None,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    item = body or FindElementRequest()
    return await _screen(
        request, principal, f"Locate this element on screen: {item.description}", item.approval_id
    )


@router.post("/vision/errors", dependencies=[Depends(workspace_owner)])
async def check_errors(
    request: Request,
    body: VisionApproval | None = None,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    return await _screen(
        request,
        principal,
        "Describe visible errors and suggest fixes.",
        body.approval_id if body else None,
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


class FaceComparisonRequest(BaseModel):
    image1_b64: str = Field(min_length=1, max_length=4194304)
    image2_b64: str = Field(min_length=1, max_length=4194304)
    consent: StrictBool


@router.post("/vision/face-comparison", dependencies=[Depends(workspace_owner)])
async def face_comparison(body: FaceComparisonRequest, request: Request):
    """One expressly consented comparison. No names, gallery, authentication or updates."""
    from jarvis.vision.local_compare import compare_faces

    if not request.client or request.client.host not in {"127.0.0.1", "::1"}:
        raise HTTPException(403, "Use a local session for face comparison")
    if not body.consent:
        raise HTTPException(403, "Explicit consent is required for this comparison")
    try:
        async with asyncio.timeout(20):
            score = await asyncio.to_thread(
                compare_faces, body.image1_b64, body.image2_b64, consent=body.consent
            )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except BlockingIOError as exc:
        raise HTTPException(429, "A comparison is already active") from exc
    except TimeoutError as exc:
        raise HTTPException(504, "Face comparison timed out") from exc
    except Exception as exc:
        logger.warning("vision.face_unavailable", error_type=type(exc).__name__)
        raise HTTPException(503, "Check the face extra and both local ONNX models") from exc
    return {"cosine_similarity": score, "backend": "YuNet/SFace", "retained": False}


@router.post("/vision/compare", response_model=VisionResponse)
def compare_scenes(
    request: CompareScenesRequest | None = None,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Compare two base64-encoded images using real pixel-level structural diff."""
    from PIL import ImageChops, ImageStat

    from jarvis.vision.local_compare import decode_image

    if not request or not request.image1_b64 or not request.image2_b64:
        raise HTTPException(400, "Both image1_b64 and image2_b64 are required")
    try:
        img1 = decode_image(request.image1_b64)
        img2 = decode_image(request.image2_b64)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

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
