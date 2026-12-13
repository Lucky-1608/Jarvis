"""
Jarvis OS — Abstract AI Provider Interface & Resilience Primitives.

Provides:
- Standard Message, ChatResponse, StreamChunk, ProviderHealth, ProviderCapabilities contracts
- Secret redaction shared by all providers
- Exponential backoff with jitter
- CircuitBreaker (closed -> open -> half_open)
- SlidingWindowRateLimiter (enforces configurable RPM ceilings such as 40 RPM)
- AIProvider ABC with optional embeddings and safe rate-limit cooldown handling
"""

from __future__ import annotations

import asyncio
import datetime
import email.utils
import json
import random
import re
import time
from abc import ABC, abstractmethod
from collections import deque
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

_BEARER_RE = re.compile(r"(Bearer\s+)([^\s\"',;]+)", re.IGNORECASE)
_QUERY_KEY_RE = re.compile(r"([?&](?:key|api_key|token)=)([^&\s]+)", re.IGNORECASE)


def redact_secrets(text: str, secret: str | None = None) -> str:
    """Redact credentials, bearer tokens, and secret query parameters from text."""
    cleaned = str(text or "")
    if secret and len(secret) >= 4:
        cleaned = cleaned.replace(secret, "[REDACTED]")
    cleaned = _BEARER_RE.sub(r"\1[REDACTED]", cleaned)
    cleaned = _QUERY_KEY_RE.sub(r"\1[REDACTED]", cleaned)
    return cleaned


def backoff_delay(attempt: int, *, base: float = 0.4, cap: float = 8.0) -> float:
    """Compute bounded exponential backoff with full jitter."""
    ceiling = min(cap, base * (2 ** max(0, attempt - 1)))
    return round(random.uniform(ceiling * 0.5, ceiling), 3)


@dataclass
class ProviderCapabilities:
    """Declared model-provider capabilities for capability-aware routing."""

    chat: bool = True
    reasoning: bool = True
    coding: bool = True
    fast: bool = False
    tools: bool = True
    json_mode: bool = True
    streaming: bool = True
    vision: bool = False
    embeddings: bool = False
    local: bool = False
    max_concurrency: int = 4
    rpm_limit: int = 40


class CircuitBreaker:
    """Simple per-provider circuit breaker preventing repeated calls to unavailable endpoints."""

    def __init__(self, failure_threshold: int = 3, recovery_timeout_s: float = 30.0) -> None:
        self.failure_threshold = max(1, failure_threshold)
        self.recovery_timeout_s = max(1.0, recovery_timeout_s)
        self._consecutive_failures = 0
        self._opened_at: float = 0.0
        self._state: str = "closed"  # closed | open | half_open

    @property
    def state(self) -> str:
        if (
            self._state == "open"
            and (time.monotonic() - self._opened_at) >= self.recovery_timeout_s
        ):
            return "half_open"
        return self._state

    def allow_request(self) -> bool:
        current = self.state
        return current in ("closed", "half_open")

    def record_success(self) -> None:
        self._consecutive_failures = 0
        self._opened_at = 0.0
        self._state = "closed"

    def record_failure(self) -> None:
        self._consecutive_failures += 1
        if self._consecutive_failures >= self.failure_threshold:
            self._state = "open"
            self._opened_at = time.monotonic()

    def reset(self) -> None:
        self.record_success()

    def snapshot(self) -> dict[str, Any]:
        remaining = 0.0
        if self._state == "open":
            remaining = max(0.0, self.recovery_timeout_s - (time.monotonic() - self._opened_at))
        return {
            "state": self.state,
            "consecutive_failures": self._consecutive_failures,
            "recovery_remaining_s": round(remaining, 1),
        }


