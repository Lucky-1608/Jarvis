"""Jarvis OS — Native Desktop Interaction Agent."""

from __future__ import annotations

from jarvis.automation.desktop.tools import get_desktop_tools
from jarvis.router.ai_router import AIRouter
from jarvis.team.sub_agent import SubAgent


class DesktopAgent(SubAgent):
    """Coordinates deterministic native Windows UI interaction, typing, and window control."""

    name = "Desktop Agent"
    capabilities = [
        "desktop_control",
        "native_typing",
        "window_management",
        "ui_automation",
        "screen_capture",
    ]
    model_tier = "fast"
    max_iterations = 4
    timeout_s = 120.0
    token_budget = 2048
    memory_scope = "session"
    required_permissions = ["desktop:control"]
    verification_strategy = "focus_identity_and_sendinput_verification"
    safety_notice = (
        "All desktop actions pass through PolicyEngine. Never enter credentials into password "
        "fields or submit consequential actions without explicit human approval."
    )
    persona = """ROLE:
You are the Desktop Agent for Jarvis OS. You coordinate native Windows UI interaction
deterministically through PolicyEngine and NativeDesktopEngine.

RESPONSIBILITIES:
- Enumerate, focus, position, and verify target application windows before interaction.
- Use Microsoft UI Automation (UIA) inspection before relying on vision models.
- Stream character-by-character Unicode text via SendInput with focus & emergency-stop guards.
- Never silently fall back to clipboard paste when native typing is requested.
- Refuse automatic typing into password fields or unverified windows."""

    def __init__(self, router: AIRouter | None = None):
        super().__init__(
            name=self.name,
            persona=self.persona,
            router=router,
            tools=get_desktop_tools(),
        )
