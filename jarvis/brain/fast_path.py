"""
Jarvis OS — Sub-100ms Instant Command Bypass, Voice Confirmation Slot & Smart Context Prefetch.

1. Zero-LLM ``_instant`` Router:
   Matches deterministic single-step local commands (time/date, volume, media,
   brightness, screen lock, known app aliases / Start Menu shortcuts, Voice ID,
   Pilot/Sentinel toggles) and executes them immediately with zero LLM latency,
   while enforcing ``AuthPrincipal`` owner checks and ``public_demo`` prohibitions.
2. Voice-Friendly Confirmation Slot (120s TTL per conversation):
   Complements ``approval_service`` so drafted emails or risky Pilot clicks can
   be confirmed ("yes", "send it", "go ahead") or cancelled ("no", "cancel")
   naturally by voice, while recording durable audit events via ``record_audit_event``.
3. Smart Context Prefetch (``_prefetch``):
   Pre-fetches obvious live context (weather, calendar, unread mail) in parallel
   when intent matches, redacting sensitive values and wrapping output as
   untrusted data before injecting into the LLM prompt.
"""

from __future__ import annotations

import asyncio
import ctypes
import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

import structlog

from jarvis.config.settings import get_settings
from jarvis.security.audit import record_audit_event, redact_sensitive_data
from jarvis.security.prompt_guard import wrap_untrusted_content
from jarvis.server.auth import AuthPrincipal

logger = structlog.get_logger(__name__)

PENDING_CONFIRM_TTL_SECONDS = 120.0

# ---------------------------------------------------------------------------
# Voice confirmation grammar
# ---------------------------------------------------------------------------
_YES_RE = re.compile(
    r"^\s*(yes|yeah|yep|yup|ok(ay)?|sure|send( it| now)?|go ahead|confirm(ed)?|do it|"
    r"approve( it)?|haan?|ha|ji|bhej( do|o)?)\b[\s.!,]*(please|sir|jarvis)?[\s.!]*$",
    re.I,
)
_NO_RE = re.compile(r"^\s*(no|nope|nah|cancel|stop|don'?t|abort|discard|nahi)\b", re.I)
_YES_AND_RE = re.compile(
    r"^\s*(yes|yeah|yep|ok(ay)?|sure|go ahead|confirm|haan?)\b[\s,.!]*(.*)$",
    re.I,
)
_YES_FILLER = frozenset(
    {"the", "it", "that", "this", "please", "now", "app", "jarvis", "sir", "and"}
)
_UNSURE_WORDS = frozenset(
    {"no", "not", "don", "dont", "cancel", "stop", "wait", "but", "instead", "keep"}
)


def _restates_pending(said: str, prompt: str) -> bool:
    """Match a confirmation that repeats words from the pending prompt without negation."""
    m = _YES_AND_RE.match(said)
    if not m:
        return False
    tail = m.group(3) or ""
    words = set(re.findall(r"[a-z]+", tail.lower())) - _YES_FILLER
    if not words or words & _UNSURE_WORDS:
        return False
    asked = re.findall(r"[a-z]+", prompt.lower())
    return all(any(a.startswith(w) for a in asked) for w in words)


@dataclass
class PendingVoiceAction:
    """Pending confirmation entry stored per conversation with a 120s TTL."""

    kind: str  # email | pilot | approval | custom
    summary: str
    action: str
    args: dict[str, Any] = field(default_factory=dict)
    approval_id: str | None = None
    execute_fn: Callable[[dict[str, Any]], Awaitable[str]] | None = None
    created_at: float = field(default_factory=time.time)
    ttl_seconds: float = PENDING_CONFIRM_TTL_SECONDS

    def is_expired(self, now: float | None = None) -> bool:
        ts = time.time() if now is None else now
        return (ts - self.created_at) > self.ttl_seconds


# Global per-conversation confirmation store (120s TTL)
_DRAFTS: dict[str, PendingVoiceAction] = {}


