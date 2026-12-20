"""Tests for Phase 6: Bounded Daemon Tool Runner, TraceCollector & LearningOrchestrator."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest

from jarvis.analytics.traces import ExecutionTrace, StepType, TraceCollector, TraceStep, TraceStore
from jarvis.brain.learning_orchestrator import LearningOrchestrator
from jarvis.events.bus import Event, EventBus, EventTypes
from jarvis.executor.bounded_runner import BoundedToolRunner, ToolBackpressureError

# ---------------------------------------------------------------------------
# BoundedToolRunner tests
# ---------------------------------------------------------------------------


def test_bounded_tool_runner_daemon_threads_timeout_and_backpressure() -> None:
    runner = BoundedToolRunner(max_workers=2, max_pending=2, name_prefix="test-tool")
    try:
        gate = threading.Event()
        is_daemon_flags: list[bool] = []

        def slow_block() -> str:
            is_daemon_flags.append(threading.current_thread().daemon)
            gate.wait(timeout=3.0)
            return "done"

        # Occupy both worker threads
        f1 = runner.submit(slow_block)
        f2 = runner.submit(slow_block)
        assert f1 is not None and f2 is not None
        time.sleep(0.05)

        # Fill the bounded pending queue (size=2)
        f3 = runner.submit(lambda: "q1")
        f4 = runner.submit(lambda: "q2")
        assert f3 is not None and f4 is not None

        # Next submission must hit backpressure (None / ToolBackpressureError)
        assert runner.submit(lambda: "overflow") is None
        with pytest.raises(ToolBackpressureError):
            runner.run_sync(lambda: "overflow2", timeout_s=0.1)

        # Thread count never exceeded max_workers
        assert runner.worker_count == 2
        assert all(is_daemon_flags)

        gate.set()
        assert f1.result(timeout=2.0) == "done"
        assert f3.result(timeout=2.0) == "q1"
        assert f4.result(timeout=2.0) == "q2"
    finally:
        runner.shutdown()


@pytest.mark.asyncio
async def test_bounded_tool_runner_async_timeout_no_thread_leak() -> None:
    runner = BoundedToolRunner(max_workers=2, max_pending=4, name_prefix="test-async")
    release = threading.Event()
    try:
        def hung_fn() -> str:
            release.wait(timeout=2.0)
            return "late"

        with pytest.raises(TimeoutError):
            await runner.run_async(hung_fn, timeout_s=0.05)

        # Even after a timeout, pool stays capped at max_workers
        assert runner.worker_count == 2
        release.set()
        assert await runner.run_async(lambda x: x * 2, 21, timeout_s=2.0) == 42
    finally:
        runner.shutdown()


# ---------------------------------------------------------------------------
# TraceCollector & TraceStore tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_trace_collector_captures_all_stages_and_redacts(tmp_path: Path) -> None:
    bus = EventBus()
    store = TraceStore(tmp_path / "traces.db")
    collector = TraceCollector(store=store, bus=bus)
    completed_events: list[Event] = []

    async def on_done(ev: Event) -> None:
        completed_events.append(ev)

    bus.subscribe(EventTypes.TRACE_COMPLETE, on_done)
    collector.start()
    try:
        await bus.publish(
            Event(
                type=EventTypes.INTENT_DETECTED,
                data={"domain": "engineering", "complexity": "tool", "capability": "coding"},
            )
        )
        await bus.publish(
            Event(
                type=EventTypes.MEMORY_RETRIEVED,
                data={"query": "pytest config", "num_results": 3, "backend": "hybrid_rrf"},
            )
        )
        await bus.publish(
            Event(
                type=EventTypes.PROVIDER_SELECTED,
                data={"provider": "gemini", "model": "gemini-flash"},
            )
        )
        await bus.publish(
            Event(
                type=EventTypes.PROVIDER_STREAM_COMPLETED,
                data={
                    "provider": "gemini",
                    "model": "gemini-flash",
                    "latency_ms": 420.0,
                    "cost_usd": 0.0012,
                    "usage": {"prompt_tokens": 120, "completion_tokens": 80, "total_tokens": 200},
                },
            )
        )
        await bus.publish(
            Event(type=EventTypes.TOOL_STARTED, data={"step_id": "0", "tool": "run_tests"})
        )
        await bus.publish(
            Event(
                type=EventTypes.TOOL_COMPLETED,
                data={"step_id": "0", "tool": "run_tests", "success": True, "duration_ms": 150.0},
            )
        )
        await bus.publish(
            Event(
                type=EventTypes.CHAT_EXCHANGE_COMPLETED,
                user_id=1,
                organization_id=1,
                data={
                    "user_text": "Run tests with sk-or-v1-abcdefghijklmnopqrstuvwx",
                    "assistant_text": "All tests passed.",
                    "channel": "cli",
                },
            )
        )
    finally:
        collector.stop()

    assert len(completed_events) == 1
    assert store.count() == 1
    saved = store.list_traces(limit=10)[0]
    step_types = [s.step_type for s in saved.steps]
    assert step_types == [
        StepType.ROUTE,
        StepType.RETRIEVE,
        StepType.GENERATE,
        StepType.TOOL_CALL,
        StepType.RESPOND,
    ]
    assert saved.total_tokens == 200
    assert saved.estimated_cost_usd == pytest.approx(0.0012, rel=1e-4)
    assert "sk-or-v1" not in saved.query  # redacted before saving to traces.db


# ---------------------------------------------------------------------------
# LearningOrchestrator tests
# ---------------------------------------------------------------------------


def test_learning_orchestrator_eval_gate_accepts_and_rejects(tmp_path: Path) -> None:
    store = TraceStore(tmp_path / "traces.db")
    cfg_dir = tmp_path / "opt"

    # Insufficient traces -> skipped
    orch_skip = LearningOrchestrator(trace_store=store, config_dir=cfg_dir, min_traces=3)
    res_skip = orch_skip.run()
    assert res_skip["status"] == "skipped"

    # Seed 4 high-quality traces
    for i in range(4):
        store.save(
            ExecutionTrace(
                query=f"Check build status #{i}",
                provider="gemini",
                model="gemini-flash",
                result="Build green",
                total_latency_seconds=1.2,
                quality_score=0.95,
                steps=[
                    TraceStep(
                        step_type=StepType.TOOL_CALL,
                        input={"tool": "git_status"},
                        output={"success": True},
                    )
                ],
            )
        )

    # 1. Eval gate rejects when improvement < threshold
    orch_reject = LearningOrchestrator(
        trace_store=store,
        config_dir=cfg_dir,
        eval_fn=lambda _cfg: 0.70,  # 0.00 improvement < 0.02
        min_improvement=0.02,
    )
    res_reject = orch_reject.run()
    assert res_reject["status"] == "rejected"
    assert res_reject["accepted"] is False
    assert not orch_reject.active_config_path.exists()

    # 2. Eval gate accepts and writes optimized_profile.json when improvement >= threshold
    orch_accept = LearningOrchestrator(
        trace_store=store,
        config_dir=cfg_dir,
        eval_fn=lambda cfg: 0.85 if cfg.get("preferred_provider") == "gemini" else 0.70,
        min_improvement=0.02,
    )
    res_accept = orch_accept.run()
    assert res_accept["status"] == "applied"
    assert res_accept["accepted"] is True
    assert orch_accept.active_config_path.is_file()
    loaded = orch_accept.load_active_config()
    assert loaded["preferred_provider"] == "gemini"
    assert "git_status" in loaded["top_tools"]
