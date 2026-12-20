"""
Jarvis OS — Unified Production DAG Execution Engine.

Supports:
- DAG validation & parallel execution of independent ready steps
- Central PolicyEngine enforcement & durable approval pausing
- Per-step timeout, bounded retry with backoff, and idempotency safeguards
- Persistent DB checkpoints after every wave & crash recovery (`resume_plan`)
- Cancellation propagation
- Fail-closed verification & durable execution receipts
- Strict truthfulness: a failed step NEVER marks the overall goal completed
"""

from __future__ import annotations

import asyncio
import inspect
import time
from dataclasses import replace
from typing import Any

import structlog

from jarvis.events.bus import Event, EventTypes, get_event_bus
from jarvis.executor.bounded_runner import ToolBackpressureError, bounded_tool_runner
from jarvis.planner.planner import ExecutionPlan, PlanStep, StepStatus, load_plan, save_plan
from jarvis.providers.base import backoff_delay
from jarvis.security.policy import policy_engine
from jarvis.security.redactor import redact, redact_value
from jarvis.security.taint import TaintLabel, TaintSet, auto_detect_taint, propagate_taint
from jarvis.server.auth import AuthPrincipal
from jarvis.tools.base import ToolResult
from jarvis.tools.execution_context import tool_actor
from jarvis.tools.registry import ToolRegistry
from jarvis.verification.truth_seals import TruthSealManager
from jarvis.verification.verifier import Verifier

logger = structlog.get_logger(__name__)


