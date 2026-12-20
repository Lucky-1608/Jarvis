"""
Jarvis OS — Information-Flow Taint Tracking.

Attaches immutable :class:`TaintLabel` tags (``PII``, ``SECRET``,
``USER_PRIVATE``, ``EXTERNAL``) to retrieved and tool-generated data and
enforces :data:`SINK_POLICY` before tainted payloads flow into outbound sinks.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from jarvis.security.redactor import looks_secret, luhn_valid


class TaintLabel(StrEnum):
    """Information-flow taint classifications."""

    PII = "pii"
    SECRET = "secret"
    USER_PRIVATE = "user_private"
    EXTERNAL = "external"


@dataclass(frozen=True)
class TaintSet:
    """Immutable set of taint labels attached to data or a session."""

    labels: frozenset[TaintLabel] = field(default_factory=frozenset)

    def union(self, other: TaintSet) -> TaintSet:
        return TaintSet(labels=self.labels | other.labels)

    def has(self, label: TaintLabel) -> bool:
        return label in self.labels

    def __bool__(self) -> bool:
        return bool(self.labels)

    def to_list(self) -> list[str]:
        return sorted(label.value for label in self.labels)

    @classmethod
    def from_labels(cls, *labels: TaintLabel) -> TaintSet:
        return cls(labels=frozenset(labels))


# Outbound sink policy: forbidden taint labels per tool name.
SINK_POLICY: dict[str, set[TaintLabel]] = {
    # Web search & arbitrary HTTP exfiltration sinks
    "web_search": {TaintLabel.PII, TaintLabel.SECRET},
    "search_web": {TaintLabel.PII, TaintLabel.SECRET},
    "fetch_url": {TaintLabel.PII, TaintLabel.SECRET},
    "http_request": {TaintLabel.PII, TaintLabel.SECRET},
    "v_nexus_api_call": {TaintLabel.PII, TaintLabel.SECRET},
    "n8n_workflows": {TaintLabel.PII, TaintLabel.SECRET},
    # Outbound messaging / channel sends
    "channel_send": {TaintLabel.SECRET},
    "channel_tools": {TaintLabel.SECRET},
    "whatsapp_send_message": {TaintLabel.SECRET},
    "telegram_send_message": {TaintLabel.SECRET},
    "gmail_send_message": {TaintLabel.SECRET},
    "gmail_reply_to_message": {TaintLabel.SECRET},
    "mobile_send_sms": {TaintLabel.SECRET},
    # File writes & publication sinks
    "file_write": {TaintLabel.SECRET},
    "write_file": {TaintLabel.SECRET},
    "PublishMarkdownTool": {TaintLabel.SECRET},
    # Code / shell execution sinks
    "code_interpreter": {TaintLabel.SECRET},
    "run_command": {TaintLabel.SECRET},
    "execute_command": {TaintLabel.SECRET},
    "JupyterExecutionTool": {TaintLabel.SECRET},
}

_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"\b(?:\+1[-.\s]?)?\(?[2-9]\d{2}\)?[-.\s]\d{3}[-.\s]\d{4}\b")
_CARD_RE = re.compile(r"\b(?:\d[ -]?){12,18}\d\b")

_SECRET_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"\b(?:sk|rk|pk|api)[_-][A-Za-z0-9_-]{16,}"),
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr|github_pat)_[A-Za-z0-9_]{20,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\b(?:bearer|token|password|secret|api[_-]?key)\s*[=:]\s*\S{8,}", re.I),
]


def check_taint(tool_name: str, taint: TaintSet) -> str | None:
    """Return a violation description if *taint* violates ``SINK_POLICY`` for *tool_name*."""
    forbidden = SINK_POLICY.get(tool_name)
    if not forbidden or not taint:
        return None
    violations = taint.labels & forbidden
    if not violations:
        return None
    labels_str = ", ".join(sorted(v.value for v in violations))
    return (
        f"Information-flow taint policy blocked '{tool_name}': "
        f"payload carries forbidden taint label(s) [{labels_str}]."
    )


def declassify(taint: TaintSet, remove: TaintLabel, reason: str) -> TaintSet:
    """Return a new :class:`TaintSet` with *remove* stripped (callers should audit *reason*)."""
    _ = reason
    return TaintSet(labels=taint.labels - {remove})


def auto_detect_taint(text: str) -> TaintSet:
    """Auto-detect ``PII`` and ``SECRET`` taint labels in text content."""
    if not text:
        return TaintSet()

    labels: set[TaintLabel] = set()

    if _SSN_RE.search(text) or _EMAIL_RE.search(text) or _PHONE_RE.search(text):
        labels.add(TaintLabel.PII)
    else:
        for match in _CARD_RE.finditer(text):
            digits = re.sub(r"\D", "", match.group(0))
            if 13 <= len(digits) <= 19 and luhn_valid(digits):
                labels.add(TaintLabel.PII)
                break

    if looks_secret(text) or any(p.search(text) for p in _SECRET_PATTERNS):
        labels.add(TaintLabel.SECRET)

    return TaintSet(labels=frozenset(labels))


def detect_args_taint(args: dict[str, Any] | None) -> TaintSet:
    """Scan serialized tool arguments for ``PII`` and ``SECRET`` taint labels."""
    if not args:
        return TaintSet()
    try:
        serialized = json.dumps(args, ensure_ascii=False, default=str)
    except Exception:
        serialized = str(args)
    return auto_detect_taint(serialized)


def propagate_taint(input_taint: TaintSet, output_text: str) -> TaintSet:
    """Union *input_taint* with labels auto-detected in *output_text*."""
    return input_taint.union(auto_detect_taint(output_text))


__all__ = [
    "SINK_POLICY",
    "TaintLabel",
    "TaintSet",
    "auto_detect_taint",
    "check_taint",
    "declassify",
    "detect_args_taint",
    "propagate_taint",
]