class SlidingWindowRateLimiter:
    """Enforces a configurable requests-per-minute (RPM) cap (e.g., 40 RPM) cleanly."""

    def __init__(self, max_rpm: int = 40, window_s: float = 60.0) -> None:
        self.max_rpm = max(1, max_rpm)
        self.window_s = window_s
        self._timestamps: deque[float] = deque()
        self._lock = asyncio.Lock()

    def _prune(self, now: float) -> None:
        cutoff = now - self.window_s
        while self._timestamps and self._timestamps[0] <= cutoff:
            self._timestamps.popleft()

    def remaining(self) -> int:
        self._prune(time.monotonic())
        return max(0, self.max_rpm - len(self._timestamps))

    async def acquire(self, *, wait: bool = True, max_wait_s: float = 5.0) -> bool:
        """Reserve one request slot within the RPM window, optionally waiting briefly."""
        async with self._lock:
            now = time.monotonic()
            self._prune(now)
            if len(self._timestamps) < self.max_rpm:
                self._timestamps.append(now)
                return True
            if not wait:
                return False
            wait_s = (self._timestamps[0] + self.window_s) - now
            if wait_s > max_wait_s:
                return False
        await asyncio.sleep(max(0.01, wait_s))
        async with self._lock:
            now = time.monotonic()
            self._prune(now)
            if len(self._timestamps) < self.max_rpm:
                self._timestamps.append(now)
                return True
            return False


@dataclass
class Message:
    """A single message in a conversation."""

    role: str  # "system" | "user" | "assistant" | "tool"
    content: str | list[dict[str, Any]]
    name: str | None = None
    tool_calls: list[dict[str, Any]] | None = None
    tool_call_id: str | None = None
    # Exact rendered suffix followed by any smaller alternatives, in preference order.
    optional_context: tuple[str, ...] = ()


class ContextWindowError(ConnectionError):
    """Required input and reserved output cannot fit the context window."""


class BudgetExceededError(RuntimeError):
    """Configured daily request cost or token budget ceiling has been reached."""


@dataclass
class ChatResponse:
    """Standardised response from any AI provider."""

    content: str
    model: str
    provider: str
    usage: dict[str, int] = field(default_factory=dict)
    finish_reason: str = "stop"
    latency_ms: float = 0.0
    tool_calls: list[dict[str, Any]] | None = None
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class StreamChunk:
    """A single event from a streaming response.

    ``type`` distinguishes payloads so consumers can render text, dispatch
    tool calls, observe completion metadata, report errors and react to
    cancellation. The legacy ``content``/``done`` fields remain valid.
    """

    content: str = ""
    done: bool = False
    model: str = ""
    provider: str = ""
    plan: dict[str, Any] | None = None
    type: str = "text"  # text | tool_call | done | error | cancelled
    tool_calls: list[dict[str, Any]] | None = None
    usage: dict[str, int] = field(default_factory=dict)
    finish_reason: str = ""
    error: str = ""


class RequestCancelledError(RuntimeError):
    """Raised when a caller cancels an in-flight model request."""


class ProviderStreamError(ConnectionError):
    """Upstream reported an error inside a streaming response."""


class StructuredOutputError(ValueError):
    """Model output did not satisfy the requested structured contract."""

    def __init__(self, message: str, *, errors: list[str] | None = None) -> None:
        super().__init__(message)
        self.errors = errors or []


@dataclass
class ProviderHealth:
    """Health status of a provider."""

    name: str
    available: bool
    latency_ms: float = 0.0
    error: str | None = None
    model: str = ""
    cooldown_remaining: int = 0


def parse_cooldown_duration(
    response: Any | None = None,
    error_str: str = "",
    default: int = 60,
) -> int:
    """Extract cooldown duration (seconds) from HTTP headers or error payloads."""
    if response is not None:
        headers = getattr(response, "headers", {})
        retry_after = headers.get("retry-after") or headers.get("Retry-After")
        if retry_after:
            try:
                return max(1, int(float(retry_after)))
            except ValueError:
                try:
                    dt = email.utils.parsedate_to_datetime(retry_after)
                    return max(1, int((dt - datetime.datetime.now(datetime.UTC)).total_seconds()))
                except Exception:
                    pass

        if not error_str and hasattr(response, "text"):
            try:
                error_str = response.text
            except Exception:
                pass

    text = (error_str or "").lower()
    if "{" in text and "}" in text:
        try:
            data = json.loads(text)
            err = data.get("error", {})
            if isinstance(err, dict):
                msg = err.get("message", "")
                if msg:
                    text = f"{text} {msg.lower()}"
                retry_in = err.get("retry_after") or err.get("retryAfter")
                if retry_in:
                    return max(1, int(float(retry_in)))
        except Exception:
            pass

    m = re.search(r"try again in\s*(\d+)\s*m(?:in(?:ute)?s?)?\s*([0-9]+(?:\.[0-9]+)?)\s*s", text)
    if m:
        return int(float(m.group(1)) * 60 + float(m.group(2))) + 2

    m = re.search(r"try again in\s*([0-9]+(?:\.[0-9]+)?)\s*(?:s(?:ec(?:ond)?s?)?|seconds?)?", text)
    if m and m.group(1):
        return max(1, int(float(m.group(1)))) + 2

    m = re.search(r"retry(?:\s+after|\s+in)?\s*(\d+)\s*(?:s|sec|seconds)?", text)
    if m:
        return max(1, int(m.group(1))) + 2

    m = re.search(r"wait\s*(\d+)\s*(?:s|sec|seconds)?", text)
    if m:
        return max(1, int(m.group(1))) + 2

    return default


