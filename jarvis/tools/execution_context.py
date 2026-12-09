"""Authenticated actor inherited by tool adapters during a gateway invocation."""

from contextvars import ContextVar

from jarvis.server.auth import AuthPrincipal

tool_actor: ContextVar[AuthPrincipal | None] = ContextVar("tool_actor", default=None)
