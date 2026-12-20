"""
Jarvis OS — Sentinel 3D Hologram Mode & Live Presence Sync.

Persists the user's HUD look preference (``"orb"`` vs ``"humanoid"``) and
tracks live voice state (``idle``, ``listening``, ``hearing``, ``thinking``,
``speaking``, ``error``, ``paused``) plus effort level (``easy``, ``normal``,
``hard``) so Jarvis's 3D HUD reacts in real time to both web voice sessions
and desktop tray wake-word conversations via WebSocket/SSE events.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Literal

import structlog
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from jarvis.config.settings import get_settings
from jarvis.events.bus import Event, get_event_bus
from jarvis.server.auth import AuthPrincipal, get_current_principal
from jarvis.tools.base import (
    RiskLevel,
    Tool,
    ToolCategory,
    ToolMetadata,
    ToolParameter,
    ToolResult,
)

logger = structlog.get_logger(__name__)
router = APIRouter(tags=["Presence & Sentinel HUD"])

VALID_LOOKS = frozenset({"orb", "humanoid"})
VALID_STATES = frozenset(
    {"idle", "listening", "hearing", "thinking", "speaking", "error", "paused"}
)
VALID_EFFORTS = frozenset({"easy", "normal", "hard"})
PRESENCE_STALE_SECONDS = 120.0

_presence: dict[str, Any] = {
    "state": "idle",
    "effort": "easy",
    "source": "system",
    "at": 0.0,
}


def _look_file() -> Path:
    configured = os.environ.get("JARVIS_PRESENCE_FILE", "").strip()
    if configured:
        return Path(configured).expanduser()
    return get_settings().data_dir / "presence_look.json"


def get_look() -> str:
    """Return persisted HUD look preference: ``'orb'`` or ``'humanoid'``."""
    try:
        data = json.loads(_look_file().read_text(encoding="utf-8"))
        val = str(data.get("look", "orb")).strip().lower()
        return val if val in VALID_LOOKS else "orb"
    except Exception:
        return "orb"


def set_look(value: str) -> str:
    """Persist HUD look preference (``'orb'`` or ``'humanoid'``)."""
    normalized = str(value).strip().lower()
    if normalized not in VALID_LOOKS:
        raise ValueError(f"Look must be one of {sorted(VALID_LOOKS)}")
    path = _look_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"look": normalized, "updated_at": time.time()}), encoding="utf-8")
    return normalized


def set_presence(
    *,
    state: str | None = None,
    effort: str | None = None,
    look: str | None = None,
    source: str = "api",
) -> dict[str, Any]:
    """Update live voice/presence state and optional look preference."""
    if look is not None:
        set_look(look)
    if state is not None:
        norm_state = str(state).strip().lower()
        if norm_state == "hearing":
            norm_state = "listening"
        if norm_state not in VALID_STATES:
            norm_state = "idle"
        _presence["state"] = norm_state
        _presence["at"] = time.time()
        _presence["source"] = source
    if effort is not None:
        norm_effort = str(effort).strip().lower()
        if norm_effort in VALID_EFFORTS:
            _presence["effort"] = norm_effort
            _presence["at"] = time.time()
    return get_presence()


def get_presence(*, now: float | None = None) -> dict[str, Any]:
    """Return live presence snapshot (falls back to idle after 120s without updates)."""
    ts = time.time() if now is None else now
    fresh = _presence["at"] > 0 and (ts - float(_presence["at"])) < PRESENCE_STALE_SECONDS
    return {
        "look": get_look(),
        "state": _presence["state"] if fresh else "idle",
        "effort": _presence["effort"] if fresh else "easy",
        "source": _presence["source"],
        "updated_at": float(_presence["at"]),
    }


async def publish_presence_update(
    snapshot: dict[str, Any],
    *,
    principal: AuthPrincipal | None = None,
) -> None:
    """Broadcast ``presence.updated`` over the EventBus to WebSocket & SSE HUD clients."""
    bus = get_event_bus()
    await bus.publish(
        Event(
            type="presence.updated",
            source=str(snapshot.get("source") or "presence"),
            user_id=principal.user_id if principal else None,
            organization_id=principal.organization_id if principal else None,
            data=snapshot,
        )
    )


# ---------------------------------------------------------------------------
# FastAPI Routes (/api/presence, /api/presence/sentinel)
# ---------------------------------------------------------------------------
class PresenceUpdateRequest(BaseModel):
    state: str | None = Field(default=None, max_length=32)
    effort: Literal["easy", "normal", "hard"] | None = None
    look: Literal["orb", "humanoid"] | None = None
    source: str = Field(default="client", max_length=32)


class SentinelToggleRequest(BaseModel):
    on: bool = True


@router.get("/presence")
async def read_presence(principal: AuthPrincipal = Depends(get_current_principal)):
    """Return persisted look preference (orb vs humanoid) and live voice state."""
    _ = principal
    return get_presence()


@router.post("/presence")
async def update_presence(
    body: PresenceUpdateRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Update live voice state, effort level, or look preference and notify HUD subscribers."""
    snapshot = set_presence(
        state=body.state,
        effort=body.effort,
        look=body.look,
        source=body.source,
    )
    await publish_presence_update(snapshot, principal=principal)
    return snapshot


@router.post("/presence/sentinel")
async def toggle_sentinel_mode(
    body: SentinelToggleRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Switch between the 3D humanoid Sentinel hologram (on=true) and neural orb (on=false)."""
    snapshot = set_presence(look="humanoid" if body.on else "orb", source="sentinel_api")
    await publish_presence_update(snapshot, principal=principal)
    return {
        **snapshot,
        "message": (
            "Switching to humanoid Sentinel hologram." if body.on else "Switching back to the orb."
        ),
    }


# ---------------------------------------------------------------------------
# Built-in Tool: sentinel_mode
# ---------------------------------------------------------------------------
class SentinelModeTool(Tool):
    """Switches Jarvis's 3D HUD between the neural orb and humanoid Sentinel hologram."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="sentinel_mode",
            description=(
                "Switch Jarvis's 3D HUD look between the humanoid 3D hologram "
                "(Sentinel mode; on=true) and the neural orb (on=false)."
            ),
            category=ToolCategory.SYSTEM,
            risk_level=RiskLevel.LOW,
            parameters=[
                ToolParameter(
                    name="on",
                    type="boolean",
                    description="True for humanoid Sentinel hologram, False for orb",
                    required=False,
                    default=True,
                ),
            ],
        )

    async def execute(self, **params: Any) -> ToolResult:
        on = params.get("on", True) is not False
        snapshot = set_presence(look="humanoid" if on else "orb", source="sentinel_tool")
        await publish_presence_update(snapshot)
        msg = "Switching to humanoid Sentinel hologram." if on else "Back to the orb."
        return ToolResult(success=True, output={"message": msg, **snapshot})


__all__ = [
    "PRESENCE_STALE_SECONDS",
    "SentinelModeTool",
    "VALID_EFFORTS",
    "VALID_LOOKS",
    "VALID_STATES",
    "get_look",
    "get_presence",
    "publish_presence_update",
    "router",
    "set_look",
    "set_presence",
]
