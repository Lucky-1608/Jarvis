"""
Jarvis OS — Offline Self-Improvement Loop (LearningOrchestrator).

Mines high-quality execution traces from :class:`TraceStore` to propose
prompt and routing configuration improvements, gated by an automated
evaluation check before applying changes to disk.

Triggered offline via ``jarvis optimize``.
"""

from __future__ import annotations

import json
import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

import structlog

from jarvis.analytics.traces import ExecutionTrace, StepType, TraceStore

logger = structlog.get_logger(__name__)


class LearningOrchestrator:
    """Offline trace -> propose -> eval-gate -> apply optimization cycle."""

    def __init__(
        self,
        *,
        trace_store: TraceStore,
        config_dir: Path | str,
        eval_fn: Callable[[dict[str, Any]], float] | None = None,
        min_improvement: float = 0.02,
        min_quality: float = 0.7,
        min_traces: int = 3,
    ) -> None:
        self._store = trace_store
        self._config_dir = Path(config_dir)
        self._eval_fn = eval_fn
        self._min_improvement = float(min_improvement)
        self._min_quality = float(min_quality)
        self._min_traces = max(1, int(min_traces))

    @property
    def active_config_path(self) -> Path:
        return self._config_dir / "optimized_profile.json"

    def load_active_config(self) -> dict[str, Any]:
        if self.active_config_path.is_file():
            try:
                return json.loads(self.active_config_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
        return {
            "version": 0,
            "preferred_provider": "",
            "preferred_model": "",
            "top_tools": [],
            "avg_latency_s": 0.0,
            "prompt_hints": [],
        }

    def mine_traces(
        self, *, agent: str | None = None, limit: int = 500
    ) -> list[ExecutionTrace]:
        """Return high-quality traces meeting ``min_quality``."""
        return self._store.list_traces(
            limit=limit,
            agent=agent,
            min_quality=self._min_quality,
        )

    def propose_config(
        self,
        traces: list[ExecutionTrace],
        current: dict[str, Any],
    ) -> dict[str, Any]:
        """Synthesize a candidate prompt/routing configuration from mined traces."""
        provider_counts: Counter[str] = Counter()
        model_counts: Counter[str] = Counter()
        tool_counts: Counter[str] = Counter()
        tool_failures: Counter[str] = Counter()
        latencies: list[float] = []

        for tr in traces:
            if tr.provider:
                provider_counts[tr.provider] += 1
            if tr.model:
                model_counts[tr.model] += 1
            latencies.append(tr.total_latency_seconds)
            for step in tr.steps:
                if step.step_type == StepType.TOOL_CALL:
                    tname = str(step.input.get("tool") or "").strip()
                    if not tname:
                        continue
                    if step.output.get("success"):
                        tool_counts[tname] += 1
                    else:
                        tool_failures[tname] += 1

        top_provider = (
            provider_counts.most_common(1)[0][0]
            if provider_counts
            else current.get("preferred_provider", "")
        )
        top_model = (
            model_counts.most_common(1)[0][0]
            if model_counts
            else current.get("preferred_model", "")
        )
        top_tools = [name for name, _ in tool_counts.most_common(10)]
        avg_latency = round(sum(latencies) / max(1, len(latencies)), 3)

        hints: list[str] = []
        if top_tools:
            hints.append(
                f"Prioritize high-reliability tools when applicable: {', '.join(top_tools[:5])}."
            )
        if avg_latency > 5.0:
            hints.append(
                "Keep tool plans concise and prefer direct answers when tools are unneeded."
            )
        flaky = [t for t, fails in tool_failures.most_common(3) if fails >= 2]
        if flaky:
            hints.append(
                f"Validate parameters carefully before invoking frequently failing tools: "
                f"{', '.join(flaky)}."
            )

        return {
            "version": int(current.get("version", 0)) + 1,
            "updated_at": time.time(),
            "mined_trace_count": len(traces),
            "preferred_provider": top_provider,
            "preferred_model": top_model,
            "top_tools": top_tools,
            "avg_latency_s": avg_latency,
            "prompt_hints": hints,
        }

    def run(
        self,
        *,
        agent: str | None = None,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        """Execute one gated optimization cycle: mine -> propose -> eval -> apply/reject."""
        summary: dict[str, Any] = {"timestamp": time.time(), "dry_run": dry_run}
        traces = self.mine_traces(agent=agent)
        summary["mined_traces"] = len(traces)

        if len(traces) < self._min_traces:
            summary["status"] = "skipped"
            summary["accepted"] = False
            summary["reason"] = (
                f"Need at least {self._min_traces} high-quality traces "
                f"(found {len(traces)})."
            )
            return summary

        current_cfg = self.load_active_config()
        proposed_cfg = self.propose_config(traces, current_cfg)
        summary["proposed"] = proposed_cfg

        if self._eval_fn is not None:
            baseline = float(self._eval_fn(current_cfg))
            candidate = float(self._eval_fn(proposed_cfg))
            improvement = candidate - baseline
            summary["baseline_score"] = round(baseline, 4)
            summary["candidate_score"] = round(candidate, 4)
            summary["improvement"] = round(improvement, 4)
            if improvement < self._min_improvement:
                summary["status"] = "rejected"
                summary["accepted"] = False
                summary["reason"] = (
                    f"Eval improvement {improvement:.4f} below threshold "
                    f"{self._min_improvement:.4f}"
                )
                return summary

        summary["accepted"] = True
        summary["status"] = "dry_run_passed" if dry_run else "applied"
        if not dry_run:
            self._config_dir.mkdir(parents=True, exist_ok=True)
            self.active_config_path.write_text(
                json.dumps(proposed_cfg, indent=2), encoding="utf-8"
            )
            summary["config_path"] = str(self.active_config_path)
            logger.info(
                "learning_orchestrator.applied",
                version=proposed_cfg["version"],
                traces=len(traces),
            )
        return summary


__all__ = ["LearningOrchestrator"]
