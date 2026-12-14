"""
Authentication, Principal Resolution, RBAC Dependencies & WebSocket Tickets.

Supports:
1. Per-user JWT Bearer tokens (`Authorization: Bearer <token>`)
2. Paired device tokens (`X-Device-Token: <token>`)
3. Backward-compatible owner API key (`X-API-Key: <JARVIS_SECRET_KEY>`)
4. Strict loopback-only local dev bypass (blocked if proxy headers or non-loopback Host present)
"""

from __future__ import annotations

import hmac
import os
import secrets
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime

from fastapi import Depends, HTTPException, Request, WebSocket, status
from sqlalchemy import select
from starlette.requests import HTTPConnection

from jarvis.config.settings import get_settings
from jarvis.security.manager import hash_token, security_manager

_WS_TICKET_TTL_SECONDS = 60
# ticket -> (principal_id, role, org_id, audience, expires_at)
_ws_tickets: dict[str, tuple[AuthPrincipal, str, float]] = {}

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
WS_AUDIENCES = {
    "/api/hud/ws",
    "/api/hud/events/stream",
    "/api/ws/companion",
    "/api/chat/stream",
    "/api/voice/stream",
    "/api/voice/tts_stream",
    "/api/events/stream",
}
_PLACEHOLDER_SECRETS = {
    "",
    "change-this-to-a-random-secret",
    "replace-with-a-long-random-secret",
    "JARVIS_DEV_KEY",
}
_PROXY_HEADERS = ("x-forwarded-for", "x-forwarded-host", "x-real-ip", "forwarded")


@dataclass(frozen=True)
class AuthPrincipal:
    """Authenticated actor attached to every request/WebSocket context."""

    user_id: int | None
    username: str
    role: str
    organization_id: int | None = None
    auth_type: str = "jwt"  # jwt | api_key | device | local_owner
    device_id: str | None = None
    scopes: tuple[str, ...] = field(default_factory=tuple)
    session_id: str | None = None
    device_type: str | None = None

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


def local_owner_principal() -> AuthPrincipal:
    """Identity for the trusted local shell and loopback-only clients."""
    return AuthPrincipal(1, "local_owner", "admin", 1, "local_owner", scopes=("*",))


def authentication_required() -> bool:
    """Return whether the configured server must authenticate clients."""
    server = get_settings().server
    if server.require_auth:
        return True
    if server.deployment_profile in ("personal_prod", "public_demo", "business"):
        return True
    bind_host = os.getenv("JARVIS_BIND_HOST") or server.host
    if not bind_host:
        return False
    return bind_host.lower() not in LOOPBACK_HOSTS


def secret_is_configured(secret: str) -> bool:
    """Reject empty and documented development secrets."""
    return bool(secret) and secret not in _PLACEHOLDER_SECRETS


def is_proxied_request(connection: HTTPConnection) -> bool:
    """Detect reverse-proxy headers that could mask a remote client as loopback."""
    return any(connection.headers.get(h) for h in _PROXY_HEADERS)


def owner_authenticated(client_host: str | None, supplied_key: str) -> bool:
    """Backward-compatible owner API-key / local loopback check."""
    if not authentication_required():
        return client_host in LOOPBACK_HOSTS
    expected = get_settings().server.secret_key
    return secret_is_configured(expected) and hmac.compare_digest(
        supplied_key.encode("utf-8"), expected.encode("utf-8")
    )