class VoiceConfirmationSlot:
    """120s-TTL per-conversation pending-action slot complementing ``approval_service``."""

    def __init__(self, store: dict[str, PendingVoiceAction] | None = None) -> None:
        self._store = store if store is not None else _DRAFTS

    def put(self, conv_id: str, pending: PendingVoiceAction) -> None:
        self._store[conv_id] = pending

    def get(self, conv_id: str, *, now: float | None = None) -> PendingVoiceAction | None:
        pending = self._store.get(conv_id)
        if pending is None:
            return None
        if pending.is_expired(now=now):
            self._store.pop(conv_id, None)
            return None
        return pending

    def pop(self, conv_id: str, *, now: float | None = None) -> PendingVoiceAction | None:
        pending = self._store.pop(conv_id, None)
        if pending is None or pending.is_expired(now=now):
            return None
        return pending

    def clear(self, conv_id: str | None = None) -> None:
        if conv_id is None:
            self._store.clear()
        else:
            self._store.pop(conv_id, None)

    async def handle_reply(
        self,
        conv_id: str,
        user_text: str,
        *,
        principal: AuthPrincipal | None = None,
        now: float | None = None,
    ) -> str | None:
        """Resolve a pending voice confirmation or return None to continue normal routing."""
        pending = self.pop(conv_id, now=now)
        if pending is None:
            return None

        text = (user_text or "").strip()
        approved = bool(_YES_RE.match(text) or _restates_pending(text, pending.summary))
        cancelled = bool(_NO_RE.match(text))

        if approved:
            outcome = "approved"
            reply = ""
            if pending.approval_id and principal is not None:
                try:
                    from jarvis.security.approvals import approval_service

                    await approval_service.decide(
                        pending.approval_id,
                        decider_user_id=principal.user_id,
                        decider_role=principal.role,
                        approve=True,
                    )
                except Exception as exc:
                    logger.warning(
                        "voice_confirm.approval_service_resolve_failed",
                        approval_id=pending.approval_id,
                        error=str(exc),
                    )
            if pending.execute_fn is not None:
                try:
                    reply = await pending.execute_fn(pending.args)
                except Exception as exc:
                    outcome = "failed"
                    reply = f"I couldn't complete that action: {exc}"
            else:
                reply = f"Confirmed and executed: {pending.action}."

            await _audit_confirmation(
                action=f"voice_confirm.{pending.kind}.approved",
                pending=pending,
                principal=principal,
                outcome=outcome,
                reply=reply,
            )
            return reply

        if cancelled:
            if pending.approval_id and principal is not None:
                try:
                    from jarvis.security.approvals import approval_service

                    await approval_service.decide(
                        pending.approval_id,
                        decider_user_id=principal.user_id,
                        decider_role=principal.role,
                        approve=False,
                    )
                except Exception:
                    pass
            reply = (
                "Okay, I've discarded that draft."
                if pending.kind == "email"
                else "Okay, cancelled."
            )
            await _audit_confirmation(
                action=f"voice_confirm.{pending.kind}.cancelled",
                pending=pending,
                principal=principal,
                outcome="cancelled",
                reply=reply,
            )
            return reply

        # Unrelated utterance drops the pending slot safely and lets normal routing handle it
        await _audit_confirmation(
            action=f"voice_confirm.{pending.kind}.dropped",
            pending=pending,
            principal=principal,
            outcome="dropped",
            reply="superseded",
        )
        return None


async def _audit_confirmation(
    *,
    action: str,
    pending: PendingVoiceAction,
    principal: AuthPrincipal | None,
    outcome: str,
    reply: str,
) -> None:
    try:
        await record_audit_event(
            action=action,
            user_id=principal.user_id if principal else None,
            organization_id=principal.organization_id if principal else None,
            actor_role=principal.role if principal else None,
            resource_type="voice_confirmation",
            resource_id=pending.approval_id or pending.action,
            outcome=outcome,
            details={
                "kind": pending.kind,
                "action": pending.action,
                "args": redact_sensitive_data(pending.args),
                "reply": reply[:200],
            },
        )
    except Exception:
        logger.debug("voice_confirm.audit_skipped", action=action)


voice_confirmation_slot = VoiceConfirmationSlot(_DRAFTS)


async def _approved(
    conv_id: str,
    user_text: str,
    *,
    principal: AuthPrincipal | None = None,
) -> str | None:
    """Convenience helper matching OpenUltron's ``_approved`` entrypoint."""
    return await voice_confirmation_slot.handle_reply(conv_id, user_text, principal=principal)


