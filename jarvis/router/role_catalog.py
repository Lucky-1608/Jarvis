"""
Jarvis OS — 5-Role Model Catalog & Micro-USD Session BudgetGuard.

Decouples AI inference into 5 independent roles (inspired by DeskDive `catalog.rs`)
so an Azure-hosted Jarvis backend can map each stage to the fastest/cheapest endpoint:
- ``speech`` : STT/TTS (Azure AI Speech or Azure OpenAI Whisper)
- ``brain``  : Primary reasoning, planning, and user responses
- ``decide`` : Fast risk/routing/tool-selection classifier
- ``motor``  : Low-latency streaming UI Pilot action generator
- ``verify`` : Post-action visual/output verification

Enforces integer micro-USD (1 USD = 1_000_000 micro-USD) per-session and
per-user-daily caps via ``BudgetGuard`` so runaway loops cannot spike cloud bills.
"""

from __future__ import annotations

import os
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from jarvis.providers.base import BudgetExceededError

MICRO_USD_PER_USD = 1_000_000


class ModelRole(StrEnum):
    """Five decoupled model roles for cloud-hosted agent execution."""

    SPEECH = "speech"
    BRAIN = "brain"
    DECIDE = "decide"
    MOTOR = "motor"
    VERIFY = "verify"


@dataclass(frozen=True)
class RoleEndpoint:
    """Routing and pricing specification for a single model role."""

    role: ModelRole
    provider: str | None = None
    model: str | None = None
    capability: str = "chat"
    temperature: float = 0.2
    max_tokens: int = 2048
    timeout_s: float = 45.0
    prompt_micro_usd_per_1k: int = 150  # $0.00015 / 1K prompt tokens default
    completion_micro_usd_per_1k: int = 600  # $0.00060 / 1K completion tokens default

    def estimate_micro_usd(self, prompt_tokens: int, completion_tokens: int) -> int:
        p = max(0, int(prompt_tokens))
        c = max(0, int(completion_tokens))
        prompt_cost = (p * self.prompt_micro_usd_per_1k + 999) // 1000
        comp_cost = (c * self.completion_micro_usd_per_1k + 999) // 1000
        return prompt_cost + comp_cost

    def to_dict(self) -> dict[str, Any]:
        return {
            "role": self.role.value,
            "provider": self.provider or "auto",
            "model": self.model or "default",
            "capability": self.capability,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "timeout_s": self.timeout_s,
            "prompt_micro_usd_per_1k": self.prompt_micro_usd_per_1k,
            "completion_micro_usd_per_1k": self.completion_micro_usd_per_1k,
        }


def _parse_role_spec(raw: str) -> tuple[str | None, str | None]:
    """Parse ``provider:model`` or ``provider`` environment overrides."""
    cleaned = str(raw or "").strip()
    if not cleaned:
        return None, None
    if ":" in cleaned:
        prov, _, model = cleaned.partition(":")
        return prov.strip().lower() or None, model.strip() or None
    return cleaned.lower(), None


def _default_role_endpoints() -> dict[ModelRole, RoleEndpoint]:
    defaults: dict[ModelRole, RoleEndpoint] = {
        ModelRole.SPEECH: RoleEndpoint(
            role=ModelRole.SPEECH,
            provider="azure_speech",
            model=os.getenv("AZURE_OPENAI_WHISPER_DEPLOYMENT") or "whisper",
            capability="fast",
            temperature=0.0,
            max_tokens=512,
            timeout_s=20.0,
            prompt_micro_usd_per_1k=100,
            completion_micro_usd_per_1k=100,
        ),
        ModelRole.BRAIN: RoleEndpoint(
            role=ModelRole.BRAIN,
            capability="reasoning",
            temperature=0.3,
            max_tokens=4096,
            timeout_s=60.0,
            prompt_micro_usd_per_1k=500,
            completion_micro_usd_per_1k=1500,
        ),
        ModelRole.DECIDE: RoleEndpoint(
            role=ModelRole.DECIDE,
            capability="fast",
            temperature=0.0,
            max_tokens=256,
            timeout_s=15.0,
            prompt_micro_usd_per_1k=100,
            completion_micro_usd_per_1k=300,
        ),
        ModelRole.MOTOR: RoleEndpoint(
            role=ModelRole.MOTOR,
            capability="vision",
            temperature=0.1,
            max_tokens=512,
            timeout_s=20.0,
            prompt_micro_usd_per_1k=250,
            completion_micro_usd_per_1k=750,
        ),
        ModelRole.VERIFY: RoleEndpoint(
            role=ModelRole.VERIFY,
            capability="fast",
            temperature=0.0,
            max_tokens=384,
            timeout_s=15.0,
            prompt_micro_usd_per_1k=100,
            completion_micro_usd_per_1k=300,
        ),
    }

    env_map = {
        ModelRole.SPEECH: "JARVIS_ROLE_SPEECH",
        ModelRole.BRAIN: "JARVIS_ROLE_BRAIN",
        ModelRole.DECIDE: "JARVIS_ROLE_DECIDE",
        ModelRole.MOTOR: "JARVIS_ROLE_MOTOR",
        ModelRole.VERIFY: "JARVIS_ROLE_VERIFY",
    }
    for role, env_key in env_map.items():
        raw = os.getenv(env_key, "")
        prov, model = _parse_role_spec(raw)
        if prov or model:
            base = defaults[role]
            defaults[role] = RoleEndpoint(
                role=role,
                provider=prov or base.provider,
                model=model or base.model,
                capability=base.capability,
                temperature=base.temperature,
                max_tokens=base.max_tokens,
                timeout_s=base.timeout_s,
                prompt_micro_usd_per_1k=base.prompt_micro_usd_per_1k,
                completion_micro_usd_per_1k=base.completion_micro_usd_per_1k,
            )
    return defaults


