"""
Jarvis OS — Oracle-hosted Ollama Gateway AI Provider.

Connects to an OpenAI-compatible Ollama gateway over HTTPS using
``GET /v1/models`` and ``POST /v1/chat/completions`` only.
"""

from __future__ import annotations

import base64
import io
import json
import math
import re
from collections.abc import AsyncIterator
from typing import Any

import httpx
import structlog
from PIL import Image

from jarvis.config.settings import get_settings
from jarvis.providers.base import (
    AIProvider,
    ChatResponse,
    ContextWindowError,
    Message,
    ProviderHealth,
    StreamChunk,
)

logger = structlog.get_logger(__name__)

_BEARER_PATTERN = re.compile(r"(?i)(Bearer\s+)[^\s\"',;]+")
_CONTEXT_ERROR = re.compile(
    r"context_length_exceeded|(?:prompt|input)(?: length| is too long)|"
    r"exceed[s]?\b.{0,80}\bcontext (?:length|window)",
    re.IGNORECASE,
)


def redact_secrets(text: str, secrets: list[str] | tuple[str, ...] = ()) -> str:
    """Remove secret values and bearer tokens from text before logging or raising."""
    sanitized = str(text or "")
    for secret in secrets:
        if secret:
            sanitized = sanitized.replace(secret, "[REDACTED]")
    sanitized = _BEARER_PATTERN.sub(r"\1[REDACTED]", sanitized)
    return sanitized


def normalize_gateway_base_url(raw_url: str) -> str:
    """Normalize the gateway base URL so it ends with ``/v1`` exactly once."""
    cleaned = raw_url.strip().strip("\"'").rstrip("/")
    if not cleaned:
        return ""
    if cleaned.endswith("/v1"):
        return cleaned
    return f"{cleaned}/v1"


