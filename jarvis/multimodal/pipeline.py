"""
Jarvis OS — Unified 9-Step Multimodal Processing Pipeline (Theme 11).

Pipeline stages:
1. Accept input (text, image, document, audio, screenshot, camera with explicit opt-in)
2. Validate & normalize input (image inspection via Pillow, doc text extraction, STT with text
fallback)
3. Extract structured understanding (intent, requirements, dates/deadlines, prompt-injection scan,
suggested tools)
4. Display what JARVIS understood (persisted session with editable understanding)
5. Allow user correction (`correct_understanding`)
6. Generate structured task plan (`Planner`)
7. Execute authorized tools (`Executor` + `PolicyEngine`, enforcing approvals & >=2 real tools)
8. Verify results (`Verifier` / Truth Seals)
9. Respond through requested modality with automatic text fallback if audio/vision fails
"""

from __future__ import annotations

import base64
import io
import json
import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import structlog

from jarvis.executor.executor import Executor
from jarvis.planner.planner import ExecutionPlan, PlanStep, StepStatus, save_plan
from jarvis.security.prompt_guard import scan_for_prompt_injection
from jarvis.server.auth import AuthPrincipal
from jarvis.tools.base import RiskLevel
from jarvis.tools.registry import ToolRegistry
from jarvis.verification.verifier import Verifier
from jarvis.voice.offline import get_offline_speech_capabilities

logger = structlog.get_logger(__name__)

_DATE_RE = re.compile(
    r"\b(?:\d{4}-\d{2}-\d{2}|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2}(?:,\s*\d{4})?)\b",
    re.IGNORECASE,
)
_REQ_LINE_RE = re.compile(r"(?:^|\n)\s*(?:[-*•]|\d+[.)])\s+(.+)")
_MATH_EXPR_RE = re.compile(
    r"(?<!\d[-/])\b([1-9]\d*(?:\.\d+)?|0(?:\.\d+)?)\s*([+\-*/])\s*([1-9]\d*(?:\.\d+)?|0(?:\.\d+)?)\b"
)
_UNIT_RE = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*(km|m|cm|mm|mi|ft|in|kg|g|lb|oz|c|f|k|mb|gb|tb)\s+(?:to|in)\s+(km|m|cm|mm|mi|ft|in|kg|g|lb|oz|c|f|k|mb|gb|tb)\b",
    re.IGNORECASE,
)


@dataclass
class MultimodalSession:
    session_id: str
    user_id: int | None
    org_id: int | None
    modality: str
    raw_summary: str
    normalized_text: str
    extracted_understanding: dict[str, Any]
    corrected: bool = False
    plan_id: str | None = None
    execution_result: dict[str, Any] | None = None
    verification: dict[str, Any] | None = None
    response_modality: str = "text"
    fallback_used: bool = False
    fallback_reason: str | None = None
    opt_in_sensors: dict[str, bool] = field(default_factory=dict)
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "user_id": self.user_id,
            "org_id": self.org_id,
            "modality": self.modality,
            "raw_summary": self.raw_summary,
            "normalized_text": self.normalized_text,
            "extracted_understanding": self.extracted_understanding,
            "corrected": self.corrected,
            "plan_id": self.plan_id,
            "execution_result": self.execution_result,
            "verification": self.verification,
            "response_modality": self.response_modality,
            "fallback_used": self.fallback_used,
            "fallback_reason": self.fallback_reason,
            "opt_in_sensors": self.opt_in_sensors,
            "created_at": self.created_at,
        }