class APIKeyRotator:
    """Manages authorized API credentials cleanly without rate-limit evasion."""

    def __init__(self, api_keys_str: str | list[str], api_key: str = ""):
        self.keys: list[str] = []
        if isinstance(api_keys_str, list):
            self.keys = [k.strip().strip("\"'") for k in api_keys_str if k.strip().strip("\"'")]
        elif api_keys_str:
            clean_str = api_keys_str.strip().strip("\"'")
            self.keys = [
                k.strip().strip("\"'") for k in clean_str.split(",") if k.strip().strip("\"'")
            ]
        if not self.keys and api_key:
            clean_single = api_key.strip().strip("\"'")
            if clean_single:
                self.keys = [clean_single]
        self._index = 0

    @property
    def key_count(self) -> int:
        return len(self.keys)

    @property
    def has_multiple_keys(self) -> bool:
        return len(self.keys) > 1

    def get_key(self) -> str:
        if not self.keys:
            return ""
        return self.keys[self._index % len(self.keys)]

    def rotate(self) -> str:
        self._index += 1
        return self.get_key()


class AIProvider(ABC):
    """Abstract base class for all AI providers."""

    name: str = "base"
    capabilities: ProviderCapabilities = ProviderCapabilities()

    def __init__(self) -> None:
        self._cooldown_until: float = 0.0

    def is_cooling_down(self) -> bool:
        return time.time() < self._cooldown_until

    def remaining_cooldown(self) -> int:
        return max(0, int(self._cooldown_until - time.time()))

    def set_cooldown(self, seconds: float) -> None:
        self._cooldown_until = max(self._cooldown_until, time.time() + float(seconds))

    def reset_cooldown(self) -> None:
        self._cooldown_until = 0.0

    def handle_rate_limit(
        self,
        response: Any | None = None,
        error_str: str = "",
        key_rotator: APIKeyRotator | None = None,
        *,
        respect_account_limit: bool = True,
    ) -> int:
        """Record account-level rate-limit cooldown without evading provider limits."""
        cooldown = parse_cooldown_duration(response, error_str=error_str)
        if not respect_account_limit and key_rotator and key_rotator.has_multiple_keys:
            key_rotator.rotate()
        self.set_cooldown(cooldown)
        return cooldown

    @abstractmethod
    async def chat(
        self,
        messages: list[Message],
        *,
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        tools: list[dict[str, Any]] | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> ChatResponse: ...

    @abstractmethod
    def chat_stream(
        self,
        messages: list[Message],
        *,
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        tools: list[dict[str, Any]] | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> AsyncIterator[StreamChunk]: ...

    @abstractmethod
    async def health_check(self) -> ProviderHealth: ...

    async def embed(
        self,
        texts: list[str],
        *,
        model: str | None = None,
    ) -> list[list[float]]:
        """Optional embedding interface for providers that support embeddings."""
        raise NotImplementedError(f"Provider '{self.name}' does not support embeddings")

    @staticmethod
    def _messages_to_dicts(messages: list[Message]) -> list[dict[str, Any]]:
        result = []
        for m in messages:
            d: dict[str, Any] = {"role": m.role, "content": m.content}
            if m.name:
                d["name"] = m.name
            if m.tool_calls:
                d["tool_calls"] = m.tool_calls
            if m.tool_call_id:
                d["tool_call_id"] = m.tool_call_id
            result.append(d)
        return result

    @staticmethod
    def _timer() -> float:
        return time.perf_counter() * 1000
