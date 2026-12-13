"""Local OpenVINO GenAI inference. Only an operator-configured directory is accepted."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import queue
import threading
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from jarvis.providers.base import (
    AIProvider,
    ChatResponse,
    ContextWindowError,
    Message,
    ProviderCapabilities,
    ProviderHealth,
    StreamChunk,
)


class OpenVINOLocalProvider(AIProvider):
    """One CPU pipeline, a bounded output buffer and cooperative token cancellation."""

    name = "openvino_local"
    capabilities = ProviderCapabilities(
        local=True, tools=False, json_mode=True, max_concurrency=1, rpm_limit=40
    )

    def __init__(self) -> None:
        super().__init__()
        configured = os.getenv("OPENVINO_LLM_PATH", "").strip()
        self._path = Path(configured).resolve() if configured else None
        self._default_model = self._path.name if self._path else ""
        self.timeout_seconds = int(os.getenv("OPENVINO_LLM_TIMEOUT_SECONDS", "180") or "180")
        if not 1 <= self.timeout_seconds <= 300:
            raise ValueError("OPENVINO_LLM_TIMEOUT_SECONDS must be 1 to 300")
        self._pipeline: Any = None
        self._busy = threading.Lock()

    @property
    def busy(self) -> bool:
        return self._busy.locked()

    def _configured(self) -> bool:
        return bool(
            self._path
            and importlib.util.find_spec("openvino_genai")
            and all(
                (self._path / name).is_file()
                for name in (
                    "openvino_model.xml",
                    "openvino_model.bin",
                    "openvino_tokenizer.xml",
                    "openvino_tokenizer.bin",
                    "openvino_detokenizer.bin",
                    "openvino_detokenizer.xml",
                    "config.json",
                )
            )
        )

    async def health_check(self) -> ProviderHealth:
        ready = self._configured()
        return ProviderHealth(
            name=self.name,
            model=self._default_model,
            available=ready,
            error=None if ready else "Install the intel extra and set OPENVINO_LLM_PATH",
        )

    async def chat(self, messages: list[Message], **kwargs: Any) -> ChatResponse:
        start = self._timer()
        parts: list[str] = []
        usage: dict[str, int] = {}
        async for chunk in self.chat_stream(messages, **kwargs):
            parts.append(chunk.content)
            if chunk.done:
                usage = chunk.usage
        return ChatResponse(
            content="".join(parts),
            model=self._default_model,
            provider=self.name,
            usage=usage,
            latency_ms=self._timer() - start,
        )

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
        if not self._configured():
            raise ConnectionError("OpenVINO local model or runtime is missing")
        if model and model not in ("auto", "default", self._default_model):
            raise ValueError("Model is not configured for this OpenVINO endpoint")
        if (
            not messages
            or tools
            or any(
                m.role not in {"system", "user", "assistant"}
                or not isinstance(m.content, str)
                or m.tool_calls
                for m in messages
            )
        ):
            raise ValueError("Local OpenVINO requires a plain text conversation")
        if sum(len(m.content) for m in messages) > 64000:
            raise ContextWindowError("Local input exceeds the character budget")
        if max_tokens < 1:
            raise ValueError("Output budget must be positive")
        schema = None
        if response_format is not None:
            if response_format.get("type") != "json_schema":
                raise ValueError("OpenVINO requires a JSON schema for structured generation")
            schema = response_format["json_schema"]["schema"]
        if self.busy:
            raise ConnectionError("Local inference engine busy")
        deadline = time.monotonic() + self.timeout_seconds
        output: queue.Queue[str] = queue.Queue(maxsize=16)
        stop = threading.Event()
        history = [{"role": m.role, "content": m.content} for m in messages]

        def generate() -> dict[str, int]:
            import openvino_genai as genai

            if not self._busy.acquire(blocking=False):
                raise ConnectionError("Local inference engine busy")
            try:
                if self._pipeline is None:
                    self._pipeline = genai.LLMPipeline(
                        str(self._path), "CPU", INFERENCE_NUM_THREADS=4
                    )
                if stop.is_set():
                    return {}
                tokenizer = self._pipeline.get_tokenizer()
                prompt = tokenizer.apply_chat_template(history, True)
                length = tokenizer.encode(prompt, add_special_tokens=False).input_ids.shape[-1]
                limit = min(max_tokens, 768, 8192 - length)
                if limit < 1:
                    raise ContextWindowError("Input exceeds local model context budget")

                def emit(piece: str) -> Any:
                    while not stop.is_set() and time.monotonic() < deadline:
                        if not piece:
                            return genai.StreamingStatus.RUNNING
                        try:
                            output.put(piece, timeout=0.1)
                            return genai.StreamingStatus.RUNNING
                        except queue.Full:
                            continue
                    return genai.StreamingStatus.CANCEL

                sampling = {"do_sample": False}
                if temperature > 0:
                    sampling = {"do_sample": True, "temperature": float(temperature)}
                if schema is not None:
                    sampling["structured_output_config"] = genai.StructuredOutputConfig(
                        json_schema=json.dumps(schema)
                    )
                result = self._pipeline.generate(
                    genai.ChatHistory(history),
                    max_new_tokens=limit,
                    streamer=emit,
                    repetition_penalty=1.08,
                    **sampling,
                )
                stats = result.perf_metrics
                inputs = int(stats.get_num_input_tokens())
                generated = int(stats.get_num_generated_tokens())
                return {
                    "prompt_tokens": inputs,
                    "completion_tokens": generated,
                    "total_tokens": inputs + generated,
                }
            finally:
                self._busy.release()

        task = asyncio.create_task(asyncio.to_thread(generate))
        try:
            while not task.done() or not output.empty():
                if time.monotonic() >= deadline:
                    raise TimeoutError("Local generation deadline exceeded")
                try:
                    piece = output.get_nowait()
                except queue.Empty:
                    await asyncio.sleep(0.01)
                    continue
                yield StreamChunk(content=piece, provider=self.name, model=self._default_model)
            usage = task.result()
            if time.monotonic() >= deadline:
                raise TimeoutError("Local generation deadline exceeded")
            yield StreamChunk(
                done=True,
                type="done",
                provider=self.name,
                model=self._default_model,
                usage=usage,
                finish_reason="stop",
            )
        finally:
            stop.set()
            if not task.done():
                # A native compile may still be in progress. The lock stays with its worker.
                done, _ = await asyncio.wait({task}, timeout=3)
                if done:
                    task.result()
                else:
                    task.add_done_callback(lambda job: None if job.cancelled() else job.exception())
