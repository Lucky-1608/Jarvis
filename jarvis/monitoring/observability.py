"""
Jarvis OS — Unified Observability, Controlled Self-Healing & Self-Evaluation (A56).

Collects structured redacted telemetry across:
- CPU, RAM, disk, network & process health (`psutil`)
- Database, provider, queue, agent & tool reliability
- Controlled self-healing (reconnecting cooled providers, purging expired memories)
- Self-evaluation metrics (never modifies production code without tests & human review)
"""

from __future__ import annotations

import platform
from datetime import UTC, datetime
from typing import Any

import psutil
import structlog
from sqlalchemy import desc, select, text

from jarvis.database import core as db_core
from jarvis.database.models import AuditLog, ProviderUsageRecord, ToolCallRecord
from jarvis.security.audit import redact_sensitive_data

logger = structlog.get_logger(__name__)


class ObservabilityService:
    """Aggregates structured redacted execution logs and empirical reliability metrics."""

    async def get_execution_logs(
        self,
        *,
        limit: int = 80,
        user_id: int | None = None,
        is_admin: bool = False,
        organization_id: int | None = None,
        tool_name: str | None = None,
    ) -> dict[str, Any]:
        lim = min(200, max(1, limit))
        async with db_core.AsyncSessionLocal() as db:
            tc_stmt = select(ToolCallRecord).order_by(desc(ToolCallRecord.created_at)).limit(lim)
            pu_stmt = (
                select(ProviderUsageRecord)
                .order_by(desc(ProviderUsageRecord.created_at))
                .limit(lim)
            )
            au_stmt = select(AuditLog).order_by(desc(AuditLog.timestamp)).limit(lim)
            if user_id is None:
                return {"tool_calls": [], "model_calls": [], "audit_events": []}
            tc_stmt = tc_stmt.where(ToolCallRecord.organization_id == organization_id)
            au_stmt = au_stmt.where(AuditLog.organization_id == organization_id)
            # Usage records do not carry an organization, so only return the caller's rows.
            pu_stmt = pu_stmt.where(ProviderUsageRecord.user_id == user_id)
            if not is_admin or organization_id is None:
                tc_stmt = tc_stmt.where(ToolCallRecord.user_id == user_id)
                au_stmt = au_stmt.where(AuditLog.user_id == user_id)
            if tool_name:
                tc_stmt = tc_stmt.where(ToolCallRecord.tool_name == tool_name)

            tool_calls = (await db.scalars(tc_stmt)).all()
            model_calls = (await db.scalars(pu_stmt)).all()
            audit_rows = (await db.scalars(au_stmt)).all()

        return {
            "tool_calls": [
                {
                    "id": r.id,
                    "timestamp": r.created_at.isoformat() if r.created_at else None,
                    "trace_id": r.correlation_id,
                    "execution_id": r.plan_id,
                    "step_id": r.step_id,
                    "agent_id": r.agent_id,
                    "tool_id": r.tool_name,
                    "args": redact_sensitive_data(r.redacted_args or {}),
                    "duration_ms": r.duration_ms,
                    "retries": r.retries,
                    "status": r.status,
                    "risk_level": r.risk_level,
                    "error": redact_sensitive_data(r.error),
                }
                for r in tool_calls
            ],
            "model_calls": [
                {
                    "id": r.id,
                    "timestamp": r.created_at.isoformat() if r.created_at else None,
                    "trace_id": r.correlation_id,
                    "provider": r.provider,
                    "model": r.model,
                    "capability": r.capability,
                    "prompt_tokens": r.prompt_tokens,
                    "completion_tokens": r.completion_tokens,
                    "total_tokens": r.total_tokens,
                    "latency_ms": r.latency_ms,
                    "success": r.success,
                    "error_code": r.error_code,
                }
                for r in model_calls
            ],
            "audit_events": [
                {
                    "id": a.id,
                    "timestamp": a.timestamp.isoformat() if a.timestamp else None,
                    "trace_id": a.correlation_id,
                    "action": a.action,
                    "resource_type": a.resource_type,
                    "resource_id": a.resource_id,
                    "outcome": a.outcome,
                    "details": redact_sensitive_data(a.details or {}),
                }
                for a in audit_rows
            ],
        }

    def get_system_metrics(self) -> dict[str, Any]:
        vm = psutil.virtual_memory()
        disk = psutil.disk_usage(".")
        net = psutil.net_io_counters()
        proc = psutil.Process()
        return {
            "timestamp": datetime.now(UTC).isoformat(),
            "platform": platform.platform(),
            "cpu_percent": psutil.cpu_percent(interval=0.05),
            "cpu_count": psutil.cpu_count(logical=True),
            "memory": {
                "total_gb": round(vm.total / (1024**3), 2),
                "used_gb": round(vm.used / (1024**3), 2),
                "percent": vm.percent,
            },
            "disk": {
                "total_gb": round(disk.total / (1024**3), 2),
                "free_gb": round(disk.free / (1024**3), 2),
                "percent": disk.percent,
            },
            "network": {
                "bytes_sent": getattr(net, "bytes_sent", 0),
                "bytes_recv": getattr(net, "bytes_recv", 0),
            },
            "process": {
                "pid": proc.pid,
                "rss_mb": round(proc.memory_info().rss / (1024**2), 2),
                "threads": proc.num_threads(),
            },
        }