# ---------------------------------------------------------------------------
# Zero-LLM _instant command bypass
# ---------------------------------------------------------------------------
_FILLER_RE = re.compile(
    r"^\W*((hey|ok|okay|yo)\s+)?(jarvis\W+)?(please\s+|can you\s+|could you\s+)?"
    r"|\W*(please|jarvis|sir)?\W*$",
    re.I,
)
_NUM_PCT = r"(\d{1,3})\s*(%|percent)?"

KNOWN_APP_ALIASES: dict[str, str] = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "calc": "calc.exe",
    "paint": "mspaint.exe",
    "explorer": "explorer.exe",
    "file explorer": "explorer.exe",
    "settings": "ms-settings:",
    "chrome": "chrome",
    "google chrome": "chrome",
    "edge": "msedge",
    "microsoft edge": "msedge",
    "vscode": "code",
    "vs code": "code",
    "visual studio code": "code",
    "terminal": "wt.exe",
    "windows terminal": "wt.exe",
    "cmd": "cmd.exe",
    "command prompt": "cmd.exe",
    "powershell": "powershell.exe",
    "task manager": "taskmgr.exe",
    "spotify": "spotify",
    "discord": "discord",
}


@lru_cache(maxsize=1)
def discover_start_menu_shortcuts() -> dict[str, str]:
    """Index Windows Start Menu ``.lnk`` shortcut stems (lowercased -> path)."""
    if sys.platform != "win32":
        return {}
    roots = [
        Path(os.environ.get("ProgramData", r"C:\ProgramData"))
        / "Microsoft"
        / "Windows"
        / "Start Menu"
        / "Programs",
        Path(os.environ.get("APPDATA", ""))
        / "Microsoft"
        / "Windows"
        / "Start Menu"
        / "Programs",
    ]
    shortcuts: dict[str, str] = {}
    for root in roots:
        if not root.is_dir():
            continue
        try:
            for lnk in root.rglob("*.lnk"):
                stem = lnk.stem.strip().lower()
                if stem and stem not in shortcuts:
                    shortcuts[stem] = str(lnk)
        except OSError:
            continue
    return shortcuts


def _owner_pc_control_allowed(principal: AuthPrincipal | None) -> tuple[bool, str]:
    if get_settings().server.deployment_profile == "public_demo":
        return False, "Local PC control is disabled in public_demo profile."
    if principal is None:
        return True, ""
    if principal.user_id != 1 or not principal.is_admin or principal.device_id:
        return False, "Local PC control requires an interactive owner session."
    return True, ""


def _send_media_vk(vk: int, repeats: int = 1) -> None:
    if sys.platform != "win32":
        raise RuntimeError("Windows media controls unavailable on this platform")
    user32 = ctypes.windll.user32
    for _ in range(repeats):
        user32.keybd_event(vk, 0, 0, 0)
        user32.keybd_event(vk, 0, 2, 0)