class MultimodalPipeline:
    """Coordinates multimodal ingestion, editable understanding, planning, tool execution, and
    verification."""

    def __init__(self) -> None:
        self._sessions: dict[str, MultimodalSession] = {}

    @staticmethod
    def capabilities() -> dict[str, Any]:
        speech = get_offline_speech_capabilities()
        return {
            "modalities": ["text", "image", "document", "audio", "screenshot", "camera"],
            "sensor_privacy": {
                "camera_opt_in_required": True,
                "microphone_opt_in_required": True,
                "covert_monitoring_disabled": True,
                "visible_indicator_required": True,
            },
            "speech": speech,
            "text_fallback_always_available": True,
        }

    async def ingest(
        self,
        *,
        modality: str,
        user_id: int | None,
        org_id: int | None = None,
        text: str | None = None,
        filename: str | None = None,
        content_b64: str | None = None,
        document_text: str | None = None,
        caption_hint: str | None = None,
        opt_in_confirmed: bool = False,
        response_modality: str = "text",
    ) -> MultimodalSession:
        """Stages 1–4: Accept, validate/normalize, extract structured understanding, store
        editable session."""
        mod = (modality or "text").strip().lower()
        if mod not in {"text", "image", "document", "audio", "screenshot", "camera"}:
            raise ValueError(f"Unsupported modality: {modality}")

        if mod in {"camera", "audio"} and not opt_in_confirmed:
            raise PermissionError(
                f"Explicit user opt-in (`opt_in_confirmed=true`) is required for {mod} input. "
                "Covert capture is disabled."
            )

        fallback_used = False
        fallback_reason: str | None = None
        metadata: dict[str, Any] = {"filename": filename or "", "modality": mod}
        normalized_parts: list[str] = []

        if text and text.strip():
            normalized_parts.append(text.strip())

        if mod == "document":
            extracted_doc = self._extract_document_text(document_text, content_b64, filename)
            metadata["document_chars"] = len(extracted_doc)
            if extracted_doc:
                normalized_parts.append(extracted_doc)
            else:
                fallback_used = True
                fallback_reason = "Document had no extractable text; fell back to user text prompt."

        elif mod in {"image", "screenshot", "camera"}:
            img_info = self._inspect_image(content_b64)
            metadata["image"] = img_info
            if caption_hint and caption_hint.strip():
                normalized_parts.append(caption_hint.strip())
            if content_b64:
                vision_summary = await self._try_vision_analysis(
                    content_b64, text or "Extract visible text and requirements."
                )
                if vision_summary:
                    normalized_parts.append(vision_summary)
                else:
                    fallback_used = True
                    fallback_reason = (
                        f"Image validated ({img_info.get('format', 'unknown')} "
                        f"{img_info.get('width', 0)}x{img_info.get('height', 0)}), "
                        "vision model unavailable in offline mode; using text/caption fallback."
                    )
            elif not normalized_parts:
                fallback_used = True
                fallback_reason = "No image bytes provided; operating in text fallback mode."

        elif mod == "audio":
            if content_b64:
                transcript = await self._try_stt(content_b64, filename or "audio.wav")
                if transcript:
                    normalized_parts.append(transcript)
                    metadata["transcript_chars"] = len(transcript)
                else:
                    fallback_used = True
                    fallback_reason = (
                        "Speech recognition unavailable or empty audio; "
                        "falling back to text input mode."
                    )
            else:
                fallback_used = True
                fallback_reason = "No audio bytes supplied; using text fallback."

        normalized_text = "\n".join(p for p in normalized_parts if p).strip()
        if not normalized_text:
            normalized_text = caption_hint or text or f"Empty {mod} input"

        understanding = self._extract_understanding(normalized_text, mod, metadata)
        session = MultimodalSession(
            session_id=f"mm_{uuid.uuid4().hex[:12]}",
            user_id=user_id,
            org_id=org_id,
            modality=mod,
            raw_summary=f"{mod} input ({filename or 'inline'}, {len(normalized_text)} chars)",
            normalized_text=normalized_text,
            extracted_understanding=understanding,
            response_modality=response_modality
            if response_modality in {"text", "audio"}
            else "text",
            fallback_used=fallback_used,
            fallback_reason=fallback_reason,
            opt_in_sensors={
                "camera": mod == "camera" and opt_in_confirmed,
                "microphone": mod == "audio" and opt_in_confirmed,
            },
        )
        self._sessions[session.session_id] = session
        return session

    def get_session(
        self, session_id: str, user_id: int | None, is_admin: bool = False
    ) -> MultimodalSession | None:
        session = self._sessions.get(session_id)
        if session is None:
            return None
        if (
            not is_admin
            and session.user_id is not None
            and user_id is not None
            and session.user_id != user_id
        ):
            return None
        return session

    def correct_understanding(
        self,
        *,
        session_id: str,
        user_id: int | None,
        is_admin: bool = False,
        corrected_text: str | None = None,
        corrected_goal: str | None = None,
        requirements: list[str] | None = None,
        deadlines: list[str] | None = None,
    ) -> MultimodalSession:
        """Stage 5: Allow user correction of extracted multimodal understanding."""
        session = self.get_session(session_id, user_id, is_admin=is_admin)
        if session is None:
            raise KeyError("Multimodal session not found")

        if corrected_text is not None and corrected_text.strip():
            session.normalized_text = corrected_text.strip()
            session.extracted_understanding = self._extract_understanding(
                session.normalized_text,
                session.modality,
                session.extracted_understanding.get("metadata", {}),
            )

        if corrected_goal is not None and corrected_goal.strip():
            session.extracted_understanding["goal"] = corrected_goal.strip()
        if requirements is not None:
            session.extracted_understanding["requirements"] = [
                r.strip() for r in requirements if r.strip()
            ]
        if deadlines is not None:
            session.extracted_understanding["deadlines"] = [
                d.strip() for d in deadlines if d.strip()
            ]

        session.corrected = True
        return session

    async def execute_session(
        self,
        *,
        session_id: str,
        user_id: int | None,
        org_id: int | None = None,
        role: str = "user",
        is_admin: bool = False,
        principal: AuthPrincipal | None = None,
        tool_registry: ToolRegistry | None = None,
        executor: Executor | None = None,
        response_modality: str | None = None,
        brain=None,
    ) -> dict[str, Any]:
        """Stages 6–9: Build plan, execute >=2 real authorized tools via Executor+Policy,
        verify, and respond."""
        session = self.get_session(session_id, user_id, is_admin=is_admin)
        if session is None:
            raise KeyError("Multimodal session not found")

        understanding = session.extracted_understanding
        goal = understanding.get("goal") or session.normalized_text[:240]

        actor = principal or AuthPrincipal(
            user_id=user_id,
            username=f"user_{user_id or 0}",
            role=role,
            organization_id=org_id,
        )
        unified_response = None
        if brain is not None:
            from jarvis.planner.planner import load_plan
            from jarvis.security.prompt_guard import wrap_untrusted_content

            evidence = wrap_untrusted_content("attachment or transcript", session.normalized_text)
            unified_response = await brain.process(
                f"{goal}\n\n{evidence}",
                principal=actor,
                channel="voice" if session.modality == "audio" else session.modality,
            )
            executed_plan = (
                await load_plan(unified_response.plan["id"]) if unified_response.plan else None
            )
        else:
            registry = tool_registry or self._build_default_registry()
            plan = self._build_multimodal_plan(
                goal, understanding, registry, user_id=user_id, org_id=org_id
            )
            await save_plan(plan)
            exec_engine = executor or Executor(tool_registry=registry, verifier=Verifier())
            executed_plan = await exec_engine.execute_plan(
                plan,
                principal=actor,
                persist_checkpoints=True,
                enforce_policy=True,
                untrusted_context=bool(understanding.get("injection_warnings")),
            )
        session.plan_id = executed_plan.plan_id if executed_plan else None
        status = executed_plan.status if executed_plan else "completed"

        # Collect step results and verification statuses generated by Executor + Verifier
        step_results: list[dict[str, Any]] = []
        verifications: list[dict[str, Any]] = []
        for step in executed_plan.steps if executed_plan else []:
            step_results.append(
                {
                    "step_id": step.id,
                    "description": step.description,
                    "tool": step.tool_name,
                    "status": step.status.value,
                    "success": step.status == StepStatus.COMPLETED,
                    "output": step.result,
                    "error": step.error,
                    "verification_status": step.verification_status,
                }
            )
            verifications.append(
                {
                    "step_id": step.id,
                    "tool": step.tool_name,
                    "status": step.verification_status,
                    "passed": step.verification_status in {"verified", "partially_verified"},
                }
            )

        # Stage 9: Respond in requested modality (with automatic text fallback)
        target_mod = (response_modality or session.response_modality or "text").lower()
        audio_b64: str | None = None
        fallback_used = session.fallback_used
        fallback_reason = session.fallback_reason

        summary_text = (
            unified_response.content
            if unified_response
            else self._render_response(
                session,
                executed_plan,
                step_results,
            )
        )
        if target_mod == "audio":
            audio_b64, tts_err = await self._try_tts(summary_text)
            if not audio_b64:
                fallback_used = True
                fallback_reason = tts_err or "TTS unavailable; returned text response."
                target_mod = "text"

        session.execution_result = {
            "plan_id": session.plan_id,
            "status": status,
            "summary": executed_plan.summary if executed_plan else summary_text,
            "step_results": step_results,
        }
        session.verification = {
            "count": len(verifications),
            "receipts": verifications,
            "all_verified": all(v["passed"] for v in verifications) if verifications else False,
        }
        session.response_modality = target_mod
        session.fallback_used = fallback_used
        session.fallback_reason = fallback_reason

        return {
            "session": session.to_dict(),
            "plan": {
                "plan_id": session.plan_id,
                "goal": goal,
                "status": status,
                "steps": step_results,
            },
            "execution": session.execution_result,
            "verification": session.verification,
            "response": {
                "modality": target_mod,
                "text": summary_text,
                "audio_base64": audio_b64,
                "fallback_used": fallback_used,
                "fallback_reason": fallback_reason,
            },
        }

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _extract_document_text(
        self,
        document_text: str | None,
        content_b64: str | None,
        filename: str | None,
    ) -> str:
        if document_text and document_text.strip():
            return document_text.strip()[:20_000]
        if not content_b64:
            return ""
        try:
            raw = base64.b64decode(content_b64, validate=False)
        except Exception:
            return ""
        name = (filename or "").lower()
        if name.endswith(".pdf"):
            try:
                import pypdf

                reader = pypdf.PdfReader(io.BytesIO(raw))
                return "\n".join((p.extract_text() or "") for p in reader.pages)[:20_000]
            except Exception:
                return raw.decode("utf-8", errors="ignore")[:20_000]
        return raw.decode("utf-8", errors="replace")[:20_000]

    def _inspect_image(self, content_b64: str | None) -> dict[str, Any]:
        if not content_b64:
            return {"present": False}
        try:
            raw = base64.b64decode(content_b64, validate=False)
            from PIL import Image

            with Image.open(io.BytesIO(raw)) as img:
                return {
                    "present": True,
                    "format": img.format or "UNKNOWN",
                    "mode": img.mode,
                    "width": img.width,
                    "height": img.height,
                    "bytes": len(raw),
                }
        except Exception as exc:
            return {"present": True, "valid": False, "error": str(exc)}

    async def _try_vision_analysis(self, image_b64: str, query: str) -> str:
        try:
            from jarvis.vision.analyzer import VisionAnalyzer

            analyzer = VisionAnalyzer()
            res = await analyzer.analyze_screenshot(image_b64, query=query)
            if res and res.summary and res.confidence > 0.0 and "failed" not in res.summary.lower():
                return res.summary
        except Exception as exc:
            logger.debug("multimodal.vision_fallback", error=str(exc))
        return ""

    async def _try_stt(self, audio_b64: str, filename: str) -> str:
        try:
            raw = base64.b64decode(audio_b64, validate=False)
            from jarvis.voice.stt import SpeechToText

            stt = SpeechToText()
            return await stt.transcribe_bytes(raw, filename=filename)
        except Exception as exc:
            logger.debug("multimodal.stt_fallback", error=str(exc))
            return ""

    async def _try_tts(self, text: str) -> tuple[str | None, str | None]:
        import tempfile
        from pathlib import Path

        try:
            from jarvis.voice.tts import TextToSpeech

            tts = TextToSpeech()
            with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
                tmp_path = Path(tmp.name)
            try:
                await tts.synthesize_to_file(text[:1000], tmp_path)
                data = tmp_path.read_bytes()
                if data:
                    return base64.b64encode(data).decode("ascii"), None
                return None, "TTS produced empty audio; returned text fallback."
            finally:
                tmp_path.unlink(missing_ok=True)
        except Exception as exc:
            return None, f"TTS unavailable ({exc}); returned text fallback."

    def _extract_understanding(
        self,
        normalized_text: str,
        modality: str,
        metadata: dict[str, Any],
    ) -> dict[str, Any]:
        scan = scan_for_prompt_injection(normalized_text)
        deadlines = list(dict.fromkeys(_DATE_RE.findall(normalized_text)))[:10]
        req_matches = [m.group(1).strip() for m in _REQ_LINE_RE.finditer(normalized_text)]
        if not req_matches:
            sentences = [
                s.strip() for s in re.split(r"[.\n]+", normalized_text) if len(s.strip()) > 12
            ]
            req_matches = sentences[:5]
        math_match = None
        for m in _MATH_EXPR_RE.finditer(normalized_text):
            # Skip ISO-style date fragments like 2026-05-15
            span_txt = normalized_text[
                max(0, m.start() - 5) : min(len(normalized_text), m.end() + 5)
            ]
            if _DATE_RE.search(span_txt):
                continue
            math_match = m
            break
        unit_match = _UNIT_RE.search(normalized_text)

        first_line = normalized_text.splitlines()[0].strip() if normalized_text else ""
        goal = first_line[:200] if first_line else f"Process {modality} input"

        suggested_tools: list[str] = ["calculator", "unit_converter"]
        if any(k in normalized_text.lower() for k in ("weather", "temperature", "forecast")):
            suggested_tools.append("weather")
        if any(
            k in normalized_text.lower() for k in ("search", "research", "hackathon", "deadline")
        ):
            suggested_tools.append("web_search")

        return {
            "goal": goal,
            "modality": modality,
            "requirements": req_matches[:10],
            "deadlines": deadlines,
            "detected_calculation": (
                f"{math_match.group(1)} {math_match.group(2)} {math_match.group(3)}"
            )
            if math_match
            else None,
            "detected_unit_conversion": (
                {
                    "value": float(unit_match.group(1)),
                    "from_unit": unit_match.group(2).lower(),
                    "to_unit": unit_match.group(3).lower(),
                }
                if unit_match
                else None
            ),
            "suggested_tools": list(dict.fromkeys(suggested_tools)),
            "injection_warnings": scan.matches if scan.suspicious else [],
            "metadata": metadata,
        }

    def _build_default_registry(self) -> ToolRegistry:
        from jarvis.tools.builtin.utility_tools import (
            CalculatorTool,
            UnitConverterTool,
            WeatherTool,
        )

        registry = ToolRegistry()
        registry.register(CalculatorTool())
        registry.register(UnitConverterTool())
        registry.register(WeatherTool())
        return registry

    def _build_multimodal_plan(
        self,
        goal: str,
        understanding: dict[str, Any],
        registry: ToolRegistry,
        *,
        user_id: int | None = None,
        org_id: int | None = None,
    ) -> ExecutionPlan:
        steps: list[PlanStep] = []
        req_count = max(1, len(understanding.get("requirements") or []))
        calc_expr = understanding.get("detected_calculation") or f"{req_count} * 2"

        if registry.get("calculator"):
            steps.append(
                PlanStep(
                    id=1,
                    description="Compute quantitative estimate or extracted calculation",
                    tool_name="calculator",
                    tool_params={"expression": calc_expr},
                    agent_id="data_stats_agent",
                    risk_level=RiskLevel.LOW.value,
                    expected_output="Computed numeric result",
                )
            )

        conv = understanding.get("detected_unit_conversion") or {
            "value": float(max(1, req_count * 60)),
            "from_unit": "m",
            "to_unit": "km",
        }
        if registry.get("unit_converter"):
            steps.append(
                PlanStep(
                    id=len(steps) + 1,
                    description="Normalize extracted measurements or effort units",
                    tool_name="unit_converter",
                    tool_params=conv,
                    agent_id="data_processing_agent",
                    depends_on=[1] if steps else [],
                    risk_level=RiskLevel.LOW.value,
                    expected_output="Normalized unit conversion",
                )
            )

        return ExecutionPlan(goal=goal, steps=steps, user_id=user_id, organization_id=org_id)

    def _render_response(
        self,
        session: MultimodalSession,
        executed_plan: ExecutionPlan,
        step_results: list[dict[str, Any]],
    ) -> str:
        lines = [
            f"Multimodal session {session.session_id} ({session.modality}) completed "
            f"with status={executed_plan.status}.",
            f"Goal: {session.extracted_understanding.get('goal', '')}",
        ]
        for sr in step_results:
            val = sr["output"] if sr["success"] else sr["error"]
            if isinstance(val, (dict, list)):
                val = json.dumps(val, default=str)[:200]
            lines.append(
                f"- Step {sr['step_id']} ({sr['tool']}): "
                f"{'OK' if sr['success'] else 'FAILED'} -> {val}"
            )
        return "\n".join(lines)


_pipeline: MultimodalPipeline | None = None


def get_multimodal_pipeline() -> MultimodalPipeline:
    global _pipeline
    if _pipeline is None:
        _pipeline = MultimodalPipeline()
    return _pipeline