class SelfHealingService:
    """Controlled diagnostics and non-destructive recovery actions."""

    async def diagnose(self, brain: Any = None) -> dict[str, Any]:
        sys_metrics = observability_service.get_system_metrics()
        db_ok = False
        db_err = None
        try:
            async with db_core.AsyncSessionLocal() as db:
                await db.execute(text("SELECT 1"))
            db_ok = True
        except Exception as exc:
            db_err = str(exc)

        recommendations: list[str] = []
        if sys_metrics["memory"]["percent"] > 85:
            recommendations.append(
                "System RAM > 85%; consider reducing parallel worker/model concurrency."
            )
        if sys_metrics["disk"]["percent"] > 90:
            recommendations.append("Disk usage > 90%; rotate old logs or clean worktrees.")
        if not db_ok:
            recommendations.append(f"Database connectivity issue: {db_err}")

        providers_status = {}
        if brain and getattr(brain, "_router", None):
            metrics = brain._router.get_metrics()
            for pname, pdata in metrics.items():
                cb = pdata.get("circuit_breaker", {})
                providers_status[pname] = cb
                if cb.get("state") == "open":
                    recommendations.append(
                        f"Provider '{pname}' circuit breaker is open; "
                        "probe health or switch primary."
                    )

        return {
            "checked_at": datetime.now(UTC).isoformat(),
            "database": {"healthy": db_ok, "error": db_err},
            "system": sys_metrics,
            "providers": providers_status,
            "recommendations": recommendations,
            "healthy": db_ok and sys_metrics["memory"]["percent"] < 95,
        }

    async def heal(self, brain: Any = None) -> dict[str, Any]:
        """Run safe, deterministic recovery operations (never mutates source code)."""
        actions_taken: list[str] = []
        if brain and getattr(brain, "_router", None):
            for pname, prov in brain._router._providers.items():
                breaker = brain._router._breakers.get(pname)
                if breaker and breaker.state == "open":
                    try:
                        h = await prov.health_check()
                        if h.available:
                            breaker.reset()
                            prov.reset_cooldown()
                            actions_taken.append(f"Recovered provider '{pname}' circuit breaker")
                    except Exception:
                        pass
        if brain and getattr(brain, "_memory", None):
            try:
                purged = await brain._memory.purge_expired()
                if purged:
                    actions_taken.append(f"Purged {purged} expired memory records")
            except Exception:
                pass
        return {
            "timestamp": datetime.now(UTC).isoformat(),
            "actions_taken": actions_taken,
            "status": "ok",
        }


class SelfEvaluationEngine:
    """Empirical self-evaluation metrics over agent, tool, and model execution history (A56)."""

    async def evaluate(
        self, *, user_id: int | None = None, organization_id: int | None = None
    ) -> dict[str, Any]:
        from jarvis.memory.experience import experience_engine

        exp_summary = await experience_engine.summarize_performance(
            user_id=user_id, organization_id=organization_id
        )
        async with db_core.AsyncSessionLocal() as db:
            tc_rows = (
                await db.scalars(
                    select(ToolCallRecord).order_by(desc(ToolCallRecord.created_at)).limit(300)
                )
            ).all()
            pu_rows = (
                await db.scalars(
                    select(ProviderUsageRecord)
                    .order_by(desc(ProviderUsageRecord.created_at))
                    .limit(300)
                )
            ).all()

        tc_total = len(tc_rows)
        tc_ok = sum(1 for t in tc_rows if t.status == "success")
        pu_total = len(pu_rows)
        pu_ok = sum(1 for p in pu_rows if p.success)
        avg_model_latency = (
            round(sum(float(p.latency_ms or 0) for p in pu_rows) / pu_total, 2) if pu_total else 0.0
        )

        return {
            "evaluated_at": datetime.now(UTC).isoformat(),
            "tool_reliability": {
                "total_calls": tc_total,
                "success_rate": round(tc_ok / tc_total, 4) if tc_total else 0.0,
            },
            "model_reliability": {
                "total_calls": pu_total,
                "success_rate": round(pu_ok / pu_total, 4) if pu_total else 0.0,
                "avg_latency_ms": avg_model_latency,
            },
            "experience": exp_summary,
            "code_modification_policy": (
                "Any proposed code modification requires passing tests and human approval."
            ),
        }


observability_service = ObservabilityService()
self_healing_service = SelfHealingService()
self_evaluation_engine = SelfEvaluationEngine()
