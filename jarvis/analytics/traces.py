"""
Jarvis OS — Event-Driven Execution Trace Collector & SQLite Trace Store.

Records structured execution traces (``ROUTE``, ``RETRIEVE``, ``GENERATE``,
``TOOL_CALL``, ``RESPOND``) from ``jarvis/events/bus.py`` with token, latency,
and cost telemetry, scrubbing all persisted payloads through ``redact()``.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

import structlog

from jarvis.events.bus import Event, EventBus, EventTypes, get_event_bus
from jarvis.security.redactor import redact, redact_value

logger = structlog.get_logger(__name__)


class StepType(StrEnum):
    ROUTE = "route"
    RETRIEVE = "retrieve"
    GENERATE = "generate"
    TOOL_CALL = "tool_call"
    RESPOND = "respond"


@dataclass
class TraceStep:
    step_type: StepType
    timestamp: float = field(default_factory=time.time)
    duration_seconds: float = 0.0
    input: dict[str, Any] = field(default_factory=dict)
    output: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "step_type": self.step_type.value,
            "timestamp": self.timestamp,
            "duration_seconds": round(self.duration_seconds, 6),
            "input": redact_value(self.input),
            "output": redact_value(self.output),
            "metadata": redact_value(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TraceStep:
        return cls(
            step_type=StepType(data["step_type"]),
            timestamp=float(data.get("timestamp", 0.0)),
            duration_seconds=float(data.get("duration_seconds", 0.0)),
            input=dict(data.get("input") or {}),
            output=dict(data.get("output") or {}),
            metadata=dict(data.get("metadata") or {}),
        )


@dataclass
class ExecutionTrace:
    query: str
    agent: str = "jarvis_brain"
    model: str = ""
    provider: str = ""
    steps: list[TraceStep] = field(default_factory=list)
    result: str = ""
    started_at: float = field(default_factory=time.time)
    ended_at: float = field(default_factory=time.time)
    total_latency_seconds: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0
    quality_score: float = 1.0
    trace_id: str = field(default_factory=lambda: uuid.uuid4().hex[:16])
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "trace_id": self.trace_id,
            "query": redact(self.query),
            "agent": self.agent,
            "model": self.model,
            "provider": self.provider,
            "steps": [s.to_dict() for s in self.steps],
            "result": redact(self.result),
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "total_latency_seconds": round(self.total_latency_seconds, 6),
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "estimated_cost_usd": round(self.estimated_cost_usd, 6),
            "quality_score": round(self.quality_score, 4),
            "metadata": redact_value(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ExecutionTrace:
        return cls(
            trace_id=str(data.get("trace_id") or uuid.uuid4().hex[:16]),
            query=str(data.get("query") or ""),
            agent=str(data.get("agent") or "jarvis_brain"),
            model=str(data.get("model") or ""),
            provider=str(data.get("provider") or ""),
            steps=[TraceStep.from_dict(s) for s in data.get("steps") or []],
            result=str(data.get("result") or ""),
            started_at=float(data.get("started_at", 0.0)),
            ended_at=float(data.get("ended_at", 0.0)),
            total_latency_seconds=float(data.get("total_latency_seconds", 0.0)),
            prompt_tokens=int(data.get("prompt_tokens", 0)),
            completion_tokens=int(data.get("completion_tokens", 0)),
            total_tokens=int(data.get("total_tokens", 0)),
            estimated_cost_usd=float(data.get("estimated_cost_usd", 0.0)),
            quality_score=float(data.get("quality_score", 1.0)),
            metadata=dict(data.get("metadata") or {}),
        )


class TraceStore:
    """Thread-safe local SQLite store for redacted execution traces."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self._path = Path(db_path) if db_path else Path.home() / ".jarvis" / "traces.db"
        self._lock = threading.Lock()
        self._init_db()

    @property
    def path(self) -> Path:
        return self._path

    def _connect(self) -> sqlite3.Connection:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        return sqlite3.connect(str(self._path), timeout=10)

    def _init_db(self) -> None:
        with self._lock, self._connect() as con:
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS traces (
                    trace_id TEXT PRIMARY KEY,
                    agent TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    quality_score REAL NOT NULL,
                    total_tokens INTEGER NOT NULL,
                    total_latency_seconds REAL NOT NULL,
                    estimated_cost_usd REAL NOT NULL,
                    started_at REAL NOT NULL,
                    payload TEXT NOT NULL
                )
                """
            )

    def save(self, trace: ExecutionTrace) -> str:
        payload = json.dumps(trace.to_dict(), ensure_ascii=False)
        with self._lock, self._connect() as con:
            con.execute(
                """
                INSERT OR REPLACE INTO traces (
                    trace_id, agent, provider, model, quality_score,
                    total_tokens, total_latency_seconds, estimated_cost_usd,
                    started_at, payload
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    trace.trace_id,
                    trace.agent,
                    trace.provider,
                    trace.model,
                    float(trace.quality_score),
                    int(trace.total_tokens),
                    float(trace.total_latency_seconds),
                    float(trace.estimated_cost_usd),
                    float(trace.started_at),
                    payload,
                ),
            )
        return trace.trace_id

    def list_traces(
        self,
        *,
        limit: int = 100,
        agent: str | None = None,
        min_quality: float | None = None,
    ) -> list[ExecutionTrace]:
        clauses: list[str] = []
        params: list[Any] = []
        if agent is not None:
            clauses.append("agent = ?")
            params.append(agent)
        if min_quality is not None:
            clauses.append("quality_score >= ?")
            params.append(float(min_quality))
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT payload FROM traces {where} ORDER BY started_at DESC LIMIT ?"
        params.append(max(1, min(int(limit), 2000)))
        with self._lock, self._connect() as con:
            rows = con.execute(sql, params).fetchall()
        return [ExecutionTrace.from_dict(json.loads(row[0])) for row in rows]

    def get_trace(self, trace_id: str) -> ExecutionTrace | None:
        with self._lock, self._connect() as con:
            row = con.execute(
                "SELECT payload FROM traces WHERE trace_id = ?", (trace_id,)
            ).fetchone()
        return ExecutionTrace.from_dict(json.loads(row[0])) if row else None

    def count(self) -> int:
        with self._lock, self._connect() as con:
            row = con.execute("SELECT COUNT(*) FROM traces").fetchone()
        return int(row[0]) if row else 0

    def clear(self) -> None:
        with self._lock, self._connect() as con:
            con.execute("DELETE FROM traces")


