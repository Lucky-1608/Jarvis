"""
Jarvis OS - Analytics & Execution Trace Tracker

Tracks LLM token usage, latencies, throughput (tokens/sec), local-vs-cloud
routing mix, and persists lightweight JSONL execution traces.
"""

from __future__ import annotations

import json
import os
import time
from collections import deque
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

logger = structlog.get_logger(__name__)

_LOCAL_PROVIDERS = frozenset({"openvino", "openvino_local", "ollama", "ollama_local", "local"})


@dataclass(frozen=True)
class LLMTraceRecord:
    """Structured telemetry record for a single LLM inference call."""

    timestamp: float
    provider: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    latency_ms: float
    tokens_per_sec: float
    is_local: bool
    energy_joules: float | None = None
    tokens_per_joule: float | None = None


class AnalyticsTracker:
    """Records LLM execution traces in-memory and optionally to JSONL."""

    def __init__(
        self,
        trace_path: Path | None = None,
        max_memory_records: int = 500,
    ) -> None:
        default_path = Path(
            os.environ.get("JARVIS_TRACE_LOG_PATH", "data/traces/llm_traces.jsonl")
        )
        self._trace_path = trace_path or default_path
        self._records: deque[LLMTraceRecord] = deque(maxlen=max_memory_records)

    @staticmethod
    def _is_local_provider(provider: str) -> bool:
        return provider.strip().lower() in _LOCAL_PROVIDERS

    async def record_llm_call(
        self,
        session: AsyncSession | None,
        provider: str,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        latency_ms: float,
        *,
        energy_joules: float | None = None,
        persist: bool = True,
    ) -> LLMTraceRecord:
        """Record an LLM request for telemetry, routing analytics, and trace export."""
        prompt_t = max(0, int(prompt_tokens))
        completion_t = max(0, int(completion_tokens))
        total_tokens = prompt_t + completion_t
        safe_latency_ms = max(0.0, float(latency_ms))
        tps = round((completion_t / (safe_latency_ms / 1000.0)), 2) if safe_latency_ms > 0 else 0.0
        tpj = (
            round(completion_t / energy_joules, 4)
            if energy_joules is not None and energy_joules > 0
            else None
        )

        record = LLMTraceRecord(
            timestamp=time.time(),
            provider=provider,
            model=model,
            prompt_tokens=prompt_t,
            completion_tokens=completion_t,
            total_tokens=total_tokens,
            latency_ms=round(safe_latency_ms, 2),
            tokens_per_sec=tps,
            is_local=self._is_local_provider(provider),
            energy_joules=energy_joules,
            tokens_per_joule=tpj,
        )
        self._records.append(record)

        if persist:
            self._append_jsonl(record)

        logger.info(
            "analytics.llm_call",
            provider=provider,
            model=model,
            total_tokens=total_tokens,
            latency_ms=record.latency_ms,
            tokens_per_sec=tps,
            is_local=record.is_local,
        )
        return record

    def _append_jsonl(self, record: LLMTraceRecord) -> None:
        try:
            self._trace_path.parent.mkdir(parents=True, exist_ok=True)
            with self._trace_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(asdict(record)) + "\n")
        except OSError as exc:
            logger.debug("analytics.trace_write_failed", error=str(exc))

    def recent_traces(self, limit: int = 50) -> list[dict[str, Any]]:
        """Return the most recent in-memory trace records."""
        items = list(self._records)[-max(1, limit) :]
        return [asdict(item) for item in items]

    def summary(self) -> dict[str, Any]:
        """Compute aggregate token, latency, throughput, and local-ratio metrics."""
        records = list(self._records)
        count = len(records)
        if not count:
            return {
                "total_calls": 0,
                "local_calls": 0,
                "cloud_calls": 0,
                "local_ratio": 0.0,
                "total_tokens": 0,
                "avg_latency_ms": 0.0,
                "avg_tokens_per_sec": 0.0,
            }
        local_calls = sum(1 for r in records if r.is_local)
        total_tokens = sum(r.total_tokens for r in records)
        avg_latency = sum(r.latency_ms for r in records) / count
        avg_tps = sum(r.tokens_per_sec for r in records) / count
        return {
            "total_calls": count,
            "local_calls": local_calls,
            "cloud_calls": count - local_calls,
            "local_ratio": round(local_calls / count, 4),
            "total_tokens": total_tokens,
            "avg_latency_ms": round(avg_latency, 2),
            "avg_tokens_per_sec": round(avg_tps, 2),
        }


analytics_tracker = AnalyticsTracker()
