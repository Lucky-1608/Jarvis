"""Tests for AnalyticsTracker execution trace and telemetry aggregation."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from jarvis.analytics.tracker import AnalyticsTracker


@pytest.mark.asyncio
async def test_analytics_tracker_records_and_summarizes(tmp_path: Path) -> None:
    trace_file = tmp_path / "traces" / "llm_traces.jsonl"
    tracker = AnalyticsTracker(trace_path=trace_file, max_memory_records=10)

    r1 = await tracker.record_llm_call(
        None,
        provider="ollama",
        model="qwen2.5:7b",
        prompt_tokens=100,
        completion_tokens=50,
        latency_ms=500.0,
        energy_joules=10.0,
    )
    r2 = await tracker.record_llm_call(
        None,
        provider="gemini",
        model="gemini-2.5-flash",
        prompt_tokens=200,
        completion_tokens=100,
        latency_ms=1000.0,
    )

    assert r1.is_local is True
    assert r1.tokens_per_sec == 100.0
    assert r1.tokens_per_joule == 5.0
    assert r2.is_local is False
    assert r2.tokens_per_sec == 100.0

    summary = tracker.summary()
    assert summary["total_calls"] == 2
    assert summary["local_calls"] == 1
    assert summary["cloud_calls"] == 1
    assert summary["local_ratio"] == 0.5
    assert summary["total_tokens"] == 450
    assert summary["avg_latency_ms"] == 750.0
    assert summary["avg_tokens_per_sec"] == 100.0

    lines = trace_file.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["provider"] == "ollama"
