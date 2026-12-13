"""
Jarvis OS — Standardized OpenAI-Compatible, OpenRouter & Local Ollama Adapters.

Implements configurable providers with:
- Secret redaction
- Bounded exponential backoff with jitter
- Normalized OpenAI tool_calls
- Streaming SSE
- Embeddings (for local Ollama / OpenAI-compatible endpoints)
"""

from __future__ import annotations

import asyncio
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
    backoff_delay,
    redact_secrets,
)
from jarvis.providers.sse import stream_openai_sse

logger = structlog.get_logger(__name__)


def _normalize_tool_calls(raw_calls: Any) -> list[dict[str, Any]] | None:
    if not raw_calls or not isinstance(raw_calls, list):
        return None
    normalized: list[dict[str, Any]] = []
    for idx, call in enumerate(raw_calls):
        if not isinstance(call, dict):
            continue
        fn = call.get("function") or {}
        args = fn.get("arguments", "{}")
        if isinstance(args, dict):
            args_str = json.dumps(args)
        else:
            args_str = str(args or "{}")
        normalized.append(
            {
                "id": str(call.get("id") or f"call_{idx}"),
                "type": "function",
                "function": {
                    "name": str(fn.get("name") or ""),
                    "arguments": args_str,
                },
            }
        )
    return normalized or None


