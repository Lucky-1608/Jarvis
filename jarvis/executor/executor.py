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
import time
from dataclasses import replace
from typing import Any

import structlog

from jarvis.events.bus import Event, EventTypes, get_event_bus
from jarvis.planner.planner import ExecutionPlan, PlanStep, StepStatus, load_plan, save_plan
from jarvis.providers.base import backoff_delay
from jarvis.security.policy import policy_engine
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

    async def execute_plan(
        self,
        plan: ExecutionPlan,
        *,
        on_step_complete: Any | None = None,
        confirmed: bool = False,
        principal: AuthPrincipal | None = None,
        approval_map: dict[int, str] | None = None,
        persist_checkpoints: bool = False,
        enforce_policy: bool = False,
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
                    if s.status in (StepStatus.PENDING, StepStatus.RUNNING, StepStatus.AWAITING_APPROVAL):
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
            f"{completed_cnt} completed, {failed_cnt} failed, {skipped_cnt} skipped, {awaiting_cnt} awaiting approval."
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
        enforce_policy: bool = False,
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
            payload = {"plan_id": plan.plan_id if plan else None, "step_id": reference,
                       "agent_id": step.agent_id, "tool": step.tool_name, **data}
            if plan and plan.metadata.get("runtime"):
                await self._bus.publish_workflow(
                    plan, kind, f"tool:{reference}:{step.attempts}:{kind}", payload,
                )
            else:
                await self._bus.publish(Event(
                    type=kind, data=payload, source="executor",
                    user_id=principal.user_id if principal else None,
                    organization_id=principal.organization_id if principal else None,
                ))

        if not step.tool_name:
            step.status = StepStatus.COMPLETED
            step.verification_status = "verified"
            step.result = {"note": "Reasoning step completed"}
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

        # Policy enforcement
        if enforce_policy:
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
        elif tool.metadata.dangerous and not confirmed:
            step.status = StepStatus.FAILED
            step.verification_status = "failed_verification"
            step.error = f"Tool '{tool.name}' is dangerous and requires explicit approval."
            return

        # Bounded retry loop (only retry idempotent tools or pre-execution transient errors)
        max_attempts = max(1, (step.max_retries + 1) if tool.metadata.idempotent and not approval_id else 1)
        result = ToolResult(success=False, error="Not executed")
        start = time.perf_counter() * 1000
        retries_done = 0

        for attempt in range(1, max_attempts + 1):
            if (enforce_policy and policy_engine.is_paused) or policy_engine.is_plan_cancelled(plan.plan_id if plan else None) or (
                check_cancelled and await check_cancelled()
            ):
                step.status, step.error = StepStatus.CANCELLED, "Workflow cancelled"
                return
            step.attempts += 1
            if plan and plan.metadata.get("runtime"):
                await emit("executor.tool_dispatched", attempt=step.attempts)
            actor_token = tool_actor.set(principal)
            try:
                result = await asyncio.wait_for(
                    tool.execute(**validated_args),
                    timeout=step.timeout_s or tool.metadata.timeout_s,
                )
                if not isinstance(result, ToolResult):
                    result = ToolResult(success=True, output=result)
                if result.success:
                    break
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
        if enforce_policy and outcome.passed and step.risk_level != "low" and not outcome.independent_check:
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

        tool_call_id = await ToolRegistry.record_execution(
            tool_name=tool.name,
            raw_args=validated_args,
            output_summary=result.output,
            status="success" if step.status == StepStatus.COMPLETED else "failed",
            risk_level=step.risk_level,
            duration_ms=duration_ms,
            retries=retries_done,
            error=step.error,
            plan_id=plan.plan_id if plan else None,
            step_id=reference,
            user_id=principal.user_id if principal else (plan.user_id if plan else None),
            organization_id=principal.organization_id if principal else (plan.organization_id if plan else None),
            correlation_id=correlation_id,
            agent_id=step.agent_id,
        )
        step.evidence_id = tool_call_id

        if step.status == StepStatus.COMPLETED and (tool.metadata.dangerous or enforce_policy):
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
            result.metadata["truth_seal"] = receipt["receipt_id"]
            result.metadata["receipt"] = receipt

        event_type = (
            EventTypes.TOOL_COMPLETED if step.status == StepStatus.COMPLETED else EventTypes.TOOL_FAILED
        )
        await emit(event_type, success=step.status == StepStatus.COMPLETED,
                   verification_status=step.verification_status, tool_call_id=tool_call_id,
                   duration_ms=round(duration_ms, 1))
        if plan and plan.metadata.get("runtime"):
            await emit("verification.completed", status=outcome.status, tool_call_id=tool_call_id,
                       independent_check=outcome.independent_check)
        result.success = step.status == StepStatus.COMPLETED
        result.error = step.error
        result.metadata.update(
            verification_status=outcome.status, independent_verification=outcome.independent_check,
            tool_call_id=tool_call_id, evidence=tool_call_id, risk_level=step.risk_level,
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
        enforce_policy: bool = False,
        target_resource: str = "",
        correlation_id: str | None = None,
    ) -> ToolResult:
        """Execute a single tool cleanly with validation, verification, and policy checks."""
        tool = self._tools.get(tool_name)
        if tool is None:
            return ToolResult(success=False, error=f"Tool '{tool_name}' not found.")
        step = PlanStep(0, f"Run {tool_name}", tool_name, params or {},
                        timeout_s=tool.metadata.timeout_s, max_retries=0)
        result = await self.execute_step(
            step, confirmed=confirmed, principal=principal,
            approval_id=approval_id, enforce_policy=enforce_policy,
            target_resource=target_resource, correlation_id=correlation_id,
        )
        if result is not None:
            return result
        return ToolResult(
            success=step.status == StepStatus.COMPLETED,
            output=step.result, error=step.error,
            untrusted_data=tool.metadata.side_effects == "read_external",
            metadata={
                "requires_confirmation": step.status == StepStatus.AWAITING_APPROVAL,
                "approval_id": step.approval_id,
                "verification_status": step.verification_status,
                "evidence": step.evidence_id,
                "risk_level": step.risk_level,
            },
        )