class Executor:
    """DAG-aware, checkpointed, policy-enforced execution engine."""

    def __init__(
        self,
        tool_registry: ToolRegistry,
        verifier: Verifier,
        *,
        max_parallel: int = 4,
    ) -> None:
        self._tools = tool_registry
        self._verifier = verifier
        self._max_parallel = max(1, max_parallel)
        self._bus = get_event_bus()
        self._session_taint: TaintSet = TaintSet()

    @property
    def session_taint(self) -> TaintSet:
        """Current accumulated information-flow taint across tool calls."""
        return self._session_taint

    def reset_taint(self) -> None:
        """Reset accumulated session taint for a fresh conversation or plan."""
        self._session_taint = TaintSet()

    def seed_taint(self, texts: list[str] | None = None, *, labels: TaintSet | None = None) -> None:
        """Seed session taint from prior content or explicit taint labels."""
        taint = labels or TaintSet()
        for item in texts or []:
            if item:
                taint = taint.union(auto_detect_taint(item))
        self._session_taint = self._session_taint.union(taint)

    async def execute_plan(
        self,
        plan: ExecutionPlan,
        *,
        on_step_complete: Any | None = None,
        confirmed: bool = False,
        principal: AuthPrincipal | None = None,
        approval_map: dict[int, str] | None = None,
        persist_checkpoints: bool = False,
        enforce_policy: bool = True,
        untrusted_context: bool = False,
    ) -> ExecutionPlan:
        """Execute DAG waves in dependency order, running independent steps in parallel."""
        plan.validate_dag()
        plan.status = "running"
        if persist_checkpoints:
            await save_plan(plan)

        sem = asyncio.Semaphore(self._max_parallel)

        while True:
            if policy_engine.is_plan_cancelled(plan.plan_id):
                for s in plan.steps:
                    if s.status in (
                        StepStatus.PENDING,
                        StepStatus.RUNNING,
                        StepStatus.AWAITING_APPROVAL,
                    ):
                        s.status = StepStatus.CANCELLED
                        s.error = "Plan cancelled by emergency/user control"
                break

            ready = plan.ready_steps
            if not ready:
                break

            async def _run_one(step: PlanStep) -> None:
                async with sem:
                    step_approval = (approval_map or {}).get(step.id) or step.approval_id
                    await self.execute_step(
                        step,
                        plan=plan,
                        confirmed=confirmed,
                        principal=principal,
                        approval_id=step_approval,
                        enforce_policy=enforce_policy,
                        untrusted_context=untrusted_context,
                    )
                    if on_step_complete:
                        await on_step_complete(step)

            await asyncio.gather(*[_run_one(step) for step in ready])

            # Propagate failures to downstream dependents immediately
            plan.propagate_blocked_dependencies()
            plan.status = plan.compute_status()
            if persist_checkpoints:
                await save_plan(plan)

            # Stop if any step is awaiting approval
            if plan.has_awaiting_approval:
                break

        plan.status = plan.compute_status()
        completed_cnt = sum(1 for s in plan.steps if s.status == StepStatus.COMPLETED)
        failed_cnt = sum(1 for s in plan.steps if s.status == StepStatus.FAILED)
        skipped_cnt = sum(1 for s in plan.steps if s.status == StepStatus.SKIPPED)
        awaiting_cnt = sum(1 for s in plan.steps if s.status == StepStatus.AWAITING_APPROVAL)
        plan.summary = (
            f"Plan '{plan.goal[:80]}' finished with status '{plan.status}': "
            f"{completed_cnt} completed, {failed_cnt} failed, {skipped_cnt} skipped, "
            f"{awaiting_cnt} awaiting approval."
        )
        if persist_checkpoints:
            await save_plan(plan)
        return plan

    async def resume_plan(
        self,
        plan_id: str,
        *,
        principal: AuthPrincipal | None = None,
        approval_map: dict[int, str] | None = None,
        enforce_policy: bool = True,
    ) -> ExecutionPlan:
        """Reload a persisted plan after restart or approval and resume remaining steps."""
        plan = await load_plan(plan_id)
        if plan is None:
            raise KeyError(f"Plan '{plan_id}' not found")

        # Reset interrupted RUNNING or newly approved AWAITING_APPROVAL steps to PENDING
        for step in plan.steps:
            if step.status == StepStatus.RUNNING:
                step.status = StepStatus.PENDING
            elif step.status == StepStatus.AWAITING_APPROVAL and (
                (approval_map and step.id in approval_map) or step.approval_id
            ):
                step.status = StepStatus.PENDING

        return await self.execute_plan(
            plan,
            principal=principal,
            approval_map=approval_map,
            persist_checkpoints=True,
            enforce_policy=enforce_policy,
        )

    async def execute_step(
        self,
        step: PlanStep,
        *,
        plan: ExecutionPlan | None = None,
        confirmed: bool = False,
        principal: AuthPrincipal | None = None,
        approval_id: str | None = None,
        enforce_policy: bool = True,
        untrusted_context: bool = False,
        check_cancelled: Any | None = None,
        reference: str | None = None,
        specialist_read_only: bool = False,
        target_resource: str = "",
        correlation_id: str | None = None,
    ) -> ToolResult | None:
        if policy_engine.is_plan_cancelled(plan.plan_id if plan else None):
            step.status = StepStatus.CANCELLED
            step.error = "Cancelled"
            return

        step.status = StepStatus.RUNNING
        reference = reference or str(step.id)
        correlation_id = plan.correlation_id if plan else correlation_id

        async def emit(kind: str, **data: Any) -> None:
            payload = {
                "plan_id": plan.plan_id if plan else None,
                "step_id": reference,
                "agent_id": step.agent_id,
                "tool": step.tool_name,
                **data,
            }
            if plan and plan.metadata.get("runtime"):
                await self._bus.publish_workflow(
                    plan,
                    kind,
                    f"tool:{reference}:{step.attempts}:{kind}",
                    payload,
                )
            else:
                await self._bus.publish(
                    Event(
                        type=kind,
                        data=payload,
                        source="executor",
                        user_id=principal.user_id if principal else None,
                        organization_id=principal.organization_id if principal else None,
                    )
                )

        if not step.tool_name:
            step.status = StepStatus.FAILED
            step.verification_status = "failed_verification"
            step.error = "Reasoning tasks must run through the unified orchestrator"
            return

        await emit(EventTypes.TOOL_STARTED)

        tool = self._tools.get(step.tool_name)
        if tool is None:
            step.status = StepStatus.FAILED
            step.verification_status = "failed_verification"
            step.error = f"Tool '{step.tool_name}' not found in registry."
            await emit(EventTypes.TOOL_FAILED, error=step.error)
            return

        # Validate parameters against declared schema
        try:
            validated_args = tool.metadata.validate_params(step.tool_params)
        except ValueError as exc:
            step.status = StepStatus.FAILED
            step.verification_status = "failed_verification"
            step.error = f"Invalid parameters: {exc}"
            await emit(EventTypes.TOOL_FAILED, error=step.error)
            return

        from jarvis.automation.desktop.tools import INPUT_TOOLS, snapshot_target_async

        if tool.name in INPUT_TOOLS:
            try:
                from jarvis.config.settings import get_settings

                if get_settings().server.deployment_profile == "public_demo":
                    raise PermissionError("Demo environment")
                if (
                    not principal
                    or principal.user_id != 1
                    or not principal.is_admin
                    or principal.device_id
                ):
                    raise PermissionError("Interactive owner required")
                validated_args["_binding"] = await snapshot_target_async(
                    tool.name, validated_args, principal
                )
            except (RuntimeError, ValueError, OSError, KeyError) as exc:
                step.status = StepStatus.FAILED
                step.error = "Desktop target unavailable or unauthorized"
                step.verification_status = "failed_verification"
                await emit(EventTypes.TOOL_FAILED, error=step.error, reason=type(exc).__name__)
                return ToolResult(success=False, error=step.error, metadata={"denied": True})

        # Keep the legacy keyword for callers. A flag cannot bypass policy.
        decision = await policy_engine.evaluate_tool_call(
            principal=principal,
            tool=tool,
            validated_args=validated_args,
            approval_id=approval_id,
            plan_id=plan.plan_id if plan else None,
            step_id=reference if plan else None,
            target_resource=target_resource,
            untrusted_context=untrusted_context,
            correlation_id=correlation_id,
            create_approval_if_needed=not specialist_read_only,
            taint=self._session_taint,
        )
        step.risk_level = decision.risk_level.value
        if decision.decision == "require_approval":
            if specialist_read_only:
                step.status = StepStatus.FAILED
                step.error = "Protected actions require an explicit approved workflow step."
                await emit(EventTypes.TOOL_FAILED, error=step.error)
                return
            step.status = StepStatus.AWAITING_APPROVAL
            step.approval_id = decision.approval_id
            step.error = decision.reason
            await emit("approval.required", approval_id=step.approval_id)
            return
        if decision.decision == "deny":
            step.status = StepStatus.FAILED
            step.verification_status = "failed_verification"
            step.error = decision.reason
            await emit(EventTypes.TOOL_FAILED, error=step.error)
            return ToolResult(success=False, error=step.error, metadata={"denied": True})
        # Bounded retry loop (only retry idempotent tools or pre-execution transient errors)
        max_attempts = max(
            1, (step.max_retries + 1) if tool.metadata.idempotent and not approval_id else 1
        )
        result = ToolResult(success=False, error="Not executed")
        start = time.perf_counter() * 1000
        retries_done = 0

        for attempt in range(1, max_attempts + 1):
            if (
                policy_engine.is_paused
                or policy_engine.is_plan_cancelled(plan.plan_id if plan else None)
                or (check_cancelled and await check_cancelled())
            ):
                step.status, step.error = StepStatus.CANCELLED, "Workflow cancelled"
                return
            step.attempts += 1
            if plan and plan.metadata.get("runtime"):
                await emit("executor.tool_dispatched", attempt=step.attempts)
            actor_token = tool_actor.set(principal)
            try:
                if tool.name in INPUT_TOOLS and validated_args["_binding"] != (
                    await snapshot_target_async(tool.name, validated_args, principal)
                ):
                    raise RuntimeError("Desktop target changed after approval")
                timeout_s = step.timeout_s or tool.metadata.timeout_s
                if inspect.iscoroutinefunction(tool.execute):
                    result = await asyncio.wait_for(
                        tool.execute(**validated_args),
                        timeout=timeout_s,
                    )
                else:
                    result = await bounded_tool_runner.run_async(
                        tool.execute,
                        timeout_s=timeout_s,
                        **validated_args,
                    )
                if not isinstance(result, ToolResult):
                    result = ToolResult(success=True, output=result)
                if result.success:
                    break
            except ToolBackpressureError as exc:
                result = ToolResult(
                    success=False,
                    error=f"Tool '{tool.name}' rejected under backpressure: {exc}",
                )
            except TimeoutError:
                result = ToolResult(
                    success=False,
                    error=f"Tool '{tool.name}' timed out after {step.timeout_s}s",
                )
            except Exception as exc:
                result = ToolResult(success=False, error=f"Unexpected error: {exc}")
                logger.exception("executor.tool_exception", tool=step.tool_name)
            finally:
                tool_actor.reset(actor_token)

            if attempt < max_attempts:
                retries_done += 1
                await asyncio.sleep(backoff_delay(attempt, base=0.1, cap=1.0))

        duration_ms = time.perf_counter() * 1000 - start
        outcome = await self._verifier.evaluate_tool_result(tool, result)
        if outcome.passed and step.risk_level != "low" and not outcome.independent_check:
            outcome = replace(outcome, status="unverified")
        step.verification_status = outcome.status

        if result.success and outcome.passed:
            step.status = StepStatus.COMPLETED
            step.result = result.output
            step.error = None
        else:
            step.status = StepStatus.FAILED
            step.error = result.error or outcome.warning or "Verification failed"
            step.result = result.output

        # Propagate taint from tool output into the session taint set
        output_text = "" if result.output is None else str(result.output)
        step_taint = propagate_taint(self._session_taint, output_text)
        if tool.metadata.side_effects == "read_external":
            step_taint = step_taint.union(TaintSet.from_labels(TaintLabel.EXTERNAL))
        self._session_taint = step_taint
        result.metadata["taint"] = step_taint.to_list()
        redacted_output = redact_value(result.output)
        redacted_error = redact(step.error) if step.error else step.error

        tool_call_id = await ToolRegistry.record_execution(
            tool_name=tool.name,
            raw_args=redact_value(validated_args),
            output_summary=redacted_output,
            status="success" if step.status == StepStatus.COMPLETED else "failed",
            risk_level=step.risk_level,
            duration_ms=duration_ms,
            retries=retries_done,
            error=redacted_error,
            plan_id=plan.plan_id if plan else None,
            step_id=reference,
            user_id=principal.user_id if principal else (plan.user_id if plan else None),
            organization_id=principal.organization_id
            if principal
            else (plan.organization_id if plan else None),
            correlation_id=correlation_id,
            agent_id=step.agent_id,
        )
        # The shared inspector can operate best-effort. Only expose a durable ID.
        try:
            from jarvis.database.core import AsyncSessionLocal
            from jarvis.database.models import ToolCallRecord

            async with AsyncSessionLocal() as db:
                recorded = await db.get(ToolCallRecord, tool_call_id)
        except Exception as exc:
            logger.error("executor.evidence_unavailable", error_type=type(exc).__name__)
            recorded = None
        if recorded is None:
            step.evidence_id = None
            step.status = StepStatus.FAILED
            step.error = "Tool record unavailable. Inspect the target before any retry."
            step.verification_status = "unverified"
            await emit(EventTypes.TOOL_FAILED, error=step.error)
            return ToolResult(
                success=False, error=step.error, metadata={"verification_status": "unverified"}
            )
        step.evidence_id = tool_call_id

        if step.status == StepStatus.COMPLETED:
            receipt = await TruthSealManager.persist_receipt(
                action_type=tool.name,
                parameters=validated_args,
                result=result.output,
                status=outcome.status,
                independent_check=outcome.independent_check,
                plan_id=plan.plan_id if plan else None,
                tool_call_id=tool_call_id,
                user_id=principal.user_id if principal else (plan.user_id if plan else None),
                correlation_id=correlation_id,
            )
            if not receipt["receipt_id"]:
                step.verification_status = "unverified"
                step.status = StepStatus.FAILED
                step.error = "Receipt unavailable. Inspect the target before any retry."
                await emit(EventTypes.TOOL_FAILED, error=step.error)
                return ToolResult(
                    success=False,
                    error=step.error,
                    metadata={
                        "verification_status": "unverified",
                        "tool_call_id": tool_call_id,
                    },
                )
            result.metadata["truth_seal"] = receipt["receipt_id"]
            result.metadata["receipt"] = receipt

        event_type = (
            EventTypes.TOOL_COMPLETED
            if step.status == StepStatus.COMPLETED
            else EventTypes.TOOL_FAILED
        )
        await emit(
            event_type,
            success=step.status == StepStatus.COMPLETED,
            verification_status=step.verification_status,
            tool_call_id=tool_call_id,
            duration_ms=round(duration_ms, 1),
        )
        if plan and plan.metadata.get("runtime"):
            await emit(
                "verification.completed",
                status=outcome.status,
                tool_call_id=tool_call_id,
                independent_check=outcome.independent_check,
            )
        result.success = step.status == StepStatus.COMPLETED
        result.error = step.error
        result.metadata.update(
            verification_status=outcome.status,
            independent_verification=outcome.independent_check,
            tool_call_id=tool_call_id,
            evidence=tool_call_id,
            risk_level=step.risk_level,
        )
        return result

    async def execute_single_tool(
        self,
        tool_name: str,
        params: dict[str, Any] | None = None,
        *,
        confirmed: bool = False,
        principal: AuthPrincipal | None = None,
        approval_id: str | None = None,
        enforce_policy: bool = True,
        target_resource: str = "",
        correlation_id: str | None = None,
    ) -> ToolResult:
        """Execute a single tool cleanly with validation, verification, and policy checks."""
        tool = self._tools.get(tool_name)
        if tool is None:
            return ToolResult(success=False, error=f"Tool '{tool_name}' not found.")
        step = PlanStep(
            0,
            f"Run {tool_name}",
            tool_name,
            params or {},
            timeout_s=tool.metadata.timeout_s,
            max_retries=0,
        )
        result = await self.execute_step(
            step,
            confirmed=confirmed,
            principal=principal,
            approval_id=approval_id,
            enforce_policy=enforce_policy,
            target_resource=target_resource,
            correlation_id=correlation_id,
        )
        if result is not None:
            return result
        return ToolResult(
            success=step.status == StepStatus.COMPLETED,
            output=step.result,
            error=step.error,
            untrusted_data=tool.metadata.side_effects == "read_external",
            metadata={
                "requires_confirmation": step.status == StepStatus.AWAITING_APPROVAL,
                "approval_id": step.approval_id,
                "verification_status": step.verification_status,
                "evidence": step.evidence_id,
                "risk_level": step.risk_level,
            },
        )
