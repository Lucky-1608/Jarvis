"""
Jarvis OS — Universal Model Gateway (AIRouter).

Capabilities:
- Supports Oracle Ollama Gateway, Local Ollama, Ollama Cloud, OpenCode,
  OpenRouter, Groq, NVIDIA NIM, Google Gemini, and generic OpenAI-compatible adapters
- Respects configured primary provider without silent replacement
- Capability-aware model selection (reasoning, fast, vision, embedding)
- Local-model-first privacy ordering when configured
- Per-provider circuit breakers, 40 RPM rate-limit queues, concurrency caps
- Latency, token usage, request count & error tracking (memory + DB persistence)
- Never sends a failed request back to an unavailable/open-circuit provider
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

import structlog

from jarvis.config.settings import get_settings
from jarvis.events.bus import Event, EventTypes, get_event_bus
from jarvis.providers.base import (
    AIProvider,
    BudgetExceededError,
    ChatResponse,
    CircuitBreaker,
    ContextWindowError,
    Message,
    ProviderCapabilities,
    ProviderHealth,
    RequestCancelledError,
    SlidingWindowRateLimiter,
    StreamChunk,
)
from jarvis.providers.gemini import GeminiProvider
from jarvis.providers.groq import GroqProvider
from jarvis.providers.nvidia import NvidiaNimProvider
from jarvis.providers.ollama_cloud import OllamaCloudProvider
from jarvis.providers.ollama_gateway import OllamaGatewayProvider
from jarvis.providers.openai_compat import (
    LocalOllamaProvider,
    OpenAICompatibleProvider,
    OpenRouterProvider,
)
from jarvis.providers.opencode import OpenCodeProvider
from jarvis.providers.openvino_local import OpenVINOLocalProvider
from jarvis.providers.structured import (
    json_schema_response_format,
    validate_structured,
)
from jarvis.router.role_catalog import BudgetGuard, ModelRole, RoleCatalog, RoleEndpoint

logger = structlog.get_logger(__name__)

PROVIDER_REGISTRY: dict[str, type[AIProvider]] = {
    "opencode": OpenCodeProvider,
    "ollama_cloud": OllamaCloudProvider,
    "ollama_gateway": OllamaGatewayProvider,
    "ollama_local": LocalOllamaProvider,
    "openvino_local": OpenVINOLocalProvider,
    "openrouter": OpenRouterProvider,
    "nvidia": NvidiaNimProvider,
    "groq": GroqProvider,
    "gemini": GeminiProvider,
    "openai_compat": OpenAICompatibleProvider,
}

PROVIDER_CAPABILITIES: dict[str, ProviderCapabilities] = {
    "openvino_local": OpenVINOLocalProvider.capabilities,
    "ollama_gateway": ProviderCapabilities(
        reasoning=True,
        coding=True,
        fast=False,
        vision=True,
        local=False,
        max_concurrency=2,
        rpm_limit=40,
    ),
    "ollama_local": ProviderCapabilities(
        reasoning=True,
        coding=True,
        fast=True,
        vision=True,
        embeddings=True,
        local=True,
        max_concurrency=2,
        rpm_limit=120,
    ),
    "ollama_cloud": ProviderCapabilities(
        reasoning=True,
        coding=True,
        fast=True,
        vision=True,
        local=False,
        max_concurrency=4,
        rpm_limit=40,
    ),
    "opencode": ProviderCapabilities(
        reasoning=True,
        coding=True,
        fast=True,
        vision=False,
        local=False,
        max_concurrency=4,
        rpm_limit=40,
    ),
    "openrouter": ProviderCapabilities(
        reasoning=True,
        coding=True,
        fast=True,
        vision=True,
        local=False,
        max_concurrency=4,
        rpm_limit=40,
    ),
    "groq": ProviderCapabilities(
        reasoning=False,
        coding=True,
        fast=True,
        vision=False,
        local=False,
        max_concurrency=4,
        rpm_limit=40,
    ),
    "nvidia": ProviderCapabilities(
        reasoning=True,
        coding=True,
        fast=True,
        vision=True,
        local=False,
        max_concurrency=4,
        rpm_limit=40,
    ),
    "gemini": ProviderCapabilities(
        reasoning=True,
        coding=True,
        fast=True,
        vision=True,
        local=False,
        max_concurrency=4,
        rpm_limit=40,
    ),
    "openai_compat": ProviderCapabilities(
        reasoning=True,
        coding=True,
        fast=True,
        vision=True,
        embeddings=True,
        local=False,
        max_concurrency=4,
        rpm_limit=40,
    ),
}

# Task vocabulary used by callers and specialists. Values are capability flags.
TASK_CAPABILITIES: dict[str, str] = {
    "chat": "chat",
    "conversation": "chat",
    "code": "coding",
    "coding": "coding",
    "debug": "coding",
    "review": "coding",
    "vision": "vision",
    "image": "vision",
    "screenshot": "vision",
    "embedding": "embeddings",
    "embeddings": "embeddings",
    "reasoning": "reasoning",
    "planning": "reasoning",
    "analysis": "reasoning",
    "fast": "fast",
    "summarization": "fast",
    "classification": "fast",
    "tool": "tools",
    "tools": "tools",
}


def capability_for_task(task: str | None) -> str | None:
    """Map a user or specialist task name to a provider capability."""
    if not task:
        return None
    return TASK_CAPABILITIES.get(task.strip().lower(), "chat")


def _parse_rpm_overrides(raw: str) -> dict[str, int]:
    """Parse ``provider=limit`` pairs such as ``groq=30,openrouter=40``."""
    overrides: dict[str, int] = {}
    for item in str(raw or "").replace(";", ",").split(","):
        if "=" not in item:
            continue
        name, _, value = item.partition("=")
        name = name.strip().lower()
        try:
            limit = int(value.strip())
        except ValueError:
            continue
        if name and limit > 0:
            overrides[name] = limit
    return overrides


def _parse_prices(raw: str) -> dict[str, dict[str, float]]:
    """Parse per-1K-token prices from JSON.

    Expected shape: ``{"groq": {"prompt": 0.0001, "completion": 0.0002}}``.
    Invalid entries are ignored so a malformed variable cannot fabricate cost.
    """
    try:
        payload = json.loads(raw) if str(raw or "").strip() else {}
    except json.JSONDecodeError:
        return {}
    if not isinstance(payload, dict):
        return {}
    prices: dict[str, dict[str, float]] = {}
    for provider, entry in payload.items():
        if not isinstance(entry, dict):
            continue
        prompt = entry.get("prompt")
        completion = entry.get("completion")
        if not isinstance(prompt, (int, float)) or not isinstance(completion, (int, float)):
            continue
        if prompt < 0 or completion < 0:
            continue
        prices[str(provider).lower()] = {
            "prompt": float(prompt),
            "completion": float(completion),
        }
    return prices


class AIRouter:
    """Universal Model Gateway with resilience, capability selection, and telemetry."""

    def __init__(self) -> None:
        settings = get_settings()
        self._primary_name = settings.effective_ai_primary_provider
        self._fallback_names = settings.effective_ai_fallback_providers
        self._default_rpm = max(1, settings.server.rate_limit_rpm)
        self._local_first_privacy = settings.server.local_first_privacy
        self._rpm_overrides = _parse_rpm_overrides(settings.provider_rpm_limits)
        self._prices = _parse_prices(settings.provider_prices)

        self._providers: dict[str, AIProvider] = {}
        self._metrics: dict[str, list[float]] = {}
        self._request_counts: dict[str, int] = {}
        self._error_counts: dict[str, int] = {}
        self._token_totals: dict[str, int] = {}
        self._breakers: dict[str, CircuitBreaker] = {}
        self._rate_limiters: dict[str, SlidingWindowRateLimiter] = {}
        self._semaphores: dict[str, asyncio.Semaphore] = {}
        self._bus = get_event_bus()
        self._budget_day: str = datetime.now(UTC).strftime("%Y-%m-%d")
        self._daily_tokens: int = 0
        self._daily_cost_usd: float = 0.0
        self._daily_cost_ceiling_usd: float = float(settings.server.cost_ceiling_usd_daily or 0.0)
        self._role_catalog = RoleCatalog()
        self._budget_guard = BudgetGuard()

        names_to_load = set([self._primary_name] + self._fallback_names)
        if settings.ollama_local.enabled:
            names_to_load.add("ollama_local")
        for name in names_to_load:
            self._init_provider(name)

        logger.info(
            "ai_router.init",
            primary=self._primary_name,
            fallbacks=self._fallback_names,
            providers=list(self._providers.keys()),
            rpm_limit=self._default_rpm,
        )

    def _init_provider(self, name: str) -> AIProvider | None:
        if name in self._providers:
            return self._providers[name]
        if name not in PROVIDER_REGISTRY:
            return None
        self._providers[name] = PROVIDER_REGISTRY[name]()
        caps = PROVIDER_CAPABILITIES.get(name, ProviderCapabilities(rpm_limit=self._default_rpm))
        self._metrics.setdefault(name, [])
        self._request_counts.setdefault(name, 0)
        self._error_counts.setdefault(name, 0)
        self._token_totals.setdefault(name, 0)
        self._breakers.setdefault(
            name, CircuitBreaker(failure_threshold=3, recovery_timeout_s=30.0)
        )
        rpm = self._rpm_overrides.get(name)
        if rpm is None:
            rpm = caps.rpm_limit if caps.local else min(caps.rpm_limit, self._default_rpm)
        self._rate_limiters.setdefault(name, SlidingWindowRateLimiter(max_rpm=rpm))
        self._semaphores.setdefault(name, asyncio.Semaphore(caps.max_concurrency))
        return self._providers[name]

    def get_provider(self, name: str) -> AIProvider | None:
        return self._init_provider(name)

    def register_provider(
        self, name: str, provider: AIProvider, capabilities: ProviderCapabilities | None = None
    ) -> None:
        """Register a custom provider instance (useful for adapters and deterministic tests)."""
        self._providers[name] = provider
        caps = capabilities or getattr(provider, "capabilities", ProviderCapabilities())
        PROVIDER_CAPABILITIES[name] = caps
        self._metrics.setdefault(name, [])
        self._request_counts.setdefault(name, 0)
        self._error_counts.setdefault(name, 0)
        self._token_totals.setdefault(name, 0)
        self._breakers.setdefault(
            name, CircuitBreaker(failure_threshold=3, recovery_timeout_s=30.0)
        )
        self._rate_limiters.setdefault(
            name,
            SlidingWindowRateLimiter(
                max_rpm=self._rpm_overrides.get(
                    name,
                    caps.rpm_limit if caps.local else min(caps.rpm_limit, self._default_rpm),
                )
            ),
        )
        self._semaphores.setdefault(name, asyncio.Semaphore(caps.max_concurrency))

    @property
    def primary(self) -> AIProvider:
        provider = self.get_provider(self._primary_name)
        if provider is None:
            raise RuntimeError(f"Primary provider '{self._primary_name}' not available")
        return provider

    @property
    def fallbacks(self) -> list[AIProvider]:
        return [p for name in self._fallback_names if (p := self.get_provider(name)) is not None]

    @property
    def fallback(self) -> AIProvider | None:
        fb = self.fallbacks
        return fb[0] if fb else None

    def _select_candidates(
        self,
        *,
        provider: str | None = None,
        capability: str | None = None,
        privacy_local_only: bool = False,
    ) -> list[AIProvider]:
        if provider:
            target = self.get_provider(provider)
            if target is None:
                raise ValueError(f"Unknown AI provider: '{provider}'")
            if (
                privacy_local_only
                and not PROVIDER_CAPABILITIES.get(provider, ProviderCapabilities()).local
            ):
                raise PermissionError("Local-only inference cannot target a remote provider")
            return [target]

        ordered: list[AIProvider] = [self.primary] + self.fallbacks
        if self._local_first_privacy or privacy_local_only:
            local_prov = self.get_provider("ollama_local")
            if local_prov is not None and local_prov not in ordered:
                ordered.insert(0, local_prov)
            elif local_prov in ordered:
                ordered.remove(local_prov)
                ordered.insert(0, local_prov)
            if privacy_local_only:
                ordered = [
                    p
                    for p in ordered
                    if PROVIDER_CAPABILITIES.get(p.name, ProviderCapabilities()).local
                ]

        if capability:
            cap_key = capability.lower()
            matching = [
                p
                for p in ordered
                if getattr(
                    PROVIDER_CAPABILITIES.get(p.name, ProviderCapabilities()), cap_key, False
                )
            ]
            non_matching = [p for p in ordered if p not in matching]
            if cap_key in ("vision", "embeddings"):
                ordered = matching or ordered
            elif cap_key == "coding":
                # Prefer coding-capable providers (e.g. opencode / reasoning models)
                opencode_first = [p for p in matching if p.name == "opencode"]
                others = [p for p in matching if p.name != "opencode"]
                ordered = opencode_first + others + non_matching
            elif cap_key in ("fast", "reasoning"):
                # Prefer capability-matched providers while preserving configured primary first if
                # matched
                ordered = matching + non_matching
        return ordered

    def _roll_budget_day(self) -> None:
        today = datetime.now(UTC).strftime("%Y-%m-%d")
        if today != self._budget_day:
            self._budget_day = today
            self._daily_tokens = 0
            self._daily_cost_usd = 0.0

    def _check_budget(self, provider: AIProvider) -> None:
        self._roll_budget_day()
        caps = PROVIDER_CAPABILITIES.get(provider.name, ProviderCapabilities())
        if caps.local:
            return
        if (
            self._daily_cost_ceiling_usd > 0.0
            and self._daily_cost_usd >= self._daily_cost_ceiling_usd
        ):
            raise BudgetExceededError(
                f"Daily model cost ceiling (${self._daily_cost_ceiling_usd:.4f}) exceeded"
            )

    def _estimate_cost(self, provider_name: str, usage: dict[str, int]) -> float:
        """Estimate cost only when the operator configured per-1K prices."""
        prices = self._prices.get(provider_name)
        if not prices:
            return 0.0
        prompt_t = int(usage.get("prompt_tokens", 0) or 0)
        comp_t = int(usage.get("completion_tokens", 0) or 0)
        return round(
            (prompt_t / 1000.0) * prices["prompt"] + (comp_t / 1000.0) * prices["completion"],
            6,
        )

    def _record_budget_usage(self, provider_name: str, usage: dict[str, int]) -> float:
        self._roll_budget_day()
        caps = PROVIDER_CAPABILITIES.get(provider_name, ProviderCapabilities())
        prompt_t = int(usage.get("prompt_tokens", 0) or 0)
        comp_t = int(usage.get("completion_tokens", 0) or 0)
        total_t = int(usage.get("total_tokens", prompt_t + comp_t) or (prompt_t + comp_t))
        self._daily_tokens += total_t
        est_cost = 0.0 if caps.local else self._estimate_cost(provider_name, usage)
        self._daily_cost_usd = round(self._daily_cost_usd + est_cost, 6)
        return est_cost

    def get_budget_status(
        self,
        *,
        session_id: str | None = None,
        user_id: int | str | None = None,
    ) -> dict[str, Any]:
        self._roll_budget_day()
        guard = self._budget_guard.snapshot(session_id=session_id, user_id=user_id)
        return {
            "date": self._budget_day,
            "daily_tokens": self._daily_tokens,
            "daily_cost_usd": self._daily_cost_usd,
            "daily_cost_ceiling_usd": self._daily_cost_ceiling_usd,
            "budget_enforced": self._daily_cost_ceiling_usd > 0.0
            or guard["max_session_micro_usd"] > 0,
            "prices_configured": sorted(self._prices),
            "cost_basis": (
                "operator_configured_per_1k_tokens" if self._prices else "not_configured"
            ),
            "provider_rpm_limits": {
                name: limiter.max_rpm for name, limiter in self._rate_limiters.items()
            },
            **guard,
        }

    async def _persist_usage(
        self,
        *,
        provider: str,
        model: str,
        capability: str,
        usage: dict[str, int],
        latency_ms: float,
        success: bool,
        error_code: str | None = None,
        user_id: int | None = None,
        correlation_id: str | None = None,
        estimated_cost_usd: float = 0.0,
    ) -> None:
        try:
            from jarvis.database.core import AsyncSessionLocal
            from jarvis.database.models import ProviderUsageRecord

            prompt_t = int(usage.get("prompt_tokens", 0) or 0)
            comp_t = int(usage.get("completion_tokens", 0) or 0)
            total_t = int(usage.get("total_tokens", prompt_t + comp_t) or (prompt_t + comp_t))
            async with AsyncSessionLocal() as session:
                session.add(
                    ProviderUsageRecord(
                        user_id=user_id,
                        correlation_id=correlation_id,
                        provider=provider,
                        model=model,
                        capability=capability,
                        prompt_tokens=prompt_t,
                        completion_tokens=comp_t,
                        total_tokens=total_t,
                        latency_ms=round(latency_ms, 2),
                        estimated_cost_usd=round(estimated_cost_usd, 6),
                        success=success,
                        error_code=error_code,
                    )
                )
                await session.commit()
        except Exception:
            pass

    async def chat(
        self,
        messages: list[Message],
        *,
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        tools: list[dict[str, Any]] | None = None,
        response_format: dict[str, Any] | None = None,
        provider: str | None = None,
        capability: str | None = None,
        task: str | None = None,
        privacy_local_only: bool = False,
        user_id: int | None = None,
        correlation_id: str | None = None,
        cancel: asyncio.Event | None = None,
    ) -> ChatResponse:
        capability = capability or capability_for_task(task)
        providers_to_try = self._select_candidates(
            provider=provider,
            capability=capability,
            privacy_local_only=privacy_local_only,
        )

        last_error: Exception | None = None
        context_error: ContextWindowError | None = None
        for prov in providers_to_try:
            if prov is None:
                continue
            if cancel is not None and cancel.is_set():
                raise RequestCancelledError("Model request cancelled by caller")
            breaker = self._breakers.setdefault(prov.name, CircuitBreaker())
            limiter = self._rate_limiters.setdefault(
                prov.name, SlidingWindowRateLimiter(self._default_rpm)
            )
            sem = self._semaphores.setdefault(prov.name, asyncio.Semaphore(4))

            if prov.is_cooling_down():
                logger.info(
                    "ai_router.chat.skip_cooling_down",
                    provider=prov.name,
                    remaining_seconds=prov.remaining_cooldown(),
                )
                continue
            if not breaker.allow_request():
                logger.info("ai_router.chat.skip_circuit_open", provider=prov.name)
                continue
            if not await limiter.acquire(wait=True, max_wait_s=2.0):
                logger.warning("ai_router.chat.rpm_limit_reached", provider=prov.name)
                last_error = ConnectionError(f"Provider '{prov.name}' reached local RPM cap")
                continue
            self._check_budget(prov)

            self._request_counts[prov.name] = self._request_counts.get(prov.name, 0) + 1
            resolved_model = model or getattr(prov, "_default_model", "") or "default"
            try:
                await self._bus.publish(
                    Event(
                        type=EventTypes.PROVIDER_SELECTED,
                        data={
                            "provider": prov.name,
                            "model": resolved_model,
                            "capability": capability or "chat",
                        },
                        source="ai_router",
                    )
                )
                async with sem:
                    response = await prov.chat(
                        messages,
                        model=model,
                        temperature=temperature,
                        max_tokens=max_tokens,
                        tools=tools,
                        response_format=response_format,
                    )
                breaker.record_success()
                prov.reset_cooldown()
                self._metrics.setdefault(prov.name, []).append(response.latency_ms)
                if len(self._metrics[prov.name]) > 100:
                    self._metrics[prov.name] = self._metrics[prov.name][-100:]
                total_tok = int(
                    response.usage.get("total_tokens")
                    or (
                        response.usage.get("prompt_tokens", 0)
                        + response.usage.get("completion_tokens", 0)
                    )
                )
                self._token_totals[prov.name] = self._token_totals.get(prov.name, 0) + total_tok
                estimated_cost = self._record_budget_usage(prov.name, response.usage)

                await self._persist_usage(
                    provider=prov.name,
                    model=response.model,
                    capability=capability or "chat",
                    usage=response.usage,
                    latency_ms=response.latency_ms,
                    success=True,
                    user_id=user_id,
                    correlation_id=correlation_id,
                    estimated_cost_usd=estimated_cost,
                )
                return response
            except RequestCancelledError:
                raise
            except Exception as exc:
                last_error = exc
                self._error_counts[prov.name] = self._error_counts.get(prov.name, 0) + 1
                if isinstance(exc, ContextWindowError):
                    context_error = exc
                else:
                    breaker.record_failure()
                await self._persist_usage(
                    provider=prov.name,
                    model=model or "default",
                    capability=capability or "chat",
                    usage={},
                    latency_ms=0.0,
                    success=False,
                    error_code=type(exc).__name__,
                    user_id=user_id,
                    correlation_id=correlation_id,
                )
                logger.warning("ai_router.chat.failed", provider=prov.name, error=str(exc))

        if context_error is not None:
            raise context_error
        raise ConnectionError(f"All AI providers failed. Last error: {last_error}")

    async def chat_stream(
        self,
        messages: list[Message],
        *,
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        tools: list[dict[str, Any]] | None = None,
        response_format: dict[str, Any] | None = None,
        provider: str | None = None,
        capability: str | None = None,
        task: str | None = None,
        privacy_local_only: bool = False,
        user_id: int | None = None,
        correlation_id: str | None = None,
        cancel: asyncio.Event | None = None,
    ) -> AsyncIterator[StreamChunk]:
        capability = capability or capability_for_task(task)
        providers_to_try = self._select_candidates(
            provider=provider, capability=capability, privacy_local_only=privacy_local_only
        )

        last_error: Exception | None = None
        context_error: ContextWindowError | None = None
        for prov in providers_to_try:
            if prov is None:
                continue
            if cancel is not None and cancel.is_set():
                yield self._cancelled_chunk(prov, model or getattr(prov, "_default_model", ""))
                return
            breaker = self._breakers.setdefault(prov.name, CircuitBreaker())
            limiter = self._rate_limiters.setdefault(
                prov.name, SlidingWindowRateLimiter(self._default_rpm)
            )
            if prov.is_cooling_down() or not breaker.allow_request():
                continue
            if not await limiter.acquire(wait=True, max_wait_s=2.0):
                continue
            self._check_budget(prov)

            yielded_any = False
            done_seen = False
            usage: dict[str, int] = {}
            served_model = model or getattr(prov, "_default_model", "") or "default"
            start = AIProvider._timer()
            self._request_counts[prov.name] = self._request_counts.get(prov.name, 0) + 1
            sem = self._semaphores.setdefault(prov.name, asyncio.Semaphore(4))
            await sem.acquire()
            stream = None
            try:
                if cancel is not None and cancel.is_set():
                    yield self._cancelled_chunk(prov, served_model)
                    return
                stream = prov.chat_stream(
                    messages,
                    model=model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    tools=tools,
                    response_format=response_format,
                )
                await self._bus.publish(
                    Event(
                        type=EventTypes.PROVIDER_SELECTED,
                        data={
                            "provider": prov.name,
                            "model": served_model,
                            "streaming": True,
                            "capability": capability or "chat",
                        },
                        source="ai_router",
                    )
                )
                async for chunk in stream:
                    if chunk.model:
                        served_model = chunk.model
                    if chunk.usage:
                        usage = chunk.usage
                    if chunk.type == "done" or chunk.done:
                        done_seen = True
                    if chunk.type == "text" and chunk.content:
                        yielded_any = True
                    elif chunk.type == "tool_call":
                        yielded_any = True
                    yield chunk
                    if cancel is not None and cancel.is_set() and not chunk.done:
                        # Deliver what already arrived, then stop cleanly. The
                        # terminal event tells the typing queue not to expect
                        # more text from this stream.
                        await stream.aclose()
                        yield self._cancelled_chunk(prov, served_model)
                        return
                breaker.record_success()
                latency_ms = AIProvider._timer() - start
                self._metrics.setdefault(prov.name, []).append(latency_ms)
                if len(self._metrics[prov.name]) > 100:
                    self._metrics[prov.name] = self._metrics[prov.name][-100:]
                total_tok = int(
                    usage.get("total_tokens")
                    or (usage.get("prompt_tokens", 0) + usage.get("completion_tokens", 0))
                )
                self._token_totals[prov.name] = self._token_totals.get(prov.name, 0) + total_tok
                estimated_cost = self._record_budget_usage(prov.name, usage)
                await self._persist_usage(
                    provider=prov.name,
                    model=served_model,
                    capability=capability or "chat",
                    usage=usage,
                    latency_ms=latency_ms,
                    success=True,
                    user_id=user_id,
                    correlation_id=correlation_id,
                    estimated_cost_usd=estimated_cost,
                )
                await self._bus.publish(
                    Event(
                        type=EventTypes.PROVIDER_STREAM_COMPLETED,
                        data={
                            "provider": prov.name,
                            "model": served_model,
                            "usage": usage,
                            "latency_ms": round(latency_ms, 2),
                            "finish_reason": "stop" if not done_seen else "done",
                        },
                        source="ai_router",
                    )
                )
                return
            except (asyncio.CancelledError, GeneratorExit):
                raise
            except Exception as exc:
                last_error = exc
                self._error_counts[prov.name] = self._error_counts.get(prov.name, 0) + 1
                if isinstance(exc, ContextWindowError):
                    context_error = exc
                else:
                    breaker.record_failure()
                await self._persist_usage(
                    provider=prov.name,
                    model=served_model,
                    capability=capability or "chat",
                    usage=usage,
                    latency_ms=AIProvider._timer() - start,
                    success=False,
                    error_code=type(exc).__name__,
                    user_id=user_id,
                    correlation_id=correlation_id,
                )
                logger.warning(
                    "ai_router.stream.failed", provider=prov.name, error_type=type(exc).__name__
                )
                if yielded_any:
                    # Never replay output from a provider that already emitted
                    # tokens or tool calls; a retry would duplicate the answer.
                    raise
            finally:
                try:
                    if stream is not None:
                        await stream.aclose()
                finally:
                    sem.release()

        if context_error is not None:
            raise context_error
        raise ConnectionError(f"All AI providers failed for streaming. Last error: {last_error}")

    @staticmethod
    def _cancelled_chunk(provider: AIProvider, model: str) -> StreamChunk:
        return StreamChunk(
            type="cancelled",
            done=True,
            provider=provider.name,
            model=model,
        )

    async def chat_structured(
        self,
        messages: list[Message],
        schema: dict[str, Any],
        *,
        name: str = "jarvis_response",
        **kwargs: Any,
    ) -> tuple[Any, ChatResponse]:
        """Request JSON, validate it against ``schema`` and return both values."""
        response = await self.chat(
            messages,
            response_format=json_schema_response_format(schema, name=name),
            **kwargs,
        )
        value = validate_structured(
            response.content,
            schema,
            provider=response.provider,
            model=response.model,
        )
        return value, response

    async def embed(self, texts: list[str], *, provider: str | None = None) -> list[list[float]]:
        """Route embedding requests to an embedding-capable provider, else local embeddings."""
        if provider:
            target = self.get_provider(provider)
            if target is None:
                raise ValueError(f"Unknown AI provider: '{provider}'")
            return await target.embed(texts)

        for name in ("ollama_local", "openai_compat"):
            prov = self._providers.get(name)
            if prov is not None and self._breakers.get(name, CircuitBreaker()).allow_request():
                try:
                    return await prov.embed(texts)
                except Exception:
                    continue

        from jarvis.memory.embeddings import embed_texts

        return await asyncio.to_thread(embed_texts, texts)

    async def health_check(self) -> dict[str, ProviderHealth]:
        results: dict[str, ProviderHealth] = {}
        names = list(self._providers.keys())

        async def _check(name: str) -> ProviderHealth:
            try:
                return await asyncio.wait_for(self._providers[name].health_check(), timeout=5.0)
            except Exception as exc:
                return ProviderHealth(name=name, available=False, latency_ms=0.0, error=str(exc))

        health_results = await asyncio.gather(*[_check(n) for n in names])
        for name, res in zip(names, health_results):
            results[name] = res
        return results

    async def discover_models(self) -> dict[str, list[dict[str, Any]]]:
        """Discover live available models from configured providers without fabricating."""
        import httpx

        settings = get_settings()
        discovered: dict[str, list[dict[str, Any]]] = {}

        async def _probe_provider(name: str, prov: AIProvider) -> list[dict[str, Any]]:
            caps = PROVIDER_CAPABILITIES.get(name, ProviderCapabilities())
            configured_model = getattr(prov, "_default_model", "") or getattr(prov, "_model", "")
            models: list[dict[str, Any]] = []
            if configured_model:
                models.append(
                    {
                        "id": configured_model,
                        "source": "configured",
                        "capabilities": {
                            "reasoning": caps.reasoning,
                            "coding": caps.coding,
                            "vision": caps.vision,
                            "embeddings": caps.embeddings,
                            "local": caps.local,
                        },
                    }
                )
            base_url = getattr(prov, "_base_url", "")
            if name == "ollama_local" and settings.ollama_local.enabled:
                url = f"{settings.ollama_local.base_url.rstrip('/')}/api/tags"
                try:
                    async with httpx.AsyncClient(timeout=2.5) as client:
                        resp = await client.get(url)
                        if resp.status_code == 200:
                            for m in resp.json().get("models", []):
                                mid = m.get("name")
                                if mid and not any(x["id"] == mid for x in models):
                                    models.append(
                                        {"id": mid, "source": "ollama_api", "size": m.get("size")}
                                    )
                except Exception:
                    pass
            elif base_url and hasattr(prov, "_headers"):
                try:
                    async with httpx.AsyncClient(timeout=2.5) as client:
                        resp = await client.get(
                            f"{base_url.rstrip('/')}/models", headers=prov._headers()
                        )
                        if resp.status_code == 200:
                            for m in resp.json().get("data", [])[:25]:
                                mid = m.get("id")
                                if mid and not any(x["id"] == mid for x in models):
                                    models.append({"id": mid, "source": "provider_api"})
                except Exception:
                    pass
            return models

        tasks = [_probe_provider(n, p) for n, p in self._providers.items()]
        names = list(self._providers.keys())
        results = await asyncio.gather(*tasks)
        for name, mods in zip(names, results):
            discovered[name] = mods
        return discovered

    def get_capability_matrix(self) -> dict[str, Any]:
        """Describe every registered provider without exposing credentials."""
        settings = get_settings()
        chain = [self._primary_name, *self._fallback_names]
        matrix: dict[str, Any] = {}
        for name, provider_cls in PROVIDER_REGISTRY.items():
            caps = PROVIDER_CAPABILITIES.get(name, ProviderCapabilities())
            cfg = getattr(settings, name, None)
            model = str(getattr(cfg, "model", "") or "").strip()
            base_url = str(getattr(cfg, "base_url", "") or "").strip().rstrip("/")
            if name == "ollama_gateway":
                configured = bool(getattr(cfg, "is_configured", False))
            elif name == "ollama_local":
                configured = bool(getattr(cfg, "enabled", False)) and bool(base_url)
            else:
                configured = bool(
                    str(getattr(cfg, "api_key", "") or "").strip()
                    or str(getattr(cfg, "api_keys", "") or "").strip()
                ) and bool(base_url)
            limiter = self._rate_limiters.get(name)
            matrix[name] = {
                "class": provider_cls.__name__,
                "configured": configured,
                "in_chain": name in chain,
                "loaded": name in self._providers,
                "model": model,
                "endpoint": base_url,
                "rpm_limit": (
                    limiter.max_rpm
                    if limiter is not None
                    else self._rpm_overrides.get(
                        name,
                        caps.rpm_limit if caps.local else min(caps.rpm_limit, self._default_rpm),
                    )
                ),
                "capabilities": {
                    "chat": caps.chat,
                    "reasoning": caps.reasoning,
                    "coding": caps.coding,
                    "fast": caps.fast,
                    "tools": caps.tools,
                    "json_mode": caps.json_mode,
                    "streaming": caps.streaming,
                    "vision": caps.vision,
                    "embeddings": caps.embeddings,
                    "local": caps.local,
                },
            }
        return {
            "primary_provider": self._primary_name,
            "fallback_chain": self._fallback_names,
            "default_rpm": self._default_rpm,
            "pricing_configured": sorted(self._prices),
            "providers": matrix,
        }

    def get_role_catalog(self) -> dict[str, dict[str, Any]]:
        """Return the 5-role routing catalog (speech, brain, decide, motor, verify)."""
        return self._role_catalog.snapshot()

    def set_role_endpoint(self, endpoint: RoleEndpoint) -> None:
        """Override routing/pricing for a specific model role at runtime."""
        self._role_catalog.set_role(endpoint)

    async def chat_for_role(
        self,
        role: ModelRole | str,
        messages: list[Message],
        *,
        session_id: str | None = None,
        user_id: int | None = None,
        **kwargs: Any,
    ) -> ChatResponse:
        """Route a chat completion through the 5-role catalog with micro-USD BudgetGuard."""
        ep = self._role_catalog.resolve(role)
        self._budget_guard.check_budget(session_id=session_id, user_id=user_id)

        target_provider = kwargs.pop("provider", None)
        if target_provider is None and ep.provider and ep.provider in self._providers:
            target_provider = ep.provider
        target_model = kwargs.pop("model", None) or (
            ep.model if target_provider and ep.provider == target_provider else None
        )
        kwargs.setdefault("capability", ep.capability)
        kwargs.setdefault("temperature", ep.temperature)
        kwargs.setdefault("max_tokens", ep.max_tokens)

        response = await self.chat(
            messages,
            provider=target_provider,
            model=target_model,
            user_id=user_id,
            **kwargs,
        )
        usage = response.usage or {}
        prompt_t = int(usage.get("prompt_tokens") or 0)
        comp_t = int(usage.get("completion_tokens") or 0)
        micro_cost = ep.estimate_micro_usd(prompt_t, comp_t)
        self._budget_guard.record_spend(micro_cost, session_id=session_id, user_id=user_id)
        return response

    async def chat_stream_for_role(
        self,
        role: ModelRole | str,
        messages: list[Message],
        *,
        session_id: str | None = None,
        user_id: int | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[StreamChunk]:
        """Stream a completion through the 5-role catalog with micro-USD BudgetGuard."""
        ep = self._role_catalog.resolve(role)
        self._budget_guard.check_budget(session_id=session_id, user_id=user_id)

        target_provider = kwargs.pop("provider", None)
        if target_provider is None and ep.provider and ep.provider in self._providers:
            target_provider = ep.provider
        target_model = kwargs.pop("model", None) or (
            ep.model if target_provider and ep.provider == target_provider else None
        )
        kwargs.setdefault("capability", ep.capability)
        kwargs.setdefault("temperature", ep.temperature)
        kwargs.setdefault("max_tokens", ep.max_tokens)

        final_usage: dict[str, int] = {}
        async for chunk in self.chat_stream(
            messages,
            provider=target_provider,
            model=target_model,
            user_id=user_id,
            **kwargs,
        ):
            if chunk.usage:
                final_usage.update(chunk.usage)
            yield chunk
        prompt_t = int(final_usage.get("prompt_tokens") or 0)
        comp_t = int(final_usage.get("completion_tokens") or 0)
        if prompt_t or comp_t:
            micro_cost = ep.estimate_micro_usd(prompt_t, comp_t)
            self._budget_guard.record_spend(micro_cost, session_id=session_id, user_id=user_id)

    def get_metrics(self) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for name in self._providers:
            samples = self._metrics.get(name, [])
            caps = PROVIDER_CAPABILITIES.get(name, ProviderCapabilities())
            breaker = self._breakers.get(name, CircuitBreaker())
            limiter = self._rate_limiters.get(name)
            entry: dict[str, Any] = {
                "is_primary": name == self._primary_name,
                "in_fallback_chain": name in self._fallback_names,
                "count": len(samples),
                "requests": self._request_counts.get(name, 0),
                "errors": self._error_counts.get(name, 0),
                "tokens": self._token_totals.get(name, 0),
                "circuit_breaker": breaker.snapshot(),
                "rpm_remaining": limiter.remaining() if limiter else None,
                "rpm_limit": limiter.max_rpm if limiter else None,
                "capabilities": {
                    "reasoning": caps.reasoning,
                    "coding": caps.coding,
                    "fast": caps.fast,
                    "vision": caps.vision,
                    "embeddings": caps.embeddings,
                    "tools": caps.tools,
                    "streaming": caps.streaming,
                    "local": caps.local,
                },
            }
            if samples:
                entry.update(
                    {
                        "avg_ms": round(sum(samples) / len(samples), 1),
                        "min_ms": round(min(samples), 1),
                        "max_ms": round(max(samples), 1),
                        "last_ms": round(samples[-1], 1),
                    }
                )
            out[name] = entry
        return out
