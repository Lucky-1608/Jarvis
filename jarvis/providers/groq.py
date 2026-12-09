"""
Jarvis OS — Groq AI Provider.

Cloud fallback provider using Groq models via their
OpenAI-compatible chat completions API.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

import httpx
import structlog

from jarvis.config.settings import get_settings
from jarvis.providers.base import (
    AIProvider,
    APIKeyRotator,
    ChatResponse,
    Message,
    ProviderCapabilities,
    ProviderHealth,
    StreamChunk,
    redact_secrets,
)

logger = structlog.get_logger(__name__)


class GroqProvider(AIProvider):
    """Groq cloud AI provider — advanced reasoning fallback."""

    name = "groq"

    def __init__(self) -> None:
        super().__init__()
        cfg = get_settings().groq
        self._key_rotator = APIKeyRotator(cfg.api_keys.strip('"\''), cfg.api_key.strip('"\''))
        self._base_url = cfg.base_url.rstrip("/")
        self._default_model = cfg.model.strip('"\'')
        self._timeout = cfg.timeout
        self._max_retries = cfg.max_retries

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        key = self._key_rotator.get_key()
        if key:
            headers["Authorization"] = f"Bearer {key}"
        return headers

    # -- Chat (non-streaming) -----------------------------------------------

    async def chat(
        self,
        messages: list[Message],
        *,
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        tools: list[dict[str, Any]] | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> ChatResponse:
        if self.is_cooling_down():
            raise ConnectionError(
                f"Groq is on rate-limit cooldown for {self.remaining_cooldown()}s"
            )

        model = model or self._default_model
        start = self._timer()

        payload: dict[str, Any] = {
            "model": model,
            "messages": self._messages_to_dicts(messages),
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            payload["tools"] = tools
        if response_format:
            payload["response_format"] = response_format

        last_error: Exception | None = None
        total_attempts = (
            max(self._max_retries, self._key_rotator.key_count)
            if self._key_rotator.has_multiple_keys
            else self._max_retries
        )
        for attempt in range(1, total_attempts + 1):
            try:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    resp = await client.post(
                        f"{self._base_url}/chat/completions",
                        json=payload,
                        headers=self._headers(),
                    )
                    resp.raise_for_status()
                    data = resp.json()

                choices = data.get("choices") or []
                if not choices:
                    error_detail = data.get("error", data)
                    raise ValueError(f"Groq returned no choices: {error_detail}")

                choice = choices[0]
                message = choice.get("message", {})
                content = message.get("content") or message.get("reasoning") or message.get("reasoning_content") or ""
                elapsed = self._timer() - start

                return ChatResponse(
                    content=content,
                    model=data.get("model", model),
                    provider=self.name,
                    usage=data.get("usage", {}),
                    finish_reason=choice.get("finish_reason", "stop"),
                    latency_ms=elapsed,
                    tool_calls=message.get("tool_calls"),
                    raw=data,
                )

            except (httpx.HTTPStatusError, httpx.ConnectError, httpx.TimeoutException) as exc:
                last_error = exc
                status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
                if status == 429:
                    cooldown = self.handle_rate_limit(exc.response, key_rotator=self._key_rotator)
                    logger.warning(
                        "groq.chat.rate_limited",
                        attempt=attempt,
                        cooldown_seconds=cooldown,
                        keys_available=self._key_rotator.key_count,
                    )
                    if not self._key_rotator.has_multiple_keys:
                        break
                elif status in (401, 402):
                    if self._key_rotator.has_multiple_keys:
                        logger.warning(
                            "groq.chat.key_error_rotating",
                            status=status,
                            attempt=attempt,
                            keys_available=self._key_rotator.key_count,
                        )
                        self._key_rotator.rotate()
                    else:
                        logger.warning(
                            "groq.chat.unauthorized_or_payment_required",
                            status=status,
                            error=str(exc),
                        )
                        break
                elif status in (400, 403, 404, 413, 422):
                    logger.warning(
                        "groq.chat.client_error",
                        status=status,
                        error=str(exc),
                    )
                    break
                else:
                    logger.warning(
                        "groq.chat.retry",
                        attempt=attempt,
                        max_retries=total_attempts,
                        error=str(exc),
                    )
                if attempt == total_attempts:
                    break

        raise ConnectionError(
            f"Groq chat failed after {attempt} attempts: {last_error}"
        )

    # -- Chat (streaming) ---------------------------------------------------

    async def chat_stream(
        self,
        messages: list[Message],
        *,
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> AsyncIterator[StreamChunk]:
        if self.is_cooling_down():
            raise ConnectionError(
                f"Groq is on rate-limit cooldown for {self.remaining_cooldown()}s"
            )

        model = model or self._default_model

        payload = {
            "model": model,
            "messages": self._messages_to_dicts(messages),
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }

        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                async with client.stream(
                    "POST",
                    f"{self._base_url}/chat/completions",
                    json=payload,
                    headers=self._headers(),
                ) as resp:
                    resp.raise_for_status()
                    async for line in resp.aiter_lines():
                        if not line or not line.startswith("data: "):
                            continue
                        data_str = line[6:]
                        if data_str.strip() == "[DONE]":
                            yield StreamChunk(done=True, model=model, provider=self.name)
                            return

                        try:
                            data = json.loads(data_str)
                        except json.JSONDecodeError:
                            continue

                        delta = (data.get("choices") or [{}])[0].get("delta", {})
                        content = delta.get("content") or delta.get("reasoning") or delta.get("reasoning_content") or ""
                        if content:
                            yield StreamChunk(
                                content=content,
                                model=data.get("model", model),
                                provider=self.name,
                            )
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 429:
                self.handle_rate_limit(exc.response, key_rotator=self._key_rotator)
            elif exc.response.status_code in (401, 402) and self._key_rotator.has_multiple_keys:
                self._key_rotator.rotate()
            raise

    # -- Health check -------------------------------------------------------

    async def health_check(self) -> ProviderHealth:
        if self.is_cooling_down():
            return ProviderHealth(
                name=self.name,
                available=False,
                latency_ms=0.0,
                error=f"Rate-limited ({self.remaining_cooldown()}s remaining)",
                model=self._default_model,
                cooldown_remaining=self.remaining_cooldown(),
            )

        start = self._timer()
        try:
            if not self._key_rotator.get_key():
                return ProviderHealth(
                    name=self.name,
                    available=False,
                    error="GROQ_API_KEY not configured",
                    model=self._default_model,
                )
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(
                    f"{self._base_url}/models",
                    headers=self._headers(),
                )
                resp.raise_for_status()
                elapsed = self._timer() - start
                return ProviderHealth(
                    name=self.name,
                    available=True,
                    latency_ms=elapsed,
                    model=self._default_model,
                )
        except Exception as exc:
            elapsed = self._timer() - start
            err_msg = redact_secrets(str(exc), self._key_rotator.get_key())
            if hasattr(exc, "response") and exc.response is not None:
                try:
                    if exc.response.status_code == 429:
                        self.handle_rate_limit(exc.response, key_rotator=self._key_rotator)
                    err_msg = redact_secrets(
                        f"HTTP {exc.response.status_code}: {exc.response.text[:300]}",
                        self._key_rotator.get_key(),
                    )
                except Exception:
                    pass
            return ProviderHealth(
                name=self.name,
                available=False,
                latency_ms=elapsed,
                error=err_msg,
                model=self._default_model,
                cooldown_remaining=self.remaining_cooldown(),
            )
