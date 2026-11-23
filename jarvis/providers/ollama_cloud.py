"""
Jarvis OS — Ollama Cloud AI Provider.

Connects to a remote Ollama Cloud instance.
"""

from __future__ import annotations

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
    ProviderHealth,
    StreamChunk,
)

logger = structlog.get_logger(__name__)


class OllamaCloudProvider(AIProvider):
    """Ollama Cloud AI provider."""

    name = "ollama_cloud"

    def __init__(self) -> None:
        super().__init__()
        cfg = get_settings().ollama_cloud
        self._base_url = cfg.base_url.rstrip("/")
        self._default_model = cfg.model
        self._key_rotator = APIKeyRotator(cfg.api_keys, getattr(cfg, "api_key", ""))
        self._timeout = cfg.timeout
        self._max_retries = cfg.max_retries

    def _get_headers(self) -> dict[str, str]:
        headers = {}
        key = self._key_rotator.get_key()
        if key:
            headers["Authorization"] = f"Bearer {key}"
        return headers

    @classmethod
    def _messages_to_dicts(cls, messages: list[Message]) -> list[dict[str, Any]]:
        """Convert Message objects to Ollama dicts, extracting images if present."""
        result = []
        for m in messages:
            d: dict[str, Any] = {"role": m.role}
            if isinstance(m.content, list):
                text_parts: list[str] = []
                images: list[str] = []
                for part in m.content:
                    if isinstance(part, dict):
                        if part.get("type") == "text":
                            text_parts.append(part.get("text", ""))
                        elif part.get("type") == "image_url":
                            url = part.get("image_url", {}).get("url", "")
                            if "base64," in url:
                                images.append(url.split("base64,")[1])
                            else:
                                images.append(url)
                d["content"] = " ".join(text_parts)
                if images:
                    d["images"] = images
            else:
                d["content"] = m.content

            if m.name:
                d["name"] = m.name
            if m.tool_calls:
                d["tool_calls"] = m.tool_calls
            if m.tool_call_id:
                d["tool_call_id"] = m.tool_call_id
            result.append(d)
        return result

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
                f"Ollama Cloud is on rate-limit cooldown for {self.remaining_cooldown()}s"
            )

        model = model or self._default_model
        start = self._timer()

        payload: dict[str, Any] = {
            "model": model,
            "messages": self._messages_to_dicts(messages),
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
            },
        }
        if tools:
            payload["tools"] = tools

        if response_format:
            payload["format"] = "json"

        last_error: Exception | None = None
        total_attempts = (
            max(self._max_retries, self._key_rotator.key_count)
            if self._key_rotator.has_multiple_keys
            else self._max_retries
        )
        for attempt in range(1, total_attempts + 1):
            try:
                async with httpx.AsyncClient(
                    timeout=self._timeout, headers=self._get_headers()
                ) as client:
                    resp = await client.post(
                        f"{self._base_url}/api/chat",
                        json=payload,
                    )
                    resp.raise_for_status()
                    data = resp.json()

                elapsed = self._timer() - start
                message = data.get("message", {})

                return ChatResponse(
                    content=message.get("content") or "",
                    model=data.get("model", model),
                    provider=self.name,
                    usage={
                        "prompt_tokens": data.get("prompt_eval_count", 0),
                        "completion_tokens": data.get("eval_count", 0),
                    },
                    finish_reason="stop" if data.get("done") else "length",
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
                        "ollama_cloud.chat.rate_limited",
                        attempt=attempt,
                        cooldown_seconds=cooldown,
                        keys_available=self._key_rotator.key_count,
                    )
                    if not self._key_rotator.has_multiple_keys:
                        break
                elif status in (401, 402):
                    if self._key_rotator.has_multiple_keys:
                        logger.warning(
                            "ollama_cloud.chat.key_error_rotating",
                            status=status,
                            attempt=attempt,
                            keys_available=self._key_rotator.key_count,
                        )
                        self._key_rotator.rotate()
                    else:
                        logger.warning(
                            "ollama_cloud.chat.unauthorized_or_payment_required",
                            status=status,
                            error=str(exc),
                        )
                        break
                elif status in (400, 403, 404, 413, 422):
                    logger.warning(
                        "ollama_cloud.chat.client_error",
                        status=status,
                        error=str(exc),
                    )
                    break
                else:
                    logger.warning(
                        "ollama_cloud.chat.retry",
                        attempt=attempt,
                        max_retries=total_attempts,
                        error=str(exc),
                    )
                if attempt == total_attempts:
                    break

        raise ConnectionError(
            f"Ollama Cloud chat failed after {attempt} attempts: {last_error}"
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
                f"Ollama Cloud is on rate-limit cooldown for {self.remaining_cooldown()}s"
            )

        model = model or self._default_model

        payload = {
            "model": model,
            "messages": self._messages_to_dicts(messages),
            "stream": True,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
            },
        }

        try:
            async with httpx.AsyncClient(
                timeout=self._timeout, headers=self._get_headers()
            ) as client:
                async with client.stream(
                    "POST",
                    f"{self._base_url}/api/chat",
                    json=payload,
                ) as resp:
                    resp.raise_for_status()
                    import json

                    async for line in resp.aiter_lines():
                        if not line.strip():
                            continue
                        try:
                            data = json.loads(line)
                        except json.JSONDecodeError:
                            continue

                        message = data.get("message", {})
                        content = message.get("content", "")
                        done = data.get("done", False)

                        if content:
                            yield StreamChunk(
                                content=content,
                                model=data.get("model", model),
                                provider=self.name,
                            )

                        if done:
                            yield StreamChunk(done=True, model=model, provider=self.name)
                            return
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
            async with httpx.AsyncClient(timeout=5, headers=self._get_headers()) as client:
                resp = await client.get(f"{self._base_url}/api/tags")
                resp.raise_for_status()
                data = resp.json()
                models = [m["name"] for m in data.get("models", [])]
                elapsed = self._timer() - start
                return ProviderHealth(
                    name=self.name,
                    available=True,
                    latency_ms=elapsed,
                    model=", ".join(models[:5]) if models else self._default_model,
                )
        except Exception as exc:
            elapsed = self._timer() - start
            err_msg = str(exc)
            if hasattr(exc, "response") and exc.response is not None:
                try:
                    if exc.response.status_code == 429:
                        self.handle_rate_limit(exc.response, key_rotator=self._key_rotator)
                    err_msg = f"HTTP {exc.response.status_code}: {exc.response.text}"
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
