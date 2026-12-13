"""
Jarvis OS — Vision Analyzer.

Sends screenshots/images to a Vision-Language Model for analysis.

Spec Volume 6 Pipeline:
  Screenshot → Image preprocessing → VL Model → Structured JSON →
  Planner → Executor → Verification

Spec Volume 6 Output Contract:
  Returns: summary, detected elements, coordinates (if available),
  recommended actions, confidence
"""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass, field
from typing import Any

import structlog

from jarvis.config.settings import get_settings
from jarvis.events.bus import Event, EventTypes, get_event_bus
from jarvis.providers.base import Message
from jarvis.router.ai_router import AIRouter

logger = structlog.get_logger(__name__)

# System prompt for vision analysis
VISION_SYSTEM_PROMPT = (
    "You are the Vision Engine of Jarvis OS.\n"
    "You analyze screenshots and images to understand what's on screen.\n"
    "\n"
    "## Your Capabilities\n"
    "- Read text, dialogs, and error messages\n"
    "- Detect buttons, menus, and UI elements\n"
    "- Analyze page layouts and application state\n"
    "- Understand error states and suggest fixes\n"
    "- Extract tabular data\n"
    "- Identify application names and windows\n"
    "\n"
    "## Response Format\n"
    "Always respond with valid JSON:\n"
    "```json\n"
    "{\n"
    '  "summary": "Extremely detailed description of everything visible. '
    "You MUST transcribe visible code, terminal output, and text verbatim "
    'if an editor or console is open.",\n'
    '  "elements": [\n'
    "    {\n"
    '      "type": '
    '"button|text|input|menu|dialog|error|image|table|code|other",\n'
    '      "content": "The exact text or description of the element",\n'
    '      "location": '
    '"top-left|top-center|top-right|center|bottom-left|bottom-center|bott'
    'om-right",\n'
    '      "coordinates": {"x": 0, "y": 0, "width": 0, "height": 0}\n'
    "    }\n"
    "  ],\n"
    '  "application": "Name of the visible application (if identifiable)",\n'
    '  "errors_detected": ["List of any error messages or issues seen '
    'verbatim"],\n'
    '  "recommended_actions": ["Suggested next steps based on what\'s '
    'visible"],\n'
    '  "confidence": 0.95\n'
    "}\n"
    "```\n"
    "\n"
    "If you cannot analyze the image, set confidence to 0 and explain in "
    "summary. Never apologize or say you cannot see the code if it is "
    "clearly visible."
)


@dataclass
class VisionResult:
    """Structured result from vision analysis."""

    summary: str = ""
    elements: list[dict[str, Any]] = field(default_factory=list)
    application: str = ""
    errors_detected: list[str] = field(default_factory=list)
    recommended_actions: list[str] = field(default_factory=list)
    confidence: float = 0.0
    raw_response: str = ""
    provider: str = ""
    model: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "summary": self.summary,
            "elements": self.elements,
            "application": self.application,
            "errors_detected": self.errors_detected,
            "recommended_actions": self.recommended_actions,
            "confidence": self.confidence,
        }


