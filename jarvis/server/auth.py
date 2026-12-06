"""Authentication helpers shared by HTTP and WebSocket endpoints."""

from __future__ import annotations

import hmac
import os
import secrets
import time

from fastapi import WebSocket
from starlette.requests import HTTPConnection

from jarvis.config.settings import get_settings

_WS_TICKET_TTL_SECONDS = 60
_ws_tickets: dict[str, tuple[str, str, float]] = {}
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
WS_AUDIENCES = {
    "/api/hud/ws", "/api/ws/companion", "/api/chat/stream",
    "/api/voice/stream", "/api/voice/tts_stream",
}
_PLACEHOLDER_SECRETS = {
    "",
    "change-this-to-a-random-secret",
    "replace-with-a-long-random-secret",
    "JARVIS_DEV_KEY",
}


def authentication_required() -> bool:
    """Return whether the configured server must authenticate clients."""
    server = get_settings().server
    if server.require_auth:
        return True
    bind_host = os.getenv("JARVIS_BIND_HOST") or server.host
    if not bind_host:
        return False
    bind_host = bind_host.lower()
    return bind_host not in LOOPBACK_HOSTS


def secret_is_configured(secret: str) -> bool:
    """Reject empty and documented development secrets."""
    return bool(secret) and secret not in _PLACEHOLDER_SECRETS


def owner_authenticated(client_host: str | None, supplied_key: str) -> bool:
    if not authentication_required():
        return client_host in LOOPBACK_HOSTS
    expected = get_settings().server.secret_key
    return secret_is_configured(expected) and hmac.compare_digest(
        supplied_key.encode(), expected.encode()
    )


def browser_origins() -> list[str]:
    return [
        origin.strip() for origin in os.getenv(
            "JARVIS_BROWSER_ORIGINS",
            "http://localhost:3000,http://127.0.0.1:3000,http://tauri.localhost,"
            "https://tauri.localhost,tauri://localhost,https://localhost,capacitor://localhost",
        ).split(",")
        if origin.strip() and origin.strip() != "*"
    ]


def origin_allowed(connection: HTTPConnection) -> bool:
    if not authentication_required() and connection.url.hostname not in LOOPBACK_HOSTS:
        return False
    origin = connection.headers.get("origin")
    if origin is None:
        return True
    host = connection.url.netloc
    return origin in {f"http://{host}", f"https://{host}", *browser_origins()}


def issue_websocket_ticket(audience: str, principal: str = "owner") -> dict[str, int | str]:
    """Issue a short-lived, single-use credential for a WebSocket handshake."""
    now = time.monotonic()
    for existing_ticket, (_, _, expires_at) in list(_ws_tickets.items()):
        if expires_at <= now:
            _ws_tickets.pop(existing_ticket, None)
    ticket = secrets.token_urlsafe(32)
    _ws_tickets[ticket] = (principal, audience, now + _WS_TICKET_TTL_SECONDS)
    return {"ticket": ticket, "expires_in": _WS_TICKET_TTL_SECONDS}


def consume_websocket_ticket(ticket: str, audience: str) -> bool:
    """Consume a WebSocket ticket exactly once if it is still valid."""
    entry = _ws_tickets.get(ticket)
    if entry is None:
        return False
    principal, intended_audience, expires_at = entry
    if expires_at <= time.monotonic():
        _ws_tickets.pop(ticket, None)
        return False
    if principal != "owner" or intended_audience != audience:
        return False
    del _ws_tickets[ticket]
    return True


async def authenticate_websocket(websocket: WebSocket) -> bool:
    """Authenticate a WebSocket handshake using the same API key as HTTP.

    Browsers cannot set arbitrary handshake headers, so they use a short-lived
    one-time ticket. The connection is rejected before ``accept`` when
    authentication is enabled.
    """
    client_host = websocket.client.host if websocket.client else None
    ticket = websocket.query_params.get("ticket")
    client_key = websocket.headers.get("x-api-key") or ""
    if origin_allowed(websocket):
        if ticket and consume_websocket_ticket(ticket, websocket.url.path):
            return True
        if not ticket and owner_authenticated(client_host, client_key):
            return True

    # Reject unauthenticated WebSocket cleanly before returning
    # so Uvicorn does not log 'ASGI callable returned without completing handshake' (500)
    try:
        await websocket.close(code=1008, reason="Unauthorized")
    except Exception:
        pass
    return False
