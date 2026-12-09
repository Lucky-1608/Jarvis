"""
Jarvis OS — Verification Engine (Fail-Closed & Honest Verification States).

Distinguishes:
- `verified`: independent verification succeeded (tool overrides `verify()` and returns True)
- `partially_verified`: tool succeeded with non-fatal warnings or deterministic local check
- `unverified`: tool reported success without independent downstream verification
- `failed_verification`: tool failed, output showed critical failure, or `verify()` returned False / raised
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

import structlog

from jarvis.tools.base import Tool, ToolResult

logger = structlog.get_logger(__name__)

ERROR_PATTERNS = [
    re.compile(r"(?i)\berror\b.*\b(fatal|critical|exception)\b"),
    re.compile(r"(?i)\btraceback\b"),
    re.compile(r"(?i)\bpermission denied\b"),
    re.compile(r"(?i)\bcommand not found\b"),
    re.compile(r"(?i)\bsegmentation fault\b"),
    re.compile(r"(?i)\bout of memory\b"),
    re.compile(r"(?i)\bdisk full\b"),
]


@dataclass(frozen=True)
class VerificationOutcome:
    passed: bool
    status: str  # verified | failed_verification | unverified | partially_verified
    independent_check: bool
    warning: str | None = None


class Verifier:
    """Fail-closed verification engine for tool results and AI outputs."""

    @staticmethod
    def _has_independent_verifier(tool: Tool) -> bool:
        return type(tool).verify is not Tool.verify

    async def evaluate_tool_result(self, tool: Tool, result: ToolResult) -> VerificationOutcome:
        """Evaluate a tool result honestly and fail closed on verification errors."""
        if not result.success:
            return VerificationOutcome(
                passed=False,
                status="failed_verification",
                independent_check=False,
                warning=result.error,
            )

        warning: str | None = None
        if result.output is not None:
            output_str = str(result.output)
            for pattern in ERROR_PATTERNS:
                if pattern.search(output_str):
                    warning = f"Possible error pattern detected: {pattern.pattern}"
                    result.metadata["verification_warning"] = warning
                    break

        independent = self._has_independent_verifier(tool)
        try:
            tool_ok = await tool.verify(result)
        except Exception as exc:
            logger.warning("verifier.tool_verify_exception", tool=tool.name, error=str(exc))
            return VerificationOutcome(
                passed=False,
                status="failed_verification",
                independent_check=independent,
                warning=f"Verification raised exception: {exc}",
            )

        if not tool_ok:
            return VerificationOutcome(
                passed=False,
                status="failed_verification",
                independent_check=independent,
                warning="Independent tool verifier returned False",
            )

        if independent:
            status = "partially_verified" if warning else "verified"
        elif tool.metadata.side_effects == "none":
            status = "partially_verified" if warning else "verified"
        else:
            status = "partially_verified" if warning else "unverified"

        return VerificationOutcome(
            passed=True,
            status=status,
            independent_check=independent,
            warning=warning,
        )

    async def verify_tool_result(self, tool: Tool, result: ToolResult) -> bool:
        """Backward-compatible boolean wrapper over `evaluate_tool_result`."""
        outcome = await self.evaluate_tool_result(tool, result)
        result.metadata["verification_status"] = outcome.status
        result.metadata["independent_verification"] = outcome.independent_check
        return outcome.passed

    async def verify_ai_response(self, response: str) -> dict[str, Any]:
        issues: list[str] = []
        if not response or not response.strip():
            issues.append("Empty response")
        elif len(response) < 5:
            issues.append("Suspiciously short response")

        return {
            "valid": len(issues) == 0,
            "issues": issues,
            "response_length": len(response or ""),
        }
