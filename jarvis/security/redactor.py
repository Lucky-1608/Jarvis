"""
Jarvis OS — Outbound Secret, PII, OTP & Payment Card Redactor.

Scrubs sensitive material before tool outputs reach cloud LLMs or audit/action
logs:
- PEM private keys
- Cloud/API tokens (``sk-``, ``rk-``, ``pk-``, ``nvapi-``, ``ghp_``, ``AKIA``,
  ``AIza``, Slack ``xox*``, Telegram bot tokens, JWTs)
- Labelled passwords, PINs, CVVs, API keys, and tokens
- One-time passcodes (OTP) and verification codes
- Luhn-validated credit/debit card numbers (leaving non-Luhn IDs intact)
- Exact values of Jarvis's own secret environment variables
"""

from __future__ import annotations

import os
import re
from typing import Any

HIDDEN = "[REDACTED]"

_PATTERNS: list[re.Pattern[str]] = [
    re.compile(
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(-----END [A-Z ]*PRIVATE KEY-----|$)",
        re.S,
    ),
    re.compile(r"\b(?:sk|rk|pk)-[A-Za-z0-9_-]{16,}"),
    re.compile(r"\bnvapi-[A-Za-z0-9_-]{20,}"),
    re.compile(r"\brm-[A-Za-z0-9_-]{16,}"),
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr|github_pat)_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    re.compile(r"\bxox[abpr]-[A-Za-z0-9-]{10,}"),
    re.compile(r"\b\d{8,10}:AA[A-Za-z0-9_-]{30,}"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
]

_LABELLED_RE = re.compile(
    r"(?i)\b(password|passcode|passwd|pwd|pin|cvv|cvc|secret|api[ _-]?key|"
    r"access[ _-]?token|auth[ _-]?token)(\s*(?:is|:|=|-)\s*)(\S+)"
)

_OTP_RE = re.compile(
    r"(?i)\b(otp|one[- ]time|verification|security|login|sign[- ]?in|auth\w*|confirmation)\b"
    r"([^.\n\d]{0,40}?)\b(\d{4,8})\b"
)

_CARD_RE = re.compile(r"\b(?:\d[ -]?){12,18}\d\b")

_ENV_SECRET_MARKERS = ("KEY", "TOKEN", "PASSWORD", "SECRET", "_ICS")


def luhn_valid(digits: str) -> bool:
    """Return True iff *digits* satisfies the Luhn checksum."""
    if not digits.isdigit():
        return False
    total = 0
    alt = False
    for ch in reversed(digits):
        d = int(ch)
        if alt:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
        alt = not alt
    return total % 10 == 0


def _env_secret_values() -> list[str]:
    values = {
        val
        for key, val in os.environ.items()
        if any(marker in key.upper() for marker in _ENV_SECRET_MARKERS)
        and len(val.strip()) >= 8
    }
    return sorted(values, key=len, reverse=True)


def redact(text: str, *, replacement: str = HIDDEN) -> str:
    """Scrub secrets, OTPs, labelled credentials, Luhn cards, and env secrets from *text*."""
    if not text:
        return text

    out = text
    for secret_val in _env_secret_values():
        if secret_val in out:
            out = out.replace(secret_val, replacement)

    for pattern in _PATTERNS:
        out = pattern.sub(replacement, out)

    out = _LABELLED_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}{replacement}", out)
    out = _OTP_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}{replacement}", out)

    def _replace_card(match: re.Match[str]) -> str:
        digits = re.sub(r"\D", "", match.group(0))
        if 13 <= len(digits) <= 19 and luhn_valid(digits):
            return replacement
        return match.group(0)

    return _CARD_RE.sub(_replace_card, out)


def redact_value(obj: Any, *, _depth: int = 0) -> Any:
    """Recursively apply :func:`redact` across dicts, lists, tuples, and strings."""
    if _depth > 8:
        return "[TRUNCATED]"
    if isinstance(obj, str):
        return redact(obj)
    if isinstance(obj, dict):
        return {k: redact_value(v, _depth=_depth + 1) for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact_value(item, _depth=_depth + 1) for item in obj[:200]]
    if isinstance(obj, tuple):
        return tuple(redact_value(item, _depth=_depth + 1) for item in obj[:200])
    return obj


def looks_secret(text: str) -> bool:
    """Return True if *text* contains any secret/OTP/card pattern scrubbed by :func:`redact`."""
    return bool(text) and redact(text) != text


__all__ = [
    "HIDDEN",
    "looks_secret",
    "luhn_valid",
    "redact",
    "redact_value",
]