def browser_origins() -> list[str]:
    return [
        origin.strip()
        for origin in os.getenv(
            "JARVIS_BROWSER_ORIGINS",
            "http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173,http://127.0.0.1:5173,"
            "http://tauri.localhost,https://tauri.localhost,tauri://localhost,"
            "https://localhost,capacitor://localhost",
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


async def credential_active(principal: AuthPrincipal, path: str) -> bool:
    """Recheck session or device at request and ticket redemption time."""
    from jarvis.database.core import AsyncSessionLocal
    from jarvis.database.models import Device, User, UserSession

    if not principal.session_id and not principal.device_id:
        return True  # legacy short-lived access token or trusted local owner
    async with AsyncSessionLocal() as db:
        if principal.device_id:
            scopes = set(principal.scopes)
            needed = {
                "/api/chat": "chat:send",
                "/api/chat/stream": "chat:send",
                "/api/ws/companion": "companion:read",
                "/api/hud/ws": "events:read",
                "/api/hud/events/stream": "events:read",
                "/api/voice/stream": "voice:use",
                "/api/voice/tts_stream": "voice:use",
                "/api/voice/speak": "voice:use",
                "/api/voice/transcribe": "voice:use",
            }.get(path)
            if path == "/api/tools/execute":
                if not any(s.startswith("tool:") for s in scopes):
                    return False
            elif path not in {"/api/auth/me", "/api/auth/ws-ticket"} and needed not in scopes:
                return False
            return bool(
                await db.scalar(
                    select(Device.device_id)
                    .join(User, User.id == Device.user_id)
                    .where(
                        User.is_active.is_(True),
                        User.organization_id == principal.organization_id,
                        User.role == principal.role,
                        Device.device_id == principal.device_id,
                        Device.user_id == principal.user_id,
                        Device.organization_id == principal.organization_id,
                        Device.is_revoked.is_(False),
                    )
                )
            )
        return bool(
            await db.scalar(
                select(UserSession.id)
                .join(User, User.id == UserSession.user_id)
                .where(
                    UserSession.session_id == principal.session_id,
                    UserSession.user_id == principal.user_id,
                    UserSession.revoked_at.is_(None),
                    UserSession.expires_at > datetime.now(UTC),
                    User.is_active.is_(True),
                    User.role == principal.role,
                    User.organization_id == principal.organization_id,
                )
            )
        )


async def resolve_principal_from_connection(connection: HTTPConnection) -> AuthPrincipal | None:
    """Resolve an AuthPrincipal from Bearer JWT, X-Device-Token, X-API-Key, or local loopback."""
    # 1. Bearer JWT
    auth_header = connection.headers.get("authorization", "").strip()
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        if not token:
            return None
        try:
            payload = security_manager.decode_token(token, expected_type="access")
            principal = AuthPrincipal(
                user_id=int(payload["sub"]),
                username=str(payload.get("username", "user")),
                role=str(payload.get("role", "user")),
                organization_id=payload.get("org_id"),
                auth_type="jwt",
                scopes=tuple(payload.get("scopes") or ()),
                session_id=payload.get("sid"),
            )
            return principal if await credential_active(principal, connection.url.path) else None
        except Exception:
            return None

    # 2. Paired device token
    device_token = connection.headers.get("x-device-token", "").strip()
    if device_token:
        principal = await _authenticate_device_token(device_token)
        if principal and await credential_active(principal, connection.url.path):
            return principal
        return None

    # 3. Owner X-API-Key (backward compatibility for CLI, bridges, existing tests)
    supplied_key = connection.headers.get("x-api-key", "")
    expected = get_settings().server.secret_key
    if (
        supplied_key
        and secret_is_configured(expected)
        and hmac.compare_digest(supplied_key.encode("utf-8"), expected.encode("utf-8"))
    ):
        return AuthPrincipal(
            user_id=1,
            username="owner",
            role="admin",
            organization_id=1,
            auth_type="api_key",
            scopes=("*",),
        )

    # 4. Strict local loopback bypass ONLY when auth not required & not behind proxy
    client_host = connection.client.host if connection.client else None
    if (
        not authentication_required()
        and client_host in LOOPBACK_HOSTS
        and connection.url.hostname in LOOPBACK_HOSTS
        and not is_proxied_request(connection)
    ):
        return local_owner_principal()

    return None


async def _authenticate_device_token(raw_token: str) -> AuthPrincipal | None:
    """Validate a paired, non-revoked device credential against the DB."""
    from jarvis.database.core import AsyncSessionLocal
    from jarvis.database.models import Device, User

    digest = hash_token(raw_token)
    try:
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(Device, User)
                .join(User, Device.user_id == User.id)
                .where(Device.token_hash == digest, Device.is_revoked.is_(False))
            )
            row = result.first()
            if row is None:
                return None
            device, user = row
            if not user.is_active or device.organization_id != user.organization_id:
                return None
            device.last_seen_at = datetime.now(UTC)
            await session.commit()
            return AuthPrincipal(
                user_id=user.id,
                username=user.username,
                role=user.role,
                organization_id=device.organization_id or user.organization_id,
                auth_type="device",
                device_id=device.device_id,
                device_type=device.device_type,
                scopes=tuple(device.scopes or ()),
            )
    except Exception:
        return None


def issue_websocket_ticket(
    audience: str,
    principal: str | AuthPrincipal = "owner",
) -> dict[str, int | str]:
    """Issue a short-lived, single-use credential for a WebSocket or SSE stream."""
    now = time.monotonic()
    for existing_ticket, (_, _, expires_at) in list(_ws_tickets.items()):
        if expires_at <= now:
            _ws_tickets.pop(existing_ticket, None)

    if isinstance(principal, str):
        principal = local_owner_principal()
    if len(_ws_tickets) >= 4096:
        raise HTTPException(429, "Too many pending stream tickets")
    ticket = secrets.token_urlsafe(32)
    _ws_tickets[ticket] = (principal, audience, now + _WS_TICKET_TTL_SECONDS)
    return {"ticket": ticket, "expires_in": _WS_TICKET_TTL_SECONDS}


def consume_websocket_ticket(ticket: str, audience: str) -> bool:
    """Consume a WebSocket ticket exactly once if it is still valid."""
    return consume_websocket_ticket_principal(ticket, audience) is not None


def consume_websocket_ticket_principal(ticket: str, audience: str) -> AuthPrincipal | None:
    """Consume a WebSocket ticket once and return its bound AuthPrincipal."""
    entry = _ws_tickets.get(ticket)
    if entry is None:
        return None
    principal, intended_audience, expires_at = entry
    if expires_at <= time.monotonic():
        _ws_tickets.pop(ticket, None)
        return None
    if intended_audience != audience:
        return None
    del _ws_tickets[ticket]
    return principal


async def authenticate_websocket(websocket: WebSocket) -> bool:
    """Authenticate a WebSocket handshake via single-use ticket, JWT, device token, or API key."""
    ticket = websocket.query_params.get("ticket")
    if ticket:
        # Uvicorn logs the raw ASGI query string on both acceptance and rejection.
        websocket.scope["query_string"] = b""
    if origin_allowed(websocket):
        if ticket:
            principal = consume_websocket_ticket_principal(ticket, websocket.url.path)
            if principal is not None and await credential_active(principal, websocket.url.path):
                websocket.state.principal = principal
                return True
        else:
            principal = await resolve_principal_from_connection(websocket)
            if principal is not None:
                websocket.state.principal = principal
                return True

    try:
        await websocket.close(code=1008, reason="Unauthorized")
    except Exception:
        pass
    return False


# ---------------------------------------------------------------------------
# FastAPI Dependencies for Routes
# ---------------------------------------------------------------------------
async def get_current_principal(request: Request) -> AuthPrincipal:
    """Return the authenticated principal attached by middleware or resolve on demand."""
    principal: AuthPrincipal | None = getattr(request.state, "principal", None)
    if principal is None:
        principal = await resolve_principal_from_connection(request)
        if principal is not None:
            request.state.principal = principal
    if principal is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    return principal


def require_roles(*allowed_roles: str):
    """FastAPI dependency enforcing authenticated role membership."""
    allowed_set = set(allowed_roles)

    async def _dependency(
        principal: AuthPrincipal = Depends(get_current_principal),
    ) -> AuthPrincipal:
        if not security_manager.has_any_role(principal.role, allowed_set):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{principal.role}' is not authorized for this action",
            )
        return principal

    return _dependency


async def workspace_owner(principal: AuthPrincipal = Depends(get_current_principal)) -> None:
    if (
        principal.user_id != 1
        or not principal.is_admin
        or principal.device_id
        or get_settings().server.deployment_profile == "public_demo"
    ):
        raise HTTPException(403, "Local workspace access requires an owner session")
