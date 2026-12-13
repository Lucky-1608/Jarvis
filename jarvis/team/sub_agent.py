"""
Jarvis OS — Standardized Sub-Agent Runtime with Bounded Policy-Gated Tool Loop.

Every reasoning agent has a standardized `AgentDefinition` containing:
- agent_id, name, description, responsibility, system_instructions
- input_schema, output_schema, capabilities, allowed_tools
- required_permissions, model_tier, timeout_s, token_budget
- max_iterations, memory_scope, error_policy, evaluation_criteria

Tool calls inside any SubAgent execute strictly through `PolicyEngine` and
schema validation — agents cannot grant themselves permissions or loop infinitely.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

import structlog

from jarvis.providers.base import Message
from jarvis.router.ai_router import AIRouter
from jarvis.security.policy import policy_engine
from jarvis.security.prompt_guard import wrap_untrusted_content
from jarvis.server.auth import AuthPrincipal
from jarvis.tools.base import Tool, ToolResult

logger = structlog.get_logger(__name__)


def make_agent_id(name: str) -> str:
    """Produce a URL-safe canonical agent ID (fixes 'UI/UX Agent' -> 'spec_ui_ux_agent')."""
    slug = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    return f"spec_{slug}"


@dataclass
class AgentDefinition:
    """Standardized runtime contract for every reasoning agent."""

    agent_id: str
    name: str
    description: str
    responsibility: str
    system_instructions: str
    input_schema: dict[str, Any] = field(
        default_factory=lambda: {
            "type": "object",
            "properties": {"task": {"type": "string"}},
            "required": ["task"],
        }
    )
    output_schema: dict[str, Any] = field(
        default_factory=lambda: {"type": "object", "properties": {"content": {"type": "string"}}}
    )
    capabilities: list[str] = field(default_factory=list)
    allowed_tools: list[str] = field(default_factory=list)
    required_permissions: list[str] = field(default_factory=list)
    model_tier: str = "reasoning"  # reasoning | fast | vision
    timeout_s: float = 60.0
    token_budget: int = 4096
    max_iterations: int = 4
    memory_scope: str = "user"  # user | project | org | session | none
    error_policy: str = "fail_closed"  # fail_closed | retry_once | escalate
    retry_policy: dict[str, Any] = field(
        default_factory=lambda: {
            "max_retries": 1,
            "backoff_base_s": 0.4,
            "retryable_errors": ["TimeoutError", "ConnectionError"],
        }
    )
    supports_cancellation: bool = True
    verification_strategy: str = "evidence_and_schema_check"
    safety_notice: str = ""
    evaluation_criteria: list[str] = field(
        default_factory=lambda: ["grounded_in_evidence", "respects_policy", "answers_task"]
    )
    logical_roles: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "name": self.name,
            "description": self.description,
            "responsibility": self.responsibility,
            "capabilities": list(self.capabilities),
            "allowed_tools": list(self.allowed_tools),
            "required_permissions": list(self.required_permissions),
            "model_tier": self.model_tier,
            "timeout_s": self.timeout_s,
            "token_budget": self.token_budget,
            "max_iterations": self.max_iterations,
            "memory_scope": self.memory_scope,
            "error_policy": self.error_policy,
            "retry_policy": dict(self.retry_policy),
            "supports_cancellation": self.supports_cancellation,
            "verification_strategy": self.verification_strategy,
            "safety_notice": self.safety_notice,
            "evaluation_criteria": list(self.evaluation_criteria),
            "logical_roles": list(self.logical_roles),
            "input_schema": self.input_schema,
            "output_schema": self.output_schema,
        }


@dataclass
class AgentExecutionResult:
    """Structured result emitted by a SubAgent execution."""

    agent_id: str
    agent_name: str
    content: str
    status: str = (
        "completed"  # completed | awaiting_approval | failed | cancelled | budget_exceeded
    )
    iterations: int = 1
    tokens_used: int = 0
    tool_calls_executed: list[dict[str, Any]] = field(default_factory=list)
    pending_approval_id: str | None = None
    error: str | None = None
    artifacts: dict[str, Any] = field(default_factory=dict)


class SubAgent:
    """Base reasoning agent with standardized definition and bounded policy-gated tool loop."""

    name: str = "BaseSubAgent"
    persona: str = "You are a helpful specialized assistant."
    capabilities: list[str] = []
    model_tier: str = "reasoning"
    max_iterations: int = 4
    timeout_s: float = 60.0
    token_budget: int = 4096
    memory_scope: str = "user"
    logical_roles: list[str] = []
    required_permissions: list[str] = []
    verification_strategy: str = "evidence_and_schema_check"
    safety_notice: str = ""
    input_schema: dict[str, Any] = {
        "type": "object",
        "properties": {"task": {"type": "string"}},
        "required": ["task"],
    }
    output_schema: dict[str, Any] = {
        "type": "object",
        "properties": {
            "content": {"type": "string"},
            "status": {"type": "string"},
            "tool_calls_executed": {"type": "array"},
        },
        "required": ["content", "status"],
    }

    def __init__(
        self,
        name: str | None = None,
        persona: str | None = None,
        router: AIRouter | None = None,
        tools: list[Tool] | None = None,
    ) -> None:
        self.name = name or self.name
        self.persona = persona or self.persona
        self._router = router
        self._tools: list[Tool] = list(tools or [])

    @property
    def agent_id(self) -> str:
        return make_agent_id(self.name)

    def get_definition(self) -> AgentDefinition:
        return AgentDefinition(
            agent_id=self.agent_id,
            name=self.name,
            description=self.persona.splitlines()[0][:200],
            responsibility=self.persona[:400],
            system_instructions=self.persona,
            capabilities=list(self.capabilities) or [make_agent_id(self.name).replace("spec_", "")],
            allowed_tools=[t.name for t in self._tools],
            required_permissions=list(self.required_permissions),
            model_tier=self.model_tier,
            timeout_s=self.timeout_s,
            token_budget=self.token_budget,
            max_iterations=self.max_iterations,
            memory_scope=self.memory_scope,
            verification_strategy=self.verification_strategy,
            safety_notice=self.safety_notice,
            logical_roles=list(self.logical_roles),
            input_schema=dict(self.input_schema),
            output_schema=dict(self.output_schema),
        )

    async def execute_structured(
        self,
        task: str,
        *,
        context: str = "",
        principal: AuthPrincipal | None = None,
        plan_id: str | None = None,
        correlation_id: str | None = None,
        max_iterations: int | None = None,
        approval_map: dict[str, str] | None = None,
        tool_gateway: Callable[[str, dict[str, Any]], Awaitable[ToolResult]] | None = None,
        tool_schemas: list[dict[str, Any]] | None = None,
        token_budget: int | None = None,
        check_cancelled: Callable[[], Awaitable[bool]] | None = None,
    ) -> AgentExecutionResult:
        """Execute a task with bounded tool-calling loop, policy checks, and budget caps."""
        if self._router is None:
            return AgentExecutionResult(
                agent_id=self.agent_id,
                agent_name=self.name,
                content="",
                status="failed",
                error="AI router not attached to sub-agent",
            )

        iter_limit = max(1, min(6, max_iterations or self.max_iterations))
        tool_map = {t.name: t for t in self._tools}
        openai_tools = (
            tool_schemas
            if tool_schemas is not None
            else [t.metadata.to_openai_schema() for t in self._tools]
        ) or None
        allowed_tools = {schema["function"]["name"] for schema in openai_tools or []}
        budget = min(self.token_budget, token_budget or self.token_budget)
        if tool_gateway is None:
            from jarvis.executor.executor import Executor
            from jarvis.tools.registry import ToolRegistry
            from jarvis.verification.verifier import Verifier

            registry = ToolRegistry()
            registry.register_many(list(tool_map.values()))
            executor = Executor(registry, Verifier())

            async def tool_gateway(name: str, args: dict[str, Any]) -> ToolResult:
                return await executor.execute_single_tool(
                    name,
                    args,
                    principal=principal,
                    enforce_policy=True,
                    approval_id=(approval_map or {}).get(name),
                )

        user_prompt = f"{task}\n\nContext:\n{context}" if context else task
        messages: list[Message] = [
            Message(role="system", content=f"You are {self.name}.\n{self.persona}"),
            Message(role="user", content=user_prompt),
        ]

        tokens_used = 0
        executed_calls: list[dict[str, Any]] = []
        last_content = ""
        calls_used = 0

        async def _run_loop() -> AgentExecutionResult:
            nonlocal tokens_used, last_content, calls_used
            for iteration in range(1, iter_limit + 1):
                if (
                    policy_engine.is_plan_cancelled(plan_id)
                    or policy_engine.is_paused
                    or (check_cancelled and await check_cancelled())
                ):
                    return AgentExecutionResult(
                        agent_id=self.agent_id,
                        agent_name=self.name,
                        content=last_content,
                        status="cancelled",
                        iterations=iteration,
                        tokens_used=tokens_used,
                        tool_calls_executed=executed_calls,
                        error="Execution paused or cancelled",
                    )

                # A text-only local specialist can reason about supplied artifacts.
                # It gets no tool schemas, and cannot claim a tool invocation.
                schemas = openai_tools
                if isinstance(self._router, AIRouter) and not any(
                    provider.capabilities.tools
                    for provider in [self._router.primary, *self._router.fallbacks]
                ):
                    schemas = None
                options: dict[str, Any] = {}
                if (
                    isinstance(self._router, AIRouter)
                    and self._router.primary.name == "openvino_local"
                ):
                    options["temperature"] = 0.0
                    if self.name == "Reviewer Agent":
                        from jarvis.providers.structured import json_schema_response_format
                        from jarvis.team.runtime import ReviewDecision

                        options["response_format"] = json_schema_response_format(
                            ReviewDecision.model_json_schema()
                        )
                response = await self._router.chat(
                    messages,
                    tools=schemas,
                    **options,
                    capability=self.model_tier,
                    max_tokens=max(1, budget - tokens_used),
                    user_id=principal.user_id if principal else None,
                    correlation_id=correlation_id,
                )
                tokens_used += int(
                    response.usage.get("total_tokens")
                    or (
                        response.usage.get("prompt_tokens", 0)
                        + response.usage.get("completion_tokens", 0)
                    )
                )
                last_content = response.content or ""
                if not response.usage:
                    tokens_used += max(1, len(last_content) // 3)
                if tokens_used > budget or (response.tool_calls and tokens_used >= budget):
                    break

                if not response.tool_calls:
                    return AgentExecutionResult(
                        agent_id=self.agent_id,
                        agent_name=self.name,
                        content=last_content,
                        status="completed",
                        artifacts={
                            "provider": getattr(response,"provider",""),
                            "model": getattr(response,"model",""),
                        },
                        iterations=iteration,
                        tokens_used=tokens_used,
                        tool_calls_executed=executed_calls,
                    )

                messages.append(
                    Message(
                        role="assistant",
                        content=last_content,
                        tool_calls=response.tool_calls,
                    )
                )

                if calls_used + len(response.tool_calls) > 6:
                    break
                for call in response.tool_calls:
                    calls_used += 1
                    fn = call.get("function") or {}
                    tname = str(fn.get("name") or "")
                    call_id = str(call.get("id") or f"call_{iteration}")
                    raw_args = fn.get("arguments", "{}")
                    if isinstance(raw_args, str):
                        try:
                            parsed_args = json.loads(raw_args) if raw_args.strip() else {}
                        except json.JSONDecodeError:
                            parsed_args = None
                    elif isinstance(raw_args, dict):
                        parsed_args = raw_args
                    else:
                        parsed_args = None

                    if tname not in allowed_tools or not isinstance(parsed_args, dict):
                        err_msg = f"Tool '{tname}' is unavailable or arguments are invalid."
                        executed_calls.append({"tool": tname, "status": "denied", "error": err_msg})
                        messages.append(
                            Message(role="tool", content=err_msg, tool_call_id=call_id, name=tname)
                        )
                        continue

                    t_res = await tool_gateway(tname, parsed_args)
                    if t_res.metadata.get("requires_confirmation"):
                        return AgentExecutionResult(
                            agent_id=self.agent_id,
                            agent_name=self.name,
                            content=t_res.error or "Approval required",
                            status="awaiting_approval",
                            iterations=iteration,
                            tokens_used=tokens_used,
                            tool_calls_executed=executed_calls,
                            pending_approval_id=t_res.metadata.get("approval_id"),
                        )
                    executed_calls.append(
                        {
                            "tool": tname,
                            "status": "success" if t_res.success else "failed",
                            "output_preview": str(t_res.output)[:250] if t_res.output else None,
                            "error": t_res.error,
                            "evidence": t_res.metadata.get("evidence"),
                        }
                    )
                    raw_out = (
                        json.dumps(t_res.output, default=str)
                        if t_res.success
                        else f"Error: {t_res.error}"
                    )
                    safe_out = (
                        wrap_untrusted_content(f"tool:{tname}", raw_out)
                        if t_res.untrusted_data
                        else raw_out
                    )
                    messages.append(
                        Message(role="tool", content=safe_out, tool_call_id=call_id, name=tname)
                    )

            return AgentExecutionResult(
                agent_id=self.agent_id,
                agent_name=self.name,
                content=last_content,
                status="budget_exceeded",
                iterations=iter_limit,
                tokens_used=tokens_used,
                tool_calls_executed=executed_calls,
                error="Specialist turn or token budget exhausted",
            )

        try:
            return await asyncio.wait_for(_run_loop(), timeout=self.timeout_s)
        except TimeoutError:
            return AgentExecutionResult(
                agent_id=self.agent_id,
                agent_name=self.name,
                content=last_content,
                status="failed",
                tokens_used=tokens_used,
                tool_calls_executed=executed_calls,
                error=f"Agent {self.name} timed out after {self.timeout_s}s",
            )
        except Exception as exc:
            logger.error("sub_agent.task_failed", agent=self.name, error_type=type(exc).__name__)
            return AgentExecutionResult(
                agent_id=self.agent_id,
                agent_name=self.name,
                content="",
                status="failed",
                tokens_used=tokens_used,
                tool_calls_executed=executed_calls,
                error=f"Specialist failed ({type(exc).__name__})",
            )

    async def execute_task(self, task: str) -> str:
        """Backward-compatible string interface over `execute_structured()`."""
        res = await self.execute_structured(task)
        if res.status == "failed" and res.error and not res.content:
            return f"Agent {self.name} failed: {res.error}"
        return res.content