class OllamaGatewayProvider(AIProvider):
    """OpenAI-compatible Ollama gateway provider (e.g. Oracle-hosted)."""

    name = "ollama_gateway"

    def __init__(self, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        super().__init__()
        cfg = get_settings().ollama_gateway
        self._base_url = normalize_gateway_base_url(cfg.base_url)
        self._default_model = cfg.clean_model
        self._api_key = cfg.clean_api_key
        self._timeout = cfg.timeout
        self._max_retries = max(1, cfg.max_retries)
        self._max_tokens = max(64, cfg.max_tokens)
        self._max_context_tokens = max(512, cfg.max_context_tokens)
        self._transport = transport

    @property
    def is_configured(self) -> bool:
        return bool(self._base_url and self._default_model and self._api_key)

    def _validate_ready(self) -> None:
        if not self.is_configured:
            raise ConnectionError(
                "Ollama Gateway is not configured: set OLLAMA_BASE_URL, "
                "OLLAMA_MODEL, and OLLAMA_API_KEY."
            )
        if not self._base_url.lower().startswith("https://"):
            raise ConnectionError(
                "Ollama Gateway requires an HTTPS OLLAMA_BASE_URL to protect OLLAMA_API_KEY."
            )

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}",
        }

    def _client(self, *, timeout: float | None = None) -> httpx.AsyncClient:
        kwargs: dict[str, Any] = {
            "timeout": timeout if timeout is not None else self._timeout,
            "verify": True,
        }
        if self._transport is not None:
            kwargs["transport"] = self._transport
        return httpx.AsyncClient(**kwargs)

    def _redact(self, text: str) -> str:
        return redact_secrets(text, (self._api_key,))

    @staticmethod
    def _json_tokens(value: Any) -> int:
        # One token per UTF-8 byte is conservative for Qwen's byte-level tokenizer.
        # Count JSON punctuation and escaping in the rendered schemas too.
        return len(json.dumps(value, ensure_ascii=False).encode("utf-8"))

    @classmethod
    def _message_tokens(cls, msg: dict[str, Any]) -> int | float:
        content = msg["content"]
        if not isinstance(content, list):
            return 16 + cls._json_tokens(msg)

        # Ollama decodes data URLs into vision tokens. Reserve one token per
        # 14x14 patch before merging, plus room for image delimiters and padding.
        text_parts = []
        image_tokens = 0
        for part in content:
            if part.get("type") != "image_url":
                text_parts.append(part)
                continue
            url = part.get("image_url", {}).get("url", "")
            prefix, separator, encoded = url.partition(";base64,")
            if not separator or not prefix.startswith("data:image/"):
                return math.inf
            try:
                with Image.open(io.BytesIO(base64.b64decode(encoded, validate=True))) as image:
                    image_tokens += 32 + math.ceil(image.width / 14) * math.ceil(image.height / 14)
            except (ValueError, OSError, Image.DecompressionBombError):
                return math.inf
        return 16 + image_tokens + cls._json_tokens({**msg, "content": text_parts})

    def _prepare_chat_payload(
        self,
        messages: list[Message],
        *,
        model: str,
        temperature: float,
        max_tokens: int,
        tools: list[dict[str, Any]] | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        limit = self._max_context_tokens
        if model.lower().endswith(":4k"):
            limit = min(limit, 4096)
        output_tokens = min(max(1, max_tokens), self._max_tokens, limit // 4)
        # Reserve the chat template, assistant prefill, and extra tool template.
        overhead = max(96, limit // 16)
        if tools:
            overhead += 128 + self._json_tokens(tools)
        if response_format:
            overhead += self._json_tokens(response_format)
        budget = limit - output_tokens - overhead
        rendered = self._messages_to_dicts(messages)
        costs = [self._message_tokens(msg) for msg in rendered]

        if sum(costs) > budget:
            user_turns = [i for i, msg in enumerate(messages) if msg.role == "user"]
            latest_user = user_turns[-1] if user_turns else max(0, len(messages) - 1)
            required = {
                i for i, msg in enumerate(messages)
                if i >= latest_user or msg.role in ("system", "developer")
            }
            used = sum(costs[i] for i in required)
            for i in sorted(required, key=costs.__getitem__, reverse=True):
                if used <= budget:
                    break
                optional = messages[i].optional_context
                content = rendered[i]["content"]
                if not (
                    optional and isinstance(content, str) and content.endswith(optional[0])
                ):
                    continue
                base = content.removesuffix(optional[0])
                for suffix in (*optional[1:], ""):
                    rendered[i]["content"] = base + suffix
                    cost = self._message_tokens(rendered[i])
                    if used - costs[i] + cost <= budget or not suffix:
                        used += cost - costs[i]
                        costs[i] = cost
                        break
            if used > budget:
                needed = " and the required tool schemas" if tools else ""
                raise ContextWindowError(
                    f"The request{needed} cannot fit the Ollama Gateway's "
                    f"{limit:,}-token context with room for a reply."
                )

            # Preserve recent turns together with their replies and tool results.
            for start, end in reversed(list(zip(user_turns, user_turns[1:]))):
                turn = set(range(start, end)) - required
                turn_cost = sum(costs[i] for i in turn)
                if used + turn_cost > budget:
                    break
                required.update(turn)
                used += turn_cost
            rendered = [msg for i, msg in enumerate(rendered) if i in required]

        payload = {
            "model": model,
            "messages": rendered,
            "temperature": temperature,
            "max_tokens": output_tokens,
        }
        if tools:
            payload["tools"] = tools
        if response_format:
            payload["response_format"] = response_format
        return payload

    @staticmethod
    def _normalize_tool_calls(raw_tool_calls: Any) -> list[dict[str, Any]] | None:
        """Normalize OpenAI-compatible tool calls so function.arguments is always a JSON string."""
        if not raw_tool_calls or not isinstance(raw_tool_calls, list):
            return None

        normalized: list[dict[str, Any]] = []
        for idx, tc in enumerate(raw_tool_calls):
            if not isinstance(tc, dict):
                continue
            func = tc.get("function") or {}
            name = func.get("name")
            if not name:
                continue
            args = func.get("arguments", "{}")
            if isinstance(args, dict):
                args_str = json.dumps(args)
            elif args is None:
                args_str = "{}"
            else:
                args_str = str(args)

            normalized.append({
                "id": tc.get("id") or f"call_{idx}",
                "type": tc.get("type") or "function",
                "function": {
                    "name": str(name),
                    "arguments": args_str,
                },
            })

        return normalized or None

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
        self._validate_ready()

        if self.is_cooling_down():
            raise ConnectionError(
                f"Ollama Gateway is on rate-limit cooldown for {self.remaining_cooldown()}s"
            )

        model = model or self._default_model
        start = self._timer()
        payload = self._prepare_chat_payload(
            messages, model=model, temperature=temperature, max_tokens=max_tokens,
            tools=tools, response_format=response_format,
        )

        last_error: str = ""
        for attempt in range(1, self._max_retries + 1):
            try:
                async with self._client() as client:
                    resp = await client.post(
                        f"{self._base_url}/chat/completions",
                        json=payload,
                        headers=self._headers(),
                    )
                    resp.raise_for_status()
                    data = resp.json()

                choices = data.get("choices") or []
                if not choices:
                    raise ValueError("Ollama Gateway returned no choices")

                choice = choices[0]
                message = choice.get("message") or {}
                tool_calls = self._normalize_tool_calls(message.get("tool_calls"))
                content = message.get("content")
                if content is None:
                    content = ""
                if not content and not tool_calls:
                    content = message.get("reasoning_content") or message.get("reasoning") or ""

                elapsed = self._timer() - start
                return ChatResponse(
                    content=content,
                    model=data.get("model") or model,
                    provider=self.name,
                    usage=data.get("usage") or {},
                    finish_reason=choice.get("finish_reason", "stop"),
                    latency_ms=elapsed,
                    tool_calls=tool_calls,
                    raw=data,
                )

            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                body_snippet = self._redact(exc.response.text[:300])
                if status in (401, 403):
                    last_error = (
                        f"Ollama Gateway authentication failed (HTTP {status}): "
                        "check OLLAMA_API_KEY"
                    )
                    logger.warning(
                        "ollama_gateway.chat.auth_error",
                        status=status,
                    )
                    raise ConnectionError(last_error) from None
                if status == 429:
                    cooldown = self.handle_rate_limit(exc.response)
                    last_error = f"Ollama Gateway rate-limited (HTTP 429, cooldown {cooldown}s)"
                    logger.warning(
                        "ollama_gateway.chat.rate_limited",
                        cooldown_seconds=cooldown,
                    )
                    break
                if status == 400 and _CONTEXT_ERROR.search(body_snippet):
                    raise ContextWindowError(
                        "The Ollama Gateway rejected the request because the prompt exceeds "
                        "the model's context window."
                    ) from None
                if status in (400, 404, 413, 415, 422, 501):
                    last_error = f"Ollama Gateway rejected request (HTTP {status}): {body_snippet}"
                    logger.warning(
                        "ollama_gateway.chat.client_error",
                        status=status,
                        error=body_snippet,
                    )
                    break
                last_error = f"HTTP {status}: {body_snippet}"
                logger.warning(
                    "ollama_gateway.chat.retry",
                    attempt=attempt,
                    max_retries=self._max_retries,
                    status=status,
                )
            except (httpx.ConnectError, httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = self._redact(str(exc) or exc.__class__.__name__)
                logger.warning(
                    "ollama_gateway.chat.retry",
                    attempt=attempt,
                    max_retries=self._max_retries,
                    error=last_error,
                )

        raise ConnectionError(
            f"Ollama Gateway chat failed after {attempt} attempt(s): {self._redact(last_error)}"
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
        self._validate_ready()

        if self.is_cooling_down():
            raise ConnectionError(
                f"Ollama Gateway is on rate-limit cooldown for {self.remaining_cooldown()}s"
            )

        model = model or self._default_model
        payload = self._prepare_chat_payload(
            messages, model=model, temperature=temperature, max_tokens=max_tokens,
        )
        payload["stream"] = True

        try:
            async with self._client() as client:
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

                        model = data.get("model") or model
                        delta = (data.get("choices") or [{}])[0].get("delta") or {}
                        content = delta.get("content") or ""
                        if content:
                            yield StreamChunk(
                                content=content,
                                model=model,
                                provider=self.name,
                            )
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status in (401, 403):
                logger.warning("ollama_gateway.stream.auth_error", status=status)
                raise ConnectionError(
                    f"Ollama Gateway authentication failed (HTTP {status}): check OLLAMA_API_KEY"
                ) from None
            if status == 429:
                self.handle_rate_limit(exc.response)
            raise ConnectionError(
                f"Ollama Gateway stream failed (HTTP {status})"
            ) from None
        except (httpx.ConnectError, httpx.TimeoutException, httpx.TransportError) as exc:
            raise ConnectionError(
                f"Ollama Gateway stream failed: {self._redact(str(exc) or exc.__class__.__name__)}"
            ) from None

    # -- Health check -------------------------------------------------------

    async def health_check(self) -> ProviderHealth:
        if not self.is_configured:
            return ProviderHealth(
                name=self.name,
                available=False,
                latency_ms=0.0,
                error="Not configured (OLLAMA_BASE_URL, OLLAMA_MODEL, OLLAMA_API_KEY required)",
                model=self._default_model,
            )

        if not self._base_url.lower().startswith("https://"):
            return ProviderHealth(
                name=self.name,
                available=False,
                latency_ms=0.0,
                error="OLLAMA_BASE_URL must use https://",
                model=self._default_model,
            )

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
            async with self._client(timeout=10.0) as client:
                resp = await client.get(
                    f"{self._base_url}/models",
                    headers=self._headers(),
                )
                resp.raise_for_status()
                data = resp.json()
                model_ids = [
                    m.get("id", "")
                    for m in data.get("data", [])
                    if isinstance(m, dict) and m.get("id")
                ]
                elapsed = self._timer() - start
                return ProviderHealth(
                    name=self.name,
                    available=True,
                    latency_ms=elapsed,
                    model=self._default_model or (", ".join(model_ids[:5]) if model_ids else ""),
                )
        except httpx.HTTPStatusError as exc:
            elapsed = self._timer() - start
            status = exc.response.status_code
            if status in (401, 403):
                err_msg = f"Authentication failed (HTTP {status}): check OLLAMA_API_KEY"
            else:
                if status == 429:
                    self.handle_rate_limit(exc.response)
                err_msg = f"HTTP {status}: {self._redact(exc.response.text[:200])}"
            return ProviderHealth(
                name=self.name,
                available=False,
                latency_ms=elapsed,
                error=err_msg,
                model=self._default_model,
                cooldown_remaining=self.remaining_cooldown(),
            )
        except Exception as exc:
            elapsed = self._timer() - start
            return ProviderHealth(
                name=self.name,
                available=False,
                latency_ms=elapsed,
                error=self._redact(str(exc) or exc.__class__.__name__),
                model=self._default_model,
                cooldown_remaining=self.remaining_cooldown(),
            )