class RoleCatalog:
    """5-role routing catalog mapping each agent role to its endpoint config."""

    def __init__(self, endpoints: dict[ModelRole, RoleEndpoint] | None = None) -> None:
        self._endpoints: dict[ModelRole, RoleEndpoint] = (
            dict(endpoints) if endpoints is not None else _default_role_endpoints()
        )

    def resolve(self, role: ModelRole | str) -> RoleEndpoint:
        key = role if isinstance(role, ModelRole) else ModelRole(str(role).strip().lower())
        return self._endpoints[key]

    def set_role(self, endpoint: RoleEndpoint) -> None:
        self._endpoints[endpoint.role] = endpoint

    def snapshot(self) -> dict[str, dict[str, Any]]:
        return {role.value: ep.to_dict() for role, ep in self._endpoints.items()}


class BudgetGuard:
    """Thread-safe integer micro-USD cost guard per session and per user-day.

    Defaults:
    - ``JARVIS_MAX_SESSION_MICRO_USD``: 2_000_000 ($2.00 per session; 0 = unlimited)
    - ``JARVIS_MAX_USER_DAILY_MICRO_USD``: 10_000_000 ($10.00 per user/day; 0 = unlimited)
    """

    def __init__(
        self,
        *,
        max_session_micro_usd: int | None = None,
        max_user_daily_micro_usd: int | None = None,
    ) -> None:
        if max_session_micro_usd is None:
            raw_s = os.getenv("JARVIS_MAX_SESSION_MICRO_USD", "2000000").strip()
            max_session_micro_usd = int(raw_s) if raw_s.isdigit() else 2_000_000
        if max_user_daily_micro_usd is None:
            raw_u = os.getenv("JARVIS_MAX_USER_DAILY_MICRO_USD", "10000000").strip()
            max_user_daily_micro_usd = int(raw_u) if raw_u.isdigit() else 10_000_000

        self.max_session_micro_usd = max(0, int(max_session_micro_usd))
        self.max_user_daily_micro_usd = max(0, int(max_user_daily_micro_usd))
        self._lock = threading.Lock()
        self._day = datetime.now(UTC).strftime("%Y-%m-%d")
        self._session_spend: dict[str, int] = {}
        self._user_daily_spend: dict[str, int] = {}

    def _rollover_if_needed(self) -> None:
        today = datetime.now(UTC).strftime("%Y-%m-%d")
        if today != self._day:
            self._day = today
            self._user_daily_spend.clear()

    def check_budget(
        self,
        *,
        session_id: str | None = None,
        user_id: int | str | None = None,
        estimated_micro_usd: int = 0,
    ) -> None:
        """Raise ``BudgetExceededError`` if this call would exceed configured micro-USD caps."""
        with self._lock:
            self._rollover_if_needed()
            est = max(0, int(estimated_micro_usd))
            if session_id and self.max_session_micro_usd > 0:
                spent = self._session_spend.get(session_id, 0)
                if spent + est > self.max_session_micro_usd:
                    raise BudgetExceededError(
                        f"Session budget cap exceeded for '{session_id}': "
                        f"{spent + est} > {self.max_session_micro_usd} micro-USD"
                    )
            if user_id is not None and self.max_user_daily_micro_usd > 0:
                ukey = str(user_id)
                spent_u = self._user_daily_spend.get(ukey, 0)
                if spent_u + est > self.max_user_daily_micro_usd:
                    raise BudgetExceededError(
                        f"Daily user budget cap exceeded for user '{ukey}': "
                        f"{spent_u + est} > {self.max_user_daily_micro_usd} micro-USD"
                    )

    def record_spend(
        self,
        micro_usd: int,
        *,
        session_id: str | None = None,
        user_id: int | str | None = None,
    ) -> int:
        """Charge ``micro_usd`` to the session and daily user ledgers."""
        cost = max(0, int(micro_usd))
        with self._lock:
            self._rollover_if_needed()
            if session_id:
                self._session_spend[session_id] = self._session_spend.get(session_id, 0) + cost
            if user_id is not None:
                ukey = str(user_id)
                self._user_daily_spend[ukey] = self._user_daily_spend.get(ukey, 0) + cost
        return cost

    def snapshot(
        self,
        *,
        session_id: str | None = None,
        user_id: int | str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            self._rollover_if_needed()
            sess_spent = self._session_spend.get(session_id, 0) if session_id else 0
            user_spent = self._user_daily_spend.get(str(user_id), 0) if user_id is not None else 0
            return {
                "day": self._day,
                "max_session_micro_usd": self.max_session_micro_usd,
                "max_user_daily_micro_usd": self.max_user_daily_micro_usd,
                "session_spent_micro_usd": sess_spent,
                "session_remaining_micro_usd": (
                    max(0, self.max_session_micro_usd - sess_spent)
                    if self.max_session_micro_usd > 0
                    else None
                ),
                "user_daily_spent_micro_usd": user_spent,
                "user_daily_remaining_micro_usd": (
                    max(0, self.max_user_daily_micro_usd - user_spent)
                    if self.max_user_daily_micro_usd > 0
                    else None
                ),
            }