def _execute_local_action(name: str, args: dict[str, Any]) -> str:
    """Deterministic zero-LLM execution for local OS control commands."""
    if name == "media_control":
        action = args["action"]
        vk_map = {
            "volume_up": (0xAF, 5),
            "volume_down": (0xAE, 5),
            "mute": (0xAD, 1),
            "play_pause": (0xB3, 1),
            "next": (0xB0, 1),
            "previous": (0xB1, 1),
        }
        if action == "set_volume":
            level = max(0, min(100, int(args["level"])))
            if sys.platform == "win32":
                # Step down to 0 then step up in 2%-per-tap increments using VK_VOLUME_*
                _send_media_vk(0xAE, 50)
                _send_media_vk(0xAF, round(level / 2))
            return f"Volume set to {level}%."
        if action in vk_map:
            vk, reps = vk_map[action]
            if sys.platform == "win32":
                _send_media_vk(vk, reps)
            labels = {
                "volume_up": "Volume turned up.",
                "volume_down": "Volume turned down.",
                "mute": "Toggled audio mute.",
                "play_pause": "Toggled media playback.",
                "next": "Skipped to the next track.",
                "previous": "Returned to the previous track.",
            }
            return labels[action]
        return f"Unsupported media action: {action}"

    if name == "set_brightness":
        level = max(0, min(100, int(args["level"])))
        if sys.platform == "win32":
            ps = (
                f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods)"
                f".WmiSetBrightness(1,{level})"
            )
            subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps],
                capture_output=True,
                timeout=4,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                check=False,
            )
        return f"Screen brightness set to {level}%."

    if name == "lock_pc":
        if sys.platform == "win32":
            ctypes.windll.user32.LockWorkStation()
        return "Screen locked."

    if name == "open_app":
        target = args["target"]
        label = args["name"]
        if sys.platform == "win32":
            if target.endswith(".lnk") or target.startswith("ms-settings:"):
                os.startfile(target)  # noqa: S606
            else:
                subprocess.Popen(
                    ["cmd", "/c", "start", "", target],
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
        return f"Opened {label}."

    if name == "voice_forget":
        from jarvis.voice import voice_id

        if voice_id.forget():
            return "Done. I've forgotten your voiceprint and will answer any voice again."
        return "I haven't learned your voice yet, so there's nothing to forget."

    if name == "voice_learn":
        return (
            "Voice enrollment is ready. Open Voice ID setup in Jarvis or run "
            "`jarvis voice-id enroll` with three recordings."
        )

    if name == "pilot_toggle":
        from jarvis.automation.desktop.pilot import pilot_runner

        return pilot_runner.set_enabled(bool(args["on"]))

    if name == "sentinel_mode":
        from jarvis.server.routes.presence import set_look

        look = "humanoid" if args.get("on", True) else "orb"
        set_look(look)
        return "Switching to humanoid hologram mode." if look == "humanoid" else "Back to the orb."

    return f"Executed {name}."


InstantExecutor = Callable[[str, dict[str, Any]], str]


def match_instant_command(
    said: str,
    *,
    shortcuts: dict[str, str] | None = None,
    now_dt: datetime | None = None,
) -> tuple[str, dict[str, Any]] | str | None:
    """Match a deterministic single-step local command, or return None for LLM routing."""
    cleaned = _FILLER_RE.sub("", (said or "").strip()).strip()
    if not cleaned:
        return None
    now = now_dt or datetime.now()

    # Pure read-only time & date (no OS side effects)
    if re.fullmatch(
        r"(what('?s| is) the )?time( is it)?( now)?|what time is it( now)?|current time",
        cleaned,
        re.I,
    ):
        return f"It's {now:%I:%M %p}.".replace(" 0", " ")

    if re.fullmatch(
        r"what('?s| is) (the )?(date|day)( today)?|what day is (it|today)|"
        r"(what('?s| is) )?today'?s date",
        cleaned,
        re.I,
    ):
        return f"Today is {now:%A, %d %B %Y}."

    # Voice ID quick commands
    if re.fullmatch(r"(forget|delete|reset) my voice", cleaned, re.I):
        return ("voice_forget", {})
    if re.fullmatch(r"(learn|train on|record|set up|remember) my voice", cleaned, re.I):
        return ("voice_learn", {})

    # Pilot mode toggle
    if re.fullmatch(
        r"(exit|close|stop|end|leave|turn off|switch off|quit) (the )?pilot( mode)?",
        cleaned,
        re.I,
    ):
        return ("pilot_toggle", {"on": False})
    if re.fullmatch(
        r"((open|start|turn on|switch to|go to|enter) )?(the )?pilot mode( on)?",
        cleaned,
        re.I,
    ):
        return ("pilot_toggle", {"on": True})

    # Sentinel / look toggle
    if re.fullmatch(
        r"(?!.*\b(what|why|how|who|when|is|are|does|do|explain|tell me about)\b)"
        r"(?=.*\b(sentinel|humanoid|hologram|human (form|version|mode|look|avatar)|orb)\b).{0,70}",
        cleaned,
        re.I,
    ):
        off = bool(
            re.search(
                r"\b(off|close|stop|exit|quit|leave|disable|deactivate|hide|back)\b|\borb\b",
                cleaned,
                re.I,
            )
        )
        return ("sentinel_mode", {"on": not off})

    # Volume controls
    if m := re.fullmatch(rf"(set )?(the )?volume (to |at )?{_NUM_PCT}", cleaned, re.I):
        return ("media_control", {"action": "set_volume", "level": int(m.group(4))})
    if m := re.fullmatch(
        r"(turn )?(the )?volume (up|down)|(increase|raise) (the )?volume|"
        r"(decrease|lower|reduce) (the )?volume",
        cleaned,
        re.I,
    ):
        down = bool(re.search(r"down|decrease|lower|reduce", cleaned, re.I))
        return ("media_control", {"action": "volume_down" if down else "volume_up"})
    if re.fullmatch(r"(un)?mute( the)?( sound| audio| volume)?", cleaned, re.I):
        return ("media_control", {"action": "mute"})

    # Media playback
    if re.fullmatch(
        r"(pause|play|resume|unpause)( it| this| that| the)?"
        r"( music| song| video| media)?( again)?",
        cleaned,
        re.I,
    ):
        return ("media_control", {"action": "play_pause"})
    if re.fullmatch(
        r"(next|skip)( the)?( song| track| video)?|play (the )?next( song| track)?",
        cleaned,
        re.I,
    ):
        return ("media_control", {"action": "next"})
    if re.fullmatch(
        r"(previous|last)( song| track| video)|play (the )?previous( song| track)?",
        cleaned,
        re.I,
    ):
        return ("media_control", {"action": "previous"})

    # Screen brightness
    if m := re.fullmatch(
        rf"(set )?(the )?(screen )?brightness (to |at )?{_NUM_PCT}", cleaned, re.I
    ):
        return ("set_brightness", {"level": int(m.group(5))})

    # Lock screen
    if re.fullmatch(r"lock (my |the )?(pc|computer|laptop|screen|system)", cleaned, re.I):
        return ("lock_pc", {})

    # Launch known alias or Start Menu app
    if m := re.fullmatch(r"(open|launch|start) ([a-z0-9][a-z0-9 ._-]{1,32})", cleaned, re.I):
        app_key = m.group(2).strip().lower()
        target = KNOWN_APP_ALIASES.get(app_key)
        if target is None:
            menu = shortcuts if shortcuts is not None else discover_start_menu_shortcuts()
            target = menu.get(app_key)
        if target is not None:
            return ("open_app", {"name": m.group(2).strip(), "target": target})

    return None


def _instant(
    said: str,
    *,
    principal: AuthPrincipal | None = None,
    executor: InstantExecutor | None = None,
    shortcuts: dict[str, str] | None = None,
    now_dt: datetime | None = None,
) -> str | None:
    """Execute a zero-LLM instant command if matched; returns reply text or None."""
    matched = match_instant_command(said, shortcuts=shortcuts, now_dt=now_dt)
    if matched is None:
        return None
    if isinstance(matched, str):
        return matched
    name, args = matched

    # Enforce owner & public_demo guardrails for OS side-effect actions
    if name in {"media_control", "set_brightness", "lock_pc", "open_app", "pilot_toggle"}:
        allowed, reason = _owner_pc_control_allowed(principal)
        if not allowed:
            return reason

    runner = executor or _execute_local_action
    return runner(name, args)


# ---------------------------------------------------------------------------
# Smart Context Prefetch (_prefetch)
# ---------------------------------------------------------------------------
_WEATHER_INTENT_RE = re.compile(
    r"\b(?:weather|temperature|forecast|raining|humidity)\b.*?\b(?:in|at|for|of)\s+([^?!.]+)",
    re.I,
)
_CALENDAR_INTENT_RE = re.compile(
    r"\b(?:my\s+)?(?:calendar|meetings?|schedule|appointments?|"
    r"events?\s+(?:today|tomorrow|this week))\b",
    re.I,
)
_MAIL_INTENT_RE = re.compile(
    r"\b(?:unread\s+(?:e-?mails?|mail|messages?)|check\s+(?:my\s+)?(?:e-?mail|inbox|mail)|"
    r"latest\s+(?:e-?mails?|mail|inbox))\b",
    re.I,
)


def _redact_text(text: str) -> str:
    try:
        from jarvis.security.redactor import redact

        return redact(text)
    except ImportError:
        return str(redact_sensitive_data(text))


async def _fetch_weather(location: str) -> dict[str, Any] | None:
    import httpx

    place_clean = re.sub(
        r"\b(right now|now|today|tomorrow|tonight|currently|please)\b",
        "",
        location,
        flags=re.I,
    ).strip(" ,")
    if not place_clean:
        return None
    async with httpx.AsyncClient(timeout=4.0) as client:
        geo = (
            await client.get(
                "https://geocoding-api.open-meteo.com/v1/search",
                params={"name": place_clean[:100], "count": 1, "language": "en"},
            )
        ).json()
        results = geo.get("results") or []
        if not results:
            return None
        p = results[0]
        wx = (
            await client.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": p["latitude"],
                    "longitude": p["longitude"],
                    "current": (
                        "temperature_2m,apparent_temperature,"
                        "relative_humidity_2m,wind_speed_10m"
                    ),
                    "timezone": "auto",
                    "forecast_days": 1,
                },
            )
        ).json()
        return {
            "place": p.get("name"),
            "country": p.get("country"),
            "current": wx.get("current", {}),
        }