class OpenAICompatibleProvider(AIProvider):
    """Generic OpenAI-compatible HTTP adapter."""

    name = "openai_compat"
    capabilities = ProviderCapabilities(
        chat=True,
        reasoning=True,
        fast=True,
        tools=True,
        json_mode=True,
        streaming=True,
        vision=True,
        embeddings=True,
        local=False,
    )

    def __init__(
        self,
        *,
        name: str | None = None,
        base_url: str | None = None,
        api_key: str | None = None,
        api_keys: str | None = None,
        model: str | None = None,
        timeout: int | None = None,
        max_retries: int | None = None,
        extra_headers: dict[str, str] | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        super().__init__()
        cfg = get_settings().openai_compat
        if name:
            self.name = name
        raw_url = (base_url if base_url is not None else cfg.base_url).strip().strip("\"'").rstrip("/")
        self._base_url = raw_url
        self._key_rotator = APIKeyRotator(
            api_keys if api_keys is not None else cfg.api_keys,
            api_key if api_key is not None else cfg.api_key,
        )
        self._default_model = (model if model is not None else cfg.model).strip().strip("\"'")
        self._timeout = timeout if timeout is not None else cfg.timeout
        self._max_retries = max(1, max_retries if max_retries is not None else cfg.max_retries)
        self._extra_headers = extra_headers or {}
        self._transport = transport

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json", **self._extra_headers}
        key = self._key_rotator.get_key()
        if key:
            headers["Authorization"] = f"Bearer {key}"
        return headers

    def _check_configured(self, model: str) -> None:
        if not self._base_url:
            raise ConnectionError(f"Provider '{self.name}' base URL is not configured")
        if not model:
            raise ConnectionError(f"Provider '{self.name}' model is not configured")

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
                f"Provider '{self.name}' is cooling down for {self.remaining_cooldown()}s"
            )
        resolved_model = model or self._default_model
        self._check_configured(resolved_model)

        start = self._timer()
        payload: dict[str, Any] = {
            "model": resolved_model,
            "messages": self._messages_to_dicts(messages),
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            payload["tools"] = tools
        if response_format:
            payload["response_format"] = response_format

        last_error: Exception | None = None
        for attempt in range(1, self._max_retries + 1):
            try:
                async with httpx.AsyncClient(
                    timeout=self._timeout, transport=self._transport
                ) as client:
                    resp = await client.post(
                        f"{self._base_url}/chat/completions",
                        json=payload,
                        headers=self._headers(),
                    )
                    resp.raise_for_status()
                    data = resp.json()

                choices = data.get("choices") or []
                if not choices:
                    raise ValueError(f"{self.name} returned no choices")
                choice = choices[0]
                msg = choice.get("message") or {}
                content = msg.get("content") or msg.get("reasoning_content") or ""
                self.reset_cooldown()
                return ChatResponse(
                    content=content,
                    model=data.get("model", resolved_model),
                    provider=self.name,
                    usage=data.get("usage", {}),
                    finish_reason=choice.get("finish_reason", "stop"),
                    latency_ms=self._timer() - start,
                    tool_calls=_normalize_tool_calls(msg.get("tool_calls")),
                    raw=data,
                )
            except (httpx.HTTPStatusError, httpx.ConnectError, httpx.TimeoutException) as exc:
                last_error = exc
                status_code = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
                if status_code == 429:
                    self.handle_rate_limit(exc.response, key_rotator=self._key_rotator)
                    break
                if status_code and 400 <= status_code < 500:
                    break
                if attempt < self._max_retries:
                    await asyncio.sleep(backoff_delay(attempt))

        safe_err = redact_secrets(str(last_error), self._key_rotator.get_key())
        raise ConnectionError(f"Provider '{self.name}' failed: {safe_err}")

    async def chat_stream(
        self,
        messages: list[Message],
        *,
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        tools: list[dict[str, Any]] | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> AsyncIterator[StreamChunk]:
        if self.is_cooling_down():
            raise ConnectionError(
                f"Provider '{self.name}' is cooling down for {self.remaining_cooldown()}s"
            )
        resolved_model = model or self._default_model
        self._check_configured(resolved_model)
        payload: dict[str, Any] = {
            "model": resolved_model,
            "messages": self._messages_to_dicts(messages),
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if tools:
            payload["tools"] = tools
        if response_format:
            payload["response_format"] = response_format
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout, transport=self._transport
            ) as client:
                async with client.stream(
                    "POST",
                    f"{self._base_url}/chat/completions",
                    json=payload,
                    headers=self._headers(),
                ) as resp:
                    resp.raise_for_status()
                    async for chunk in stream_openai_sse(
                        resp.aiter_lines(),
                        provider=self.name,
                        model=resolved_model,
                    ):
                        yield chunk
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 429:
                self.handle_rate_limit(exc.response, key_rotator=self._key_rotator)
            raise

    async def embed(self, texts: list[str], *, model: str | None = None) -> list[list[float]]:
        resolved_model = model or self._default_model
        self._check_configured(resolved_model)
        async with httpx.AsyncClient(
            timeout=self._timeout, transport=self._transport
        ) as client:
            resp = await client.post(
                f"{self._base_url}/embeddings",
                json={"model": resolved_model, "input": texts},
                headers=self._headers(),
            )
            resp.raise_for_status()
            data = resp.json()
        items = data.get("data") or []
        return [item["embedding"] for item in items if "embedding" in item]

    async def health_check(self) -> ProviderHealth:
        if not self._base_url:
            return ProviderHealth(name=self.name, available=False, error="Not configured")
        if self.is_cooling_down():
            return ProviderHealth(
                name=self.name,
                available=False,
                error=f"Rate-limited ({self.remaining_cooldown()}s remaining)",
                model=self._default_model,
                cooldown_remaining=self.remaining_cooldown(),
            )
        start = self._timer()
        try:
            async with httpx.AsyncClient(
                timeout=8.0, transport=self._transport
            ) as client:
                resp = await client.get(f"{self._base_url}/models", headers=self._headers())
                resp.raise_for_status()
            return ProviderHealth(
                name=self.name,
                available=True,
                latency_ms=self._timer() - start,
                model=self._default_model,
            )
        except Exception as exc:
            return ProviderHealth(
                name=self.name,
                available=False,
                latency_ms=self._timer() - start,
                error=redact_secrets(str(exc), self._key_rotator.get_key()),
                model=self._default_model,
            )


class OpenRouterProvider(OpenAICompatibleProvider):
    """OpenRouter provider adapter."""

    name = "openrouter"
    capabilities = ProviderCapabilities(
        chat=True,
        reasoning=True,
        fast=True,
        tools=True,
        json_mode=True,
        streaming=True,
        vision=True,
        embeddings=False,
        local=False,
    )

    def __init__(self) -> None:
        cfg = get_settings().openrouter
        super().__init__(
            name="openrouter",
            base_url=cfg.base_url,
            api_key=cfg.api_key,
            api_keys=cfg.api_keys,
            model=cfg.model,
            timeout=cfg.timeout,
            max_retries=cfg.max_retries,
            extra_headers={"X-Title": "Jarvis OS"},
        )


class LocalOllamaProvider(OpenAICompatibleProvider):
    """Self-hosted local Ollama server adapter (uses OpenAI-compatible /v1 + /api/tags)."""

    name = "ollama_local"
    capabilities = ProviderCapabilities(
        chat=True,
        reasoning=True,
        fast=True,
        tools=True,
        json_mode=True,
        streaming=True,
        vision=True,
        embeddings=True,
        local=True,
        max_concurrency=2,
        rpm_limit=120,
    )

    def __init__(self) -> None:
        cfg = get_settings().ollama_local
        self._raw_ollama_root = cfg.base_url.strip().rstrip("/")
        self._enabled = cfg.enabled
        self._embedding_model = cfg.embedding_model.strip() or cfg.model.strip()
        v1_url = (
            self._raw_ollama_root
            if self._raw_ollama_root.endswith("/v1")
            else f"{self._raw_ollama_root}/v1"
        )
        super().__init__(
            name="ollama_local",
            base_url=v1_url,
            api_key="",
            api_keys="",
            model=cfg.model,
            timeout=cfg.timeout,
            max_retries=cfg.max_retries,
        )

    async def embed(self, texts: list[str], *, model: str | None = None) -> list[list[float]]:
        resolved_model = model or self._embedding_model
        if not resolved_model:
            raise ConnectionError("Local Ollama embedding model is not configured")
        async with httpx.AsyncClient(
            timeout=self._timeout, transport=self._transport
        ) as client:
            resp = await client.post(
                f"{self._raw_ollama_root}/api/embed",
                json={"model": resolved_model, "input": texts},
            )
            resp.raise_for_status()
            data = resp.json()
        return data.get("embeddings") or []

    async def health_check(self) -> ProviderHealth:
        if not self._enabled:
            return ProviderHealth(
                name=self.name,
                available=False,
                error="Local Ollama disabled (set OLLAMA_LOCAL_ENABLED=true)",
                model=self._default_model,
            )
        start = self._timer()
        try:
            async with httpx.AsyncClient(
                timeout=5.0, transport=self._transport
            ) as client:
                resp = await client.get(f"{self._raw_ollama_root}/api/tags")
                resp.raise_for_status()
            return ProviderHealth(
                name=self.name,
                available=True,
                latency_ms=self._timer() - start,
                model=self._default_model,
            )
        except Exception as exc:
            return ProviderHealth(
                name=self.name,
                available=False,
                latency_ms=self._timer() - start,
                error=redact_secrets(str(exc)),
                model=self._default_model,
            )
