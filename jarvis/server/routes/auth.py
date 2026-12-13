"""
Jarvis OS — Authentication, Session & Device Pairing Routes.

Provides JWT login/registration/refresh/logout, isolated demo login,
current principal introspection, and per-device credential pairing & revocation.
"""

from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from jarvis.config.settings import get_settings
from jarvis.database.core import get_db
from jarvis.database.models import Device, Organization, User, UserSession
from jarvis.security.audit import log_action
from jarvis.security.manager import hash_password, hash_token, security_manager, verify_password
from jarvis.server.auth import AuthPrincipal, get_current_principal, require_roles

router = APIRouter(prefix="/auth", tags=["Auth"])


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=64)
    password: str = Field(..., min_length=6, max_length=128)
    email: str | None = Field(default=None, max_length=160)
    role: str = Field(default="user")
    organization_name: str | None = Field(default=None, max_length=120)


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=80)
    password: str = Field(..., min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(..., min_length=16)


class DevicePairRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    device_type: str = Field(default="pc", pattern="^(pc|mobile|web|bridge)$")
    scopes: list[str] = Field(default_factory=lambda: ["companion:read", "notifications:receive"])


async def _ensure_default_org(db: AsyncSession, name: str = "Default Organization") -> Organization:
    slug = "".join(ch if ch.isalnum() else "-" for ch in name.lower()).strip("-") or "default"
    result = await db.execute(select(Organization).where(Organization.slug == slug))
    org = result.scalar_one_or_none()
    if org is None:
        org = Organization(slug=slug, name=name)
        db.add(org)
        await db.flush()
    return org


_LOCAL_OWNER = "__jarvis_local_owner__"


async def reserve_local_owner() -> None:
    """Give the legacy principal real foreign keys before the first API write."""
    from jarvis.database import core

    if core.engine is None:
        return
    async with core.AsyncSessionLocal.begin() as db:
        if await db.scalar(select(User.id).limit(1)) is not None:
            return
        if await db.scalar(select(Organization.id).limit(1)) is not None:
            return
        org = await _ensure_default_org(db)
        user = User(username=_LOCAL_OWNER, role="admin", organization_id=org.id)
        db.add(user)
        await db.flush()
        if (user.id, org.id) != (1, 1):
            raise RuntimeError("Existing identity sequence requires manual owner reconciliation")


async def _issue_session_tokens(
    db: AsyncSession,
    user: User,
    request: Request,
) -> dict:
    settings = get_settings().server
    session_id = f"sess_{secrets.token_hex(12)}"
    access_token = security_manager.create_access_token(
        user_id=user.id,
        username=user.username,
        role=user.role,
        organization_id=user.organization_id,
        scopes=["*"] if user.id == 1 and user.role == "admin" else [],
        ttl_minutes=settings.jwt_access_ttl_minutes,
        session_id=session_id,
    )
    refresh_token = security_manager.create_refresh_token(
        user_id=user.id,
        session_id=session_id,
        ttl_days=settings.jwt_refresh_ttl_days,
    )
    session_row = UserSession(
        session_id=session_id,
        user_id=user.id,
        refresh_token_hash=hash_token(refresh_token),
        user_agent=request.headers.get("user-agent", "")[:250],
        ip_address=request.client.host if request.client else "",
        expires_at=datetime.now(UTC) + timedelta(days=settings.jwt_refresh_ttl_days),
    )
    db.add(session_row)
    await db.commit()
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "expires_in": settings.jwt_access_ttl_minutes * 60,
        "user": {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "role": user.role,
            "organization_id": user.organization_id,
        },
    }


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register_user(
    body: RegisterRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Only the trusted owner can bootstrap the initial administrator."""
    settings = get_settings().server
    count_res = await db.execute(select(func.count(User.id)))
    existing_count = int(count_res.scalar() or 0)

    actor: AuthPrincipal | None = getattr(request.state, "principal", None)
    assigned_role = "user"
    if actor and actor.device_id:
        raise HTTPException(403, "User enrollment requires an interactive session")
    if body.username.casefold() in {_LOCAL_OWNER, "demo_user"}:
        raise HTTPException(409, "Reserved account name")
    reserved = await db.get(User, 1)
    claim = bool(
        reserved
        and reserved.username == _LOCAL_OWNER
        and reserved.password_hash is None
        and reserved.organization_id == 1
        and reserved.role == "admin"
        and reserved.is_active
    )
    if existing_count == 0 or claim:
        if not (
            actor
            and actor.is_admin
            and actor.user_id == 1
            and actor.auth_type in {"local_owner", "api_key"}
        ):
            raise HTTPException(403, "Owner authentication is required for initial setup")
        assigned_role = "admin"
    elif actor and actor.is_admin:
        if body.role not in {"admin", "manager", "employee", "user", "customer", "demo", "viewer"}:
            raise HTTPException(status_code=400, detail="Invalid role")
        assigned_role = body.role
    elif settings.allow_self_registration:
        assigned_role = "demo" if settings.deployment_profile == "public_demo" else "user"
    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Self-registration is disabled; contact an administrator",
        )

    dup = await db.execute(select(User).where(User.username == body.username))
    if dup.scalar_one_or_none() is not None:
        raise HTTPException(status_code=409, detail="Username already exists")

    if existing_count and not (actor and actor.is_admin) and body.organization_name:
        raise HTTPException(403, "Only an administrator may select an organization")
    if claim and reserved is not None:
        org = await db.get(Organization, 1)
        if org is None:
            raise HTTPException(409, "Owner organization is missing")
        result = await db.execute(
            update(User)
            .where(
                User.id == 1,
                User.username == _LOCAL_OWNER,
                User.password_hash.is_(None),
                User.organization_id == 1,
                User.role == "admin",
                User.is_active.is_(True),
            )
            .values(
                username=body.username, email=body.email, password_hash=hash_password(body.password)
            )
        )
        if result.rowcount != 1:
            raise HTTPException(409, "Owner has already been registered")
        if body.organization_name:
            org.name = body.organization_name
        user = reserved
        await db.refresh(user)
    else:
        if existing_count and actor and actor.is_admin:
            org = (
                await db.get(Organization, actor.organization_id) if actor.organization_id else None
            )
            if org is None:
                raise HTTPException(403, "Administrator organization is missing")
            if body.organization_name and body.organization_name != org.name:
                if actor.user_id != 1 or actor.organization_id != 1:
                    raise HTTPException(403, "Registration is restricted to your organization")
                org = await _ensure_default_org(db, body.organization_name)
        else:
            org = await _ensure_default_org(db, body.organization_name or "Default Organization")
        user = User(
            username=body.username,
            email=body.email,
            password_hash=hash_password(body.password),
            role=assigned_role,
            organization_id=org.id,
            is_active=True,
        )
        db.add(user)
    await db.flush()

    await log_action(
        db,
        action="auth.user_registered",
        user_id=actor.user_id if actor else user.id,
        organization_id=org.id,
        actor_role=actor.role if actor else assigned_role,
        resource_type="user",
        resource_id=str(user.id),
        correlation_id=getattr(request.state, "correlation_id", None),
        details={"username": user.username, "role": assigned_role},
    )
    return await _issue_session_tokens(db, user, request)


@router.post("/login")
async def login(
    body: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Authenticate with username & password and issue JWT access + refresh tokens."""
    result = await db.execute(select(User).where(User.username == body.username))
    user = result.scalar_one_or_none()
    if user is None or not user.is_active or not verify_password(body.password, user.password_hash):
        await log_action(
            db,
            action="auth.login_failed",
            user_id=user.id if user else None,
            outcome="denied",
            correlation_id=getattr(request.state, "correlation_id", None),
            details={"username": body.username},
        )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    await log_action(
        db,
        action="auth.login_success",
        user_id=user.id,
        organization_id=user.organization_id,
        actor_role=user.role,
        correlation_id=getattr(request.state, "correlation_id", None),
        details={"username": user.username},
    )
    return await _issue_session_tokens(db, user, request)


@router.post("/demo-login")
async def demo_login(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Issue a sandboxed demo session (only in public_demo or local_dev profiles)."""
    profile = get_settings().server.deployment_profile
    if profile not in ("public_demo", "local_dev"):
        raise HTTPException(status_code=403, detail="Demo login is disabled in this profile")

    org = await _ensure_default_org(db, "Demo Sandbox")
    if org.id == 1:
        raise HTTPException(403, "Demo workspace must be separate from the owner")
    res = await db.execute(select(User).where(User.username == "demo_user"))
    user = res.scalar_one_or_none()
    if user is None:
        user = User(
            username="demo_user",
            email="demo@jarvis.local",
            password_hash=hash_password(secrets.token_urlsafe(18)),
            role="demo",
            organization_id=org.id,
            is_active=True,
        )
        db.add(user)
        await db.flush()
    if not user.is_active or user.role != "demo" or user.organization_id != org.id:
        raise HTTPException(403, "Demo session unavailable")
    return await _issue_session_tokens(db, user, request)


@router.post("/refresh")
async def refresh_session(
    body: RefreshRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Validate and rotate a refresh token session."""
    try:
        payload = security_manager.decode_token(body.refresh_token, expected_type="refresh")
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc

    sid = str(payload.get("sid", ""))
    token_digest = hash_token(body.refresh_token)
    res = await db.execute(
        select(UserSession, User)
        .join(User, UserSession.user_id == User.id)
        .where(
            UserSession.session_id == sid,
            UserSession.refresh_token_hash == token_digest,
            UserSession.revoked_at.is_(None),
        )
    )
    row = res.first()
    if row is None:
        raise HTTPException(status_code=401, detail="Session invalid or revoked")

    session_row, user = row
    exp = session_row.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=UTC)
    if exp <= datetime.now(UTC) or not user.is_active:
        raise HTTPException(status_code=401, detail="Session expired")

    # The conditional update and replacement session commit in the same transaction.
    now = datetime.now(UTC)
    claimed = await db.execute(
        update(UserSession)
        .where(
            UserSession.session_id == sid,
            UserSession.user_id == user.id,
            UserSession.refresh_token_hash == token_digest,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
        )
        .values(revoked_at=now)
        .execution_options(synchronize_session=False)
    )
    if claimed.rowcount != 1:
        await db.rollback()
        raise HTTPException(401, "Refresh session was already rotated or revoked")
    return await _issue_session_tokens(db, user, request)


@router.post("/logout")
async def logout(
    body: RefreshRequest | None = None,
    principal: AuthPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    """Revoke the provided refresh session (or all active sessions for the current user)."""
    now = datetime.now(UTC)
    if body and body.refresh_token:
        digest = hash_token(body.refresh_token)
        res = await db.execute(
            select(UserSession).where(
                UserSession.refresh_token_hash == digest,
                UserSession.user_id == principal.user_id,
            )
        )
        for sess in res.scalars().all():
            sess.revoked_at = now
    elif principal.user_id:
        res = await db.execute(
            select(UserSession).where(
                UserSession.user_id == principal.user_id,
                UserSession.revoked_at.is_(None),
            )
        )
        for sess in res.scalars().all():
            sess.revoked_at = now

    await log_action(
        db,
        action="auth.logout",
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        actor_role=principal.role,
    )
    return {"status": "logged_out"}


@router.get("/me")
async def get_me(principal: AuthPrincipal = Depends(get_current_principal)):
    """Return the authenticated caller's identity, role, org, and server profile."""
    return {
        "user_id": principal.user_id,
        "username": principal.username,
        "role": principal.role,
        "organization_id": principal.organization_id,
        "auth_type": principal.auth_type,
        "device_id": principal.device_id,
        "scopes": list(principal.scopes),
        "deployment_profile": get_settings().server.deployment_profile,
    }


@router.post("/devices/pair", status_code=status.HTTP_201_CREATED)
async def pair_device(
    body: DevicePairRequest,
    request: Request,
    principal: AuthPrincipal = Depends(require_roles("admin", "manager", "user", "employee")),
    db: AsyncSession = Depends(get_db),
):
    """Issue a scoped, revocable per-device credential (blocked in public_demo)."""
    if get_settings().server.deployment_profile == "public_demo":
        raise HTTPException(
            status_code=403,
            detail="Private device pairing is disabled in public_demo profile",
        )
    if principal.user_id is None:
        raise HTTPException(status_code=400, detail="Authenticated user required to pair device")

    allowed = {"companion:read", "notifications:receive", "chat:send", "voice:use", "events:read"}
    if (
        principal.device_id
        or not body.scopes
        or len(body.scopes) > 32
        or any(
            scope not in allowed
            and not (
                principal.is_admin and scope.startswith("tool:") and len(scope) in range(6, 106)
            )
            for scope in body.scopes
        )
    ):
        raise HTTPException(403, "Device authorization exceeds enrollment permissions")
    # Ensure owner user row exists when pairing via legacy api_key/local_owner
    user_res = await db.execute(select(User).where(User.id == principal.user_id))
    user = user_res.scalar_one_or_none()
    if user is None:
        org = await _ensure_default_org(db)
        user = User(
            id=principal.user_id,
            username=principal.username,
            role=principal.role,
            organization_id=org.id,
        )
        db.add(user)
        await db.flush()

    device_id = f"dev_{secrets.token_hex(8)}"
    raw_token = f"jdv_{secrets.token_urlsafe(32)}"
    device = Device(
        device_id=device_id,
        user_id=user.id,
        organization_id=user.organization_id,
        name=body.name,
        device_type=body.device_type,
        token_hash=hash_token(raw_token),
        scopes=body.scopes,
        is_revoked=False,
    )
    db.add(device)
    await db.flush()
    await log_action(
        db,
        action="device.paired",
        user_id=user.id,
        organization_id=user.organization_id,
        actor_role=principal.role,
        resource_type="device",
        resource_id=device_id,
        correlation_id=getattr(request.state, "correlation_id", None),
        details={"name": body.name, "device_type": body.device_type, "scopes": body.scopes},
    )
    return {
        "device_id": device_id,
        "device_token": raw_token,
        "name": body.name,
        "device_type": body.device_type,
        "scopes": body.scopes,
    }


@router.get("/devices")
async def list_devices(
    principal: AuthPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    """List paired devices owned by the caller (or all org devices for admin)."""
    stmt = select(Device).where(Device.organization_id == principal.organization_id)
    if not principal.is_admin:
        stmt = stmt.where(Device.user_id == principal.user_id)
    res = await db.execute(stmt.order_by(Device.created_at.desc()))
    devices = res.scalars().all()
    return {
        "devices": [
            {
                "device_id": d.device_id,
                "name": d.name,
                "device_type": d.device_type,
                "scopes": d.scopes or [],
                "is_revoked": d.is_revoked,
                "last_seen_at": d.last_seen_at.isoformat() if d.last_seen_at else None,
                "created_at": d.created_at.isoformat() if d.created_at else None,
            }
            for d in devices
        ]
    }


@router.post("/devices/{device_id}/revoke")
async def revoke_device(
    device_id: str,
    request: Request,
    principal: AuthPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    """Revoke a paired device credential immediately."""
    res = await db.execute(
        select(Device).where(
            Device.device_id == device_id,
            Device.organization_id == principal.organization_id,
        )
    )
    device = res.scalar_one_or_none()
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")
    if not principal.is_admin and device.user_id != principal.user_id:
        raise HTTPException(status_code=403, detail="Cannot revoke another user's device")

    device.is_revoked = True
    await log_action(
        db,
        action="device.revoked",
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        actor_role=principal.role,
        resource_type="device",
        resource_id=device_id,
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    return {"status": "revoked", "device_id": device_id}