class VisionAnalyzer:
    """
    Analyzes images/screenshots using a Vision-Language Model.

    Sends base64-encoded images to the AI provider's vision endpoint
    and parses structured JSON responses.
    """

    def __init__(
        self,
        router: AIRouter | None = None,
        model: str | None = None,
        provider: str | None = None,
    ) -> None:
        self._router = router
        self._bus = get_event_bus()
        settings = get_settings()
        self._explicit_provider = provider is not None or settings.vision_provider_explicit
        self._provider = provider or settings.effective_vision_provider
        self._model = model or settings.effective_vision_model
        raw_vision_provider = getattr(settings, "vision_provider", "ollama_cloud").strip()
        self._fallback_provider = (
            "ollama_cloud"
            if raw_vision_provider.lower() in ("", "auto", "ollama_gateway")
            else raw_vision_provider
        )
        self._fallback_model = (
            getattr(settings, "vision_model", "gemma4:cloud").strip() or "gemma4:cloud"
        )

    async def inspect_uia_and_ocr(
        self,
        *,
        hwnd: int = 0,
        image_b64: str | None = None,
    ) -> dict[str, Any]:
        """Deterministic accessibility-tree (UIA) + optional local OCR inspection before Vision
        LLM."""
        import asyncio

        from jarvis.automation.desktop.native_engine import native_desktop_engine

        uia_data: dict[str, Any] = {
            "available": False,
            "foreground": {},
            "focused": {},
            "elements": [],
        }
        if native_desktop_engine.is_available:
            try:
                fg = await asyncio.to_thread(native_desktop_engine.get_foreground_info)
                focused = await asyncio.to_thread(native_desktop_engine.get_focused_element)
                elems = await asyncio.to_thread(native_desktop_engine.inspect_uia_tree, hwnd, 3)
                uia_data = {
                    "available": True,
                    "foreground": fg,
                    "focused": focused,
                    "elements": elems,
                }
            except Exception as exc:
                uia_data["error"] = str(exc)

        ocr_text = ""
        ocr_backend = None
        if image_b64:
            try:
                import importlib.util

                if importlib.util.find_spec("pytesseract") is not None:
                    import io

                    import pytesseract
                    from PIL import Image

                    raw = base64.b64decode(image_b64)
                    img = Image.open(io.BytesIO(raw))
                    ocr_text = await asyncio.to_thread(pytesseract.image_to_string, img)
                    ocr_backend = "pytesseract"
            except Exception:
                pass

        return {
            "uia": uia_data,
            "ocr_text": ocr_text.strip(),
            "ocr_backend": ocr_backend,
            "vision_llm_avoided": bool(uia_data.get("available") and uia_data.get("elements")),
        }

    def _ensure_router(self) -> AIRouter:
        if self._router is None:
            self._router = AIRouter()
        return self._router

    async def analyze_screenshot(
        self,
        image_base64: str,
        query: str = "Analyze this screenshot and describe what you see.",
        detail: str = "high",
    ) -> VisionResult:
        """
        Analyze a screenshot image.

        Args:
            image_base64: Base64-encoded PNG/JPEG image
            query: Specific question about the image
            detail: "low", "high", or "auto" for image analysis detail
        """
        router = self._ensure_router()

        await self._bus.publish(
            Event(
                type=EventTypes.VISION_STARTED,
                data={"provider": self._provider},
                source="vision_analyzer",
            )
        )

        # Build the vision message with image
        messages = [
            Message(role="system", content=VISION_SYSTEM_PROMPT),
            Message(
                role="user",
                content=[
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/png;base64,{image_base64}"},
                    },
                    {
                        "type": "text",
                        "text": query,
                    },
                ],
            ),
        ]

        try:
            try:
                response = await router.chat(
                    messages,
                    temperature=0.2,
                    max_tokens=2048,
                    provider=self._provider,
                    model=self._model,
                    response_format={"type": "json_object"},
                )
            except Exception as primary_exc:
                if (
                    not self._explicit_provider
                    and self._provider == "ollama_gateway"
                    and self._fallback_provider
                    and self._fallback_provider != "ollama_gateway"
                ):
                    logger.warning(
                        "vision.gateway_fallback",
                        fallback_provider=self._fallback_provider,
                        error_type=type(primary_exc).__name__,
                    )
                    response = await router.chat(
                        messages,
                        temperature=0.2,
                        max_tokens=2048,
                        provider=self._fallback_provider,
                        model=self._fallback_model,
                        response_format={"type": "json_object"},
                    )
                else:
                    raise

            result = self._parse_vision_response(response.content)
            result.raw_response = response.content
            result.provider = response.provider
            result.model = response.model

        except Exception as exc:
            logger.error("vision.analysis_failed", error_type=type(exc).__name__)
            result = VisionResult(
                summary="Vision analysis failed",
                confidence=0.0,
                raw_response="",
            )

        await self._bus.publish(
            Event(
                type=EventTypes.VISION_COMPLETED,
                data={
                    "provider": result.provider,
                    "elements_count": len(result.elements),
                    "confidence": result.confidence,
                },
                source="vision_analyzer",
            )
        )

        logger.info(
            "vision.analyzed",
            provider=result.provider,
            elements=len(result.elements),
            confidence=result.confidence,
        )

        return result

    async def analyze_file(
        self,
        filepath: str,
        query: str = "Analyze this image and describe what you see.",
    ) -> VisionResult:
        """Analyze an image file."""
        from pathlib import Path

        path = Path(filepath)
        if not path.exists():
            return VisionResult(summary=f"File not found: {filepath}", confidence=0.0)

        with open(path, "rb") as f:
            image_bytes = f.read()

        image_b64 = base64.b64encode(image_bytes).decode("utf-8")
        return await self.analyze_screenshot(image_b64, query=query)

    async def read_screen(
        self,
        target: str = "pc",
        query: str = (
            "What application is open? What's happening on screen? Describe all visible elements."
        ),
    ) -> VisionResult:
        """Capture and analyze the current screen."""
        normalized_target = "mobile" if target in ("phone", "mobile", "android") else "pc"
        from jarvis.vision.screenshot import ScreenCapture

        try:
            capture = await ScreenCapture.capture_full_screen(target_device=normalized_target)
            return await self.analyze_screenshot(
                capture["base64"],
                query=query,
            )
        except Exception:
            # If visual screenshot failed on mobile, fall back to accessibility UI elements dump
            if normalized_target == "mobile":
                try:
                    from jarvis.server.companion_manager import companion_manager

                    if companion_manager.has_companions():
                        ui_res = await companion_manager.send_command_and_wait(
                            action="read_screen",
                            params={},
                            target_device="mobile",
                            timeout=10,
                        )
                        elements_dump = ui_res.get("output", "[]")
                        return VisionResult(
                            summary=(
                                "Mobile screen elements read via AccessibilityService: "
                                f"{elements_dump[:200]}..."
                            ),
                            elements=[elements_dump],
                            application="Mobile Device",
                            confidence=0.8,
                        )
                except Exception as inner_exc:
                    logger.warning("mobile.ui_dump_fallback_failed", error=str(inner_exc))
            raise

    async def find_element(self, description: str) -> VisionResult:
        """Find a specific UI element on screen."""
        from jarvis.vision.screenshot import ScreenCapture

        capture = await ScreenCapture.capture_full_screen()
        return await self.analyze_screenshot(
            capture["base64"],
            query=(
                f"Find this element on screen: '{description}'. Return its location and how "
                "to interact with it."
            ),
        )

    async def read_error(self) -> VisionResult:
        """Capture screen and look for error messages."""
        from jarvis.vision.screenshot import ScreenCapture

        capture = await ScreenCapture.capture_full_screen()
        return await self.analyze_screenshot(
            capture["base64"],
            query=(
                "Look for any error messages, warnings, or problems on screen. Describe "
                "them and suggest fixes."
            ),
        )

    def _parse_vision_response(self, content: str) -> VisionResult:
        """Parse the LLM's JSON response into a VisionResult."""
        content = content.strip()

        # Try to extract JSON from markdown blocks or braces if direct load fails
        import re

        json_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", content, re.DOTALL)
        brace_match = re.search(r"(\{.*\})", content, re.DOTALL)

        json_str = content
        if json_match:
            json_str = json_match.group(1)
        elif brace_match:
            json_str = brace_match.group(1)

        try:
            data = json.loads(json_str)
            return VisionResult(
                summary=data.get("summary", ""),
                elements=data.get("elements", []),
                application=data.get("application", ""),
                errors_detected=data.get("errors_detected", []),
                recommended_actions=data.get("recommended_actions", []),
                confidence=data.get("confidence", 0.0),
            )
        except (json.JSONDecodeError, KeyError) as exc:
            logger.warning("vision.parse_error", error=str(exc))
            return VisionResult(
                summary=content,  # Return the full original content as fallback
                confidence=0.3,
            )