async def _fetch_calendar(principal: AuthPrincipal | None) -> Any | None:
    if principal is None or principal.user_id is None:
        return None
    try:
        from jarvis.personal.service import personal_service

        if hasattr(personal_service, "list_upcoming_events"):
            return await personal_service.list_upcoming_events(
                user_id=principal.user_id,
                organization_id=principal.organization_id,
                limit=5,
            )
    except Exception:
        return None
    return None


async def _fetch_unread_mail(principal: AuthPrincipal | None) -> Any | None:
    if principal is None or principal.user_id is None:
        return None
    try:
        from jarvis.integrations.google_workspace import gmail_list_unread

        return await gmail_list_unread(user_id=principal.user_id, limit=5)
    except Exception:
        return None


async def _prefetch(
    user_text: str,
    *,
    principal: AuthPrincipal | None = None,
    weather_fn: Callable[[str], Awaitable[Any]] | None = None,
    calendar_fn: Callable[[AuthPrincipal | None], Awaitable[Any]] | None = None,
    mail_fn: Callable[[AuthPrincipal | None], Awaitable[Any]] | None = None,
    timeout_s: float = 4.0,
) -> str | None:
    """Pre-fetch obvious live context (weather, calendar, unread mail) in parallel.

    Returns a redacted, ``wrap_untrusted_content``-delimited context string,
    or ``None`` when no live intent matches or fetches yield nothing.
    """
    text = (user_text or "").strip()
    if not text:
        return None

    tasks: list[tuple[str, Awaitable[Any]]] = []
    if m := _WEATHER_INTENT_RE.search(text):
        fn = weather_fn or _fetch_weather
        tasks.append(("weather", fn(m.group(1))))
    if _CALENDAR_INTENT_RE.search(text):
        fn = calendar_fn or _fetch_calendar
        tasks.append(("calendar", fn(principal)))
    if _MAIL_INTENT_RE.search(text):
        fn = mail_fn or _fetch_unread_mail
        tasks.append(("unread_mail", fn(principal)))

    if not tasks:
        return None

    async def _guarded(label: str, coro: Awaitable[Any]) -> tuple[str, Any]:
        try:
            res = await asyncio.wait_for(coro, timeout=timeout_s)
            return label, res
        except Exception as exc:
            logger.debug("prefetch.source_skipped", source=label, error=str(exc))
            return label, None

    pairs = await asyncio.gather(*(_guarded(lbl, coro) for lbl, coro in tasks))
    payload = {lbl: val for lbl, val in pairs if val}
    if not payload:
        return None

    serialized = json.dumps(payload, ensure_ascii=False, default=str)[:4000]
    scrubbed = _redact_text(serialized)
    return wrap_untrusted_content("live_prefetch", scrubbed)


__all__ = [
    "KNOWN_APP_ALIASES",
    "PENDING_CONFIRM_TTL_SECONDS",
    "PendingVoiceAction",
    "VoiceConfirmationSlot",
    "_DRAFTS",
    "_approved",
    "_instant",
    "_prefetch",
    "_restates_pending",
    "discover_start_menu_shortcuts",
    "match_instant_command",
    "voice_confirmation_slot",
]
