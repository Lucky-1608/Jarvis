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
from collections.abc import AsyncIterator
from typing import Any

import structlog

from jarvis.config.settings import get_settings
from jarvis.events.bus import Event, EventTypes, get_event_bus
from jarvis.providers.base import (
    AIProvider,
    ChatResponse,
    CircuitBreaker,
    ContextWindowError,
    Message,
    ProviderCapabilities,
    ProviderHealth,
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

logger = structlog.get_logger(__name__)

PROVIDER_REGISTRY: dict[str, type[AIProvider]] = {
    "opencode": OpenCodeProvider,
    "ollama_cloud": OllamaCloudProvider,
    "ollama_gateway": OllamaGatewayProvider,
    "ollama_local": LocalOllamaProvider,
    "openrouter": OpenRouterProvider,
    "nvidia": NvidiaNimProvider,
    "groq": GroqProvider,
    "gemini": GeminiProvider,
    "openai_compat": OpenAICompatibleProvider,
}

PROVIDER_CAPABILITIES: dict[str, ProviderCapabilities] = {
    "ollama_gateway": ProviderCapabilities(reasoning=True, fast=False, vision=True, local=False, max_concurrency=2, rpm_limit=40),
    "ollama_local": ProviderCapabilities(reasoning=True, fast=True, vision=True, embeddings=True, local=True, max_concurrency=2, rpm_limit=120),
    "ollama_cloud": ProviderCapabilities(reasoning=True, fast=True, vision=True, local=False, max_concurrency=4, rpm_limit=40),
    "opencode": ProviderCapabilities(reasoning=True, fast=True, vision=False, local=False, max_concurrency=4, rpm_limit=40),
    "openrouter": ProviderCapabilities(reasoning=True, fast=True, vision=True, local=False, max_concurrency=4, rpm_limit=40),
    "groq": ProviderCapabilities(reasoning=False, fast=True, vision=False, local=False, max_concurrency=4, rpm_limit=40),
    "nvidia": ProviderCapabilities(reasoning=True, fast=True, vision=True, local=False, max_concurrency=4, rpm_limit=40),
    "gemini": ProviderCapabilities(reasoning=True, fast=True, vision=True, local=False, max_concurrency=4, rpm_limit=40),
    "openai_compat": ProviderCapabilities(reasoning=True, fast=True, vision=True, embeddings=True, local=False, max_concurrency=4, rpm_limit=40),
}


class AIRouter:
    """Universal Model Gateway with resilience, capability selection, and telemetry."""

    def __init__(self) -> None:
        settings = get_settings()
        self._primary_name = settings.effective_ai_primary_provider
        self._fallback_names = settings.effective_ai_fallback_providers
        self._default_rpm = max(1, settings.server.rate_limit_rpm)
        self._local_first_privacy = settings.server.local_first_privacy

        self._providers: dict[str, AIProvider] = {}
        self._metrics: dict[str, list[float]] = {}
        self._request_counts: dict[str, int] = {}
        self._error_counts: dict[str, int] = {}
        self._token_totals: dict[str, int] = {}
        self._breakers: dict[str, CircuitBreaker] = {}
        self._rate_limiters: dict[str, SlidingWindowRateLimiter] = {}
        self._semaphores: dict[str, asyncio.Semaphore] = {}
        self._bus = get_event_bus()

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
        self._breakers.setdefault(name, CircuitBreaker(failure_threshold=3, recovery_timeout_s=30.0))
        self._rate_limiters.setdefault(
            name,
            SlidingWindowRateLimiter(max_rpm=min(caps.rpm_limit, self._default_rpm) if not caps.local else caps.rpm_limit),
        )
        self._semaphores.setdefault(name, asyncio.Semaphore(caps.max_concurrency))
        return self._providers[name]

    def get_provider(self, name: str) -> AIProvider | None:
        return self._init_provider(name)

    def register_provider(self, name: str, provider: AIProvider, capabilities: ProviderCapabilities | None = None) -> None:
        """Register a custom provider instance (useful for adapters and deterministic tests)."""
        self._providers[name] = provider
        caps = capabilities or getattr(provider, "capabilities", ProviderCapabilities())
        PROVIDER_CAPABILITIES[name] = caps
        self._metrics.setdefault(name, [])
        self._request_counts.setdefault(name, 0)
        self._error_counts.setdefault(name, 0)
        self._token_totals.setdefault(name, 0)
        self._breakers.setdefault(name, CircuitBreaker(failure_threshold=3, recovery_timeout_s=30.0))
        self._rate_limiters.setdefault(name, SlidingWindowRateLimiter(max_rpm=self._default_rpm))
        self._semaphores.setdefault(name, asyncio.Semaphore(caps.max_concurrency))

    @property
    def primary(self) -> AIProvider:
        provider = self.get_provider(self._primary_name)
        if provider is None:
            raise RuntimeError(f"Primary provider '{self._primary_name}' not available")
        return provider

    @property
    def fallbacks(self) -> list[AIProvider]:
        return [
            p
            for name in self._fallback_names
            if (p := self.get_provider(name)) is not None
        ]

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
                ordered = [p for p in ordered if PROVIDER_CAPABILITIES.get(p.name, ProviderCapabilities()).local]

        if capability:
            cap_key = capability.lower()
            matching = [
                p for p in ordered
                if getattr(PROVIDER_CAPABILITIES.get(p.name, ProviderCapabilities()), cap_key, False)
            ]
            non_matching = [p for p in ordered if p not in matching]
            if cap_key in ("vision", "embeddings"):
                ordered = matching or ordered
            elif cap_key == "fast":
                # Prefer fast providers while keeping primary respected if fast
                ordered = matching + non_matching
        return ordered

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
        privacy_local_only: bool = False,
        user_id: int | None = None,
        correlation_id: str | None = None,
    ) -> ChatResponse:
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
            breaker = self._breakers.setdefault(prov.name, CircuitBreaker())
            limiter = self._rate_limiters.setdefault(prov.name, SlidingWindowRateLimiter(self._default_rpm))
            sem = self._semaphores.setdefault(prov.name, asyncio.Semaphore(4))

            if prov.is_cooling_down():
                logger.info("ai_router.chat.skip_cooling_down", provider=prov.name, remaining_seconds=prov.remaining_cooldown())
                continue
            if not breaker.allow_request():
                logger.info("ai_router.chat.skip_circuit_open", provider=prov.name)
                continue
            if not await limiter.acquire(wait=True, max_wait_s=2.0):
                logger.warning("ai_router.chat.rpm_limit_reached", provider=prov.name)
                last_error = ConnectionError(f"Provider '{prov.name}' reached local RPM cap")
                continue

            self._request_counts[prov.name] = self._request_counts.get(prov.name, 0) + 1
            try:
                await self._bus.publish(Event(
                    type=EventTypes.PROVIDER_SELECTED,
                    data={"provider": prov.name, "model": model or "default", "capability": capability or "chat"},
                    source="ai_router",
                ))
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
                    or (response.usage.get("prompt_tokens", 0) + response.usage.get("completion_tokens", 0))
                )
                self._token_totals[prov.name] = self._token_totals.get(prov.name, 0) + total_tok

                await self._persist_usage(
                    provider=prov.name,
                    model=response.model,
                    capability=capability or "chat",
                    usage=response.usage,
                    latency_ms=response.latency_ms,
                    success=True,
                    user_id=user_id,
                    correlation_id=correlation_id,
                )
                return response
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
        provider: str | None = None,
        capability: str | None = None,
    ) -> AsyncIterator[StreamChunk]:
        providers_to_try = self._select_candidates(provider=provider, capability=capability)

        last_error: Exception | None = None
        context_error: ContextWindowError | None = None
        for prov in providers_to_try:
            if prov is None:
                continue
            breaker = self._breakers.setdefault(prov.name, CircuitBreaker())
            limiter = self._rate_limiters.setdefault(prov.name, SlidingWindowRateLimiter(self._default_rpm))
            if prov.is_cooling_down() or not breaker.allow_request():
                continue
            if not await limiter.acquire(wait=True, max_wait_s=2.0):
                continue

            yielded_any = False
            start = AIProvider._timer()
            self._request_counts[prov.name] = self._request_counts.get(prov.name, 0) + 1
            try:
                await self._bus.publish(Event(
                    type=EventTypes.PROVIDER_SELECTED,
                    data={"provider": prov.name, "model": model or "default", "streaming": True},
                    source="ai_router",
                ))
                async for chunk in prov.chat_stream(
                    messages,
                    model=model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                ):
                    yielded_any = True
                    yield chunk
                breaker.record_success()
                self._metrics.setdefault(prov.name, []).append(AIProvider._timer() - start)
                return
            except Exception as exc:
                last_error = exc
                self._error_counts[prov.name] = self._error_counts.get(prov.name, 0) + 1
                if isinstance(exc, ContextWindowError):
                    context_error = exc
                else:
                    breaker.record_failure()
                logger.warning("ai_router.stream.failed", provider=prov.name, error=str(exc))
                if yielded_any:
                    raise

        if context_error is not None:
            raise context_error
        raise ConnectionError(f"All AI providers failed for streaming. Last error: {last_error}")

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