class TraceCollector:
    """Subscribes to Jarvis's EventBus and builds structured ``ExecutionTrace`` records."""

    def __init__(
        self,
        *,
        store: TraceStore | None = None,
        bus: EventBus | None = None,
        agent: str = "jarvis_brain",
    ) -> None:
        self._store = store
        self._bus = bus or get_event_bus()
        self._agent = agent
        self._subscribed = False
        self._steps: list[TraceStep] = []
        self._started_at: float = time.time()
        self._current_provider: str = ""
        self._current_model: str = ""
        self._tool_starts: dict[str, tuple[float, dict[str, Any]]] = {}
        self._last_trace: ExecutionTrace | None = None

    @property
    def last_trace(self) -> ExecutionTrace | None:
        return self._last_trace

    def start(self) -> None:
        if self._subscribed:
            return
        self._reset_buffer()
        self._bus.subscribe(EventTypes.INTENT_DETECTED, self._on_route)
        self._bus.subscribe(EventTypes.MEMORY_RETRIEVED, self._on_retrieve)
        self._bus.subscribe(EventTypes.PROVIDER_SELECTED, self._on_provider_selected)
        self._bus.subscribe(EventTypes.PROVIDER_STREAM_COMPLETED, self._on_generate)
        self._bus.subscribe(EventTypes.TOOL_STARTED, self._on_tool_started)
        self._bus.subscribe(EventTypes.TOOL_COMPLETED, self._on_tool_ended)
        self._bus.subscribe(EventTypes.TOOL_FAILED, self._on_tool_ended)
        self._bus.subscribe(EventTypes.CHAT_EXCHANGE_COMPLETED, self._on_exchange_completed)
        self._subscribed = True

    def stop(self) -> None:
        if not self._subscribed:
            return
        self._bus.unsubscribe(EventTypes.INTENT_DETECTED, self._on_route)
        self._bus.unsubscribe(EventTypes.MEMORY_RETRIEVED, self._on_retrieve)
        self._bus.unsubscribe(EventTypes.PROVIDER_SELECTED, self._on_provider_selected)
        self._bus.unsubscribe(EventTypes.PROVIDER_STREAM_COMPLETED, self._on_generate)
        self._bus.unsubscribe(EventTypes.TOOL_STARTED, self._on_tool_started)
        self._bus.unsubscribe(EventTypes.TOOL_COMPLETED, self._on_tool_ended)
        self._bus.unsubscribe(EventTypes.TOOL_FAILED, self._on_tool_ended)
        self._bus.unsubscribe(EventTypes.CHAT_EXCHANGE_COMPLETED, self._on_exchange_completed)
        self._subscribed = False

    def _reset_buffer(self) -> None:
        self._steps = []
        self._started_at = time.time()
        self._current_provider = ""
        self._current_model = ""
        self._tool_starts.clear()

    async def _on_route(self, event: Event) -> None:
        data = event.data or {}
        if not self._steps:
            self._started_at = event.timestamp
        self._steps.append(
            TraceStep(
                step_type=StepType.ROUTE,
                timestamp=event.timestamp,
                duration_seconds=float(data.get("latency_s", 0.0) or 0.0),
                input={"domain": data.get("domain", ""), "complexity": data.get("complexity", "")},
                output={"capability": data.get("capability", "")},
            )
        )

    async def _on_retrieve(self, event: Event) -> None:
        data = event.data or {}
        if not self._steps:
            self._started_at = event.timestamp
        self._steps.append(
            TraceStep(
                step_type=StepType.RETRIEVE,
                timestamp=event.timestamp,
                duration_seconds=float(data.get("latency_s", 0.0) or 0.0),
                input={"query": str(data.get("query", ""))[:200]},
                output={"num_results": int(data.get("num_results", 0) or 0)},
                metadata={"backend": data.get("backend", "memory")},
            )
        )

    async def _on_provider_selected(self, event: Event) -> None:
        data = event.data or {}
        self._current_provider = str(data.get("provider", self._current_provider))
        self._current_model = str(data.get("model", self._current_model))

    async def _on_generate(self, event: Event) -> None:
        data = event.data or {}
        self._current_provider = str(data.get("provider", self._current_provider))
        self._current_model = str(data.get("model", self._current_model))
        usage = data.get("usage") or {}
        prompt_toks = int(usage.get("prompt_tokens", data.get("prompt_tokens", 0)) or 0)
        comp_toks = int(usage.get("completion_tokens", data.get("completion_tokens", 0)) or 0)
        total_toks = int(
            usage.get("total_tokens", data.get("total_tokens", prompt_toks + comp_toks)) or 0
        )
        duration = float(data.get("latency_s", (data.get("latency_ms", 0.0) or 0.0) / 1000.0))
        self._steps.append(
            TraceStep(
                step_type=StepType.GENERATE,
                timestamp=event.timestamp,
                duration_seconds=max(0.0, duration),
                input={"provider": self._current_provider, "model": self._current_model},
                output={
                    "prompt_tokens": prompt_toks,
                    "completion_tokens": comp_toks,
                    "total_tokens": total_toks,
                    "cost_usd": float(data.get("cost_usd", 0.0) or 0.0),
                },
            )
        )

    async def _on_tool_started(self, event: Event) -> None:
        data = event.data or {}
        key = str(data.get("step_id") or data.get("tool") or "tool")
        self._tool_starts[key] = (event.timestamp, dict(data))

    async def _on_tool_ended(self, event: Event) -> None:
        data = event.data or {}
        key = str(data.get("step_id") or data.get("tool") or "tool")
        start_ts, start_data = self._tool_starts.pop(key, (event.timestamp, {}))
        dur_ms = data.get("duration_ms")
        dur_s = (
            float(dur_ms) / 1000.0
            if dur_ms is not None
            else max(0.0, event.timestamp - start_ts)
        )
        success = event.type == EventTypes.TOOL_COMPLETED and bool(data.get("success", True))
        self._steps.append(
            TraceStep(
                step_type=StepType.TOOL_CALL,
                timestamp=start_ts,
                duration_seconds=dur_s,
                input={"tool": data.get("tool") or start_data.get("tool", "")},
                output={
                    "success": success,
                    "error": data.get("error"),
                    "verification_status": data.get("verification_status"),
                },
            )
        )

    async def _on_exchange_completed(self, event: Event) -> None:
        data = event.data or {}
        ended_at = event.timestamp
        query = str(data.get("user_text") or "")
        result = str(data.get("assistant_text") or "")
        provider = str(data.get("provider") or self._current_provider)
        model = str(data.get("model") or self._current_model)

        self._steps.append(
            TraceStep(
                step_type=StepType.RESPOND,
                timestamp=ended_at,
                duration_seconds=0.0,
                output={"content": result[:1000]},
            )
        )

        prompt_tokens = sum(
            int(s.output.get("prompt_tokens", 0) or 0)
            for s in self._steps
            if s.step_type == StepType.GENERATE
        )
        completion_tokens = sum(
            int(s.output.get("completion_tokens", 0) or 0)
            for s in self._steps
            if s.step_type == StepType.GENERATE
        )
        total_tokens = sum(
            int(s.output.get("total_tokens", 0) or 0)
            for s in self._steps
            if s.step_type == StepType.GENERATE
        )
        total_cost = sum(
            float(s.output.get("cost_usd", 0.0) or 0.0)
            for s in self._steps
            if s.step_type == StepType.GENERATE
        )
        tool_steps = [s for s in self._steps if s.step_type == StepType.TOOL_CALL]
        if tool_steps:
            ok_tools = sum(1 for s in tool_steps if s.output.get("success"))
            quality = ok_tools / len(tool_steps)
        else:
            quality = 1.0 if result.strip() else 0.0

        latency = float(
            data.get("latency_s")
            or sum(s.duration_seconds for s in self._steps)
            or max(0.0, ended_at - self._started_at)
        )

        trace = ExecutionTrace(
            query=query,
            agent=str(data.get("agent") or self._agent),
            model=model,
            provider=provider,
            steps=list(self._steps),
            result=result,
            started_at=self._started_at,
            ended_at=ended_at,
            total_latency_seconds=latency,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            estimated_cost_usd=total_cost,
            quality_score=quality,
            metadata={"channel": data.get("channel", "local")},
        )
        self._last_trace = trace
        self._reset_buffer()

        if self._store is not None:
            try:
                self._store.save(trace)
            except Exception as exc:
                logger.warning("traces.save_failed", error=str(exc))

        await self._bus.publish(
            Event(
                type=EventTypes.TRACE_COMPLETE,
                source="trace_collector",
                user_id=event.user_id,
                organization_id=event.organization_id,
                data={"trace_id": trace.trace_id, "quality_score": trace.quality_score},
            )
        )


__all__ = [
    "ExecutionTrace",
    "StepType",
    "TraceCollector",
    "TraceStep",
    "TraceStore",
]
