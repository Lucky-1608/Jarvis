"""Streaming response parsers shared by OpenAI-compatible and Ollama adapters.

The parsers translate upstream wire formats into the gateway ``StreamChunk``
contract: incremental text, complete tool calls, a terminal completion event
with usage and finish reason, and explicit upstream errors. Malformed frames
are skipped rather than crashing the stream; an ``error`` payload raises
``ProviderStreamError``.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Iterable
from typing import Any

from jarvis.providers.base import ProviderStreamError, StreamChunk

_TERMINAL = "[DONE]"


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        parts: list[str] = []
        for item in value:
            if isinstance(item, dict):
                parts.append(str(item.get("text", "")))
            else:
                parts.append(str(item))
        return "".join(parts)
    return str(value)


def _error_message(payload: dict[str, Any]) -> str:
    error = payload.get("error")
    if isinstance(error, dict):
        message = error.get("message") or error.get("detail") or error.get("type")
        return str(message or "upstream stream error")
    if error:
        return str(error)
    return ""


def _normalize_call(raw: dict[str, Any], index: int) -> dict[str, Any]:
    function = raw.get("function") or {}
    arguments = function.get("arguments", "{}")
    if isinstance(arguments, dict):
        arguments = json.dumps(arguments, separators=(",", ":"))
    return {
        "id": str(raw.get("id") or f"call_{index}"),
        "type": "function",
        "function": {
            "name": str(function.get("name") or ""),
            "arguments": str(arguments or "{}"),
        },
    }


async def stream_openai_sse(
    lines: AsyncIterator[str],
    *,
    provider: str,
    model: str,
) -> AsyncIterator[StreamChunk]:
    """Parse OpenAI-compatible ``data:`` SSE frames into gateway events."""
    buffers: dict[int, dict[str, Any]] = {}
    usage: dict[str, int] = {}
    finish_reason = ""
    served_model = model

    async for raw_line in lines:
        line = (raw_line or "").strip()
        if not line or line.startswith(":") or line.startswith("event:") or line.startswith("id:"):
            continue
        if not line.startswith("data:"):
            continue
        data_str = line[5:].strip()
        if not data_str:
            continue
        if data_str.upper() == _TERMINAL:
            break
        try:
            payload = json.loads(data_str)
        except json.JSONDecodeError:
            continue
        if not isinstance(payload, dict):
            continue
        error = _error_message(payload)
        if error:
            raise ProviderStreamError(f"{provider} stream error: {error}")
        if isinstance(payload.get("usage"), dict):
            usage = {
                key: int(value)
                for key, value in payload["usage"].items()
                if isinstance(value, (int, float))
            }
        served_model = str(payload.get("model") or served_model)
        for choice in payload.get("choices") or []:
            if not isinstance(choice, dict):
                continue
            delta = choice.get("delta") or {}
            text = _as_text(delta.get("content"))
            if not text and delta.get("reasoning_content") is not None:
                text = _as_text(delta.get("reasoning_content"))
            if text:
                yield StreamChunk(
                    content=text,
                    model=served_model,
                    provider=provider,
                )
            for position, raw_call in enumerate(delta.get("tool_calls") or []):
                if not isinstance(raw_call, dict):
                    continue
                index = int(raw_call.get("index", position) or 0)
                buffer = buffers.setdefault(
                    index,
                    {"id": "", "type": "function", "function": {"name": "", "arguments": ""}},
                )
                call_id = raw_call.get("id")
                if call_id:
                    buffer["id"] = str(call_id)
                function = raw_call.get("function") or {}
                if function.get("name"):
                    buffer["function"]["name"] = str(function["name"])
                arguments = function.get("arguments")
                if isinstance(arguments, dict):
                    arguments = json.dumps(arguments, separators=(",", ":"))
                if arguments:
                    buffer["function"]["arguments"] += str(arguments)
            if choice.get("finish_reason"):
                finish_reason = str(choice["finish_reason"])

    for index in sorted(buffers):
        call = _normalize_call(buffers[index], index)
        if not call["function"]["name"]:
            continue
        yield StreamChunk(
            type="tool_call",
            tool_calls=[call],
            model=served_model,
            provider=provider,
        )

    yield StreamChunk(
        type="done",
        done=True,
        model=served_model,
        provider=provider,
        usage=usage,
        finish_reason=finish_reason or ("tool_calls" if buffers else "stop"),
    )


async def stream_ollama_ndjson(
    lines: AsyncIterator[str],
    *,
    provider: str,
    model: str,
) -> AsyncIterator[StreamChunk]:
    """Parse Ollama native ``/api/chat`` newline-delimited JSON."""
    served_model = model
    usage: dict[str, int] = {}

    async for raw_line in lines:
        line = (raw_line or "").strip()
        if not line:
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(payload, dict):
            continue
        error = _error_message(payload)
        if error:
            raise ProviderStreamError(f"{provider} stream error: {error}")
        served_model = str(payload.get("model") or served_model)
        message = payload.get("message") or {}
        if not isinstance(message, dict):
            message = {}
        text = _as_text(message.get("content"))
        if text:
            yield StreamChunk(content=text, model=served_model, provider=provider)
        for position, raw_call in enumerate(message.get("tool_calls") or []):
            if isinstance(raw_call, dict):
                yield StreamChunk(
                    type="tool_call",
                    tool_calls=[_normalize_call(raw_call, position)],
                    model=served_model,
                    provider=provider,
                )
        if payload.get("done"):
            prompt_tokens = payload.get("prompt_eval_count")
            completion_tokens = payload.get("eval_count")
            if isinstance(prompt_tokens, int) or isinstance(completion_tokens, int):
                usage = {
                    "prompt_tokens": int(prompt_tokens or 0),
                    "completion_tokens": int(completion_tokens or 0),
                    "total_tokens": int(prompt_tokens or 0) + int(completion_tokens or 0),
                }
            yield StreamChunk(
                type="done",
                done=True,
                model=served_model,
                provider=provider,
                usage=usage,
                finish_reason=str(payload.get("done_reason") or "stop"),
            )
            return

    yield StreamChunk(
        type="done",
        done=True,
        model=served_model,
        provider=provider,
        usage=usage,
        finish_reason="stop",
    )


def collect_text(chunks: Iterable[StreamChunk]) -> str:
    """Join text events, ignoring control events."""
    return "".join(chunk.content for chunk in chunks if chunk.type == "text")
