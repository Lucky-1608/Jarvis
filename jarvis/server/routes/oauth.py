"""
Jarvis OS — OAuth Routes (Owner-Bound & Encrypted at Rest).

API endpoints for initiating and handling OAuth2 callbacks with:
- Authenticated owner binding via session state
- Fernet encryption at rest for access_token and refresh_token
- User-scoped account management (disconnect, label, refresh)
- Persistent audit logging
"""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from jarvis.database.core import get_db
from jarvis.database.models import OAuthAccount, User
from jarvis.integrations.oauth import (
    get_github_auth_url,
    get_google_auth_url,
    get_notion_auth_url,
    oauth,
)
from jarvis.security.audit import log_action
from jarvis.security.manager import security_manager
from jarvis.server.auth import AuthPrincipal, get_current_principal

logger = structlog.get_logger(__name__)
router = APIRouter()


async def _ensure_user_row(db: AsyncSession, principal: AuthPrincipal) -> int:
    if principal.user_id is not None:
        res = await db.execute(select(User).where(User.id == principal.user_id))
        existing = res.scalar_one_or_none()
        if existing is not None:
            return existing.id
    res = await db.execute(select(User).where(User.username == principal.username))
    user = res.scalar_one_or_none()
    if user is None:
        user = User(
            id=principal.user_id if principal.user_id else None,
            username=principal.username,
            role=principal.role,
            organization_id=principal.organization_id,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
    return user.id


@router.get("/login/google")
async def login_google(
    request: Request,
    principal: AuthPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    """Initiate owner-bound Google OAuth flow."""
    if os.getenv("GOOGLE_CLIENT_ID", "stub_client_id") == "stub_client_id":
        return {
            "error": "Not Configured",
            "message": (
                "Please configure GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in your .env file."
            ),
        }
    user_id = await _ensure_user_row(db, principal)
    request.session["oauth_user_id"] = user_id
    redirect_uri = str(request.url_for("auth_google_callback"))
    return await get_google_auth_url(request, redirect_uri)


@router.get("/auth/google/callback")
async def auth_google_callback(request: Request, db: AsyncSession = Depends(get_db)):
    """Handle Google OAuth callback and store tokens encrypted at rest."""
    frontend_url = os.getenv("FRONTEND_URL", "http://localhost:5173")
    user_id = request.session.pop("oauth_user_id", None)
    if not user_id:
        raise HTTPException(
            status_code=403, detail="OAuth session missing initiating owner context"
        )

    try:
        token = await oauth.google.authorize_access_token(request)
        userinfo = token.get("userinfo")
        if userinfo:
            email = userinfo.get("email")
            expires_in = token.get("expires_in", 3600)
            token_expires_at = datetime.now(UTC) + timedelta(seconds=int(expires_in))
            granted_scopes = token.get("scope", "")

            result = await db.execute(
                select(OAuthAccount).where(
                    OAuthAccount.user_id == int(user_id),
                    OAuthAccount.provider == "google",
                    OAuthAccount.account_id == email,
                )
            )
            account = result.scalar_one_or_none()
            if not account:
                account = OAuthAccount(user_id=int(user_id), provider="google", account_id=email)
                db.add(account)

            account.access_token = security_manager.encrypt_key(token.get("access_token", ""))
            account.token_expires_at = token_expires_at
            account.scopes = granted_scopes
            if token.get("refresh_token"):
                account.refresh_token = security_manager.encrypt_key(token.get("refresh_token", ""))
            await db.flush()
            await log_action(
                db,
                action="oauth.google.linked",
                user_id=int(user_id),
                resource_type="oauth_account",
                resource_id=email,
            )
            return RedirectResponse(url=f"{frontend_url}/settings")
    except Exception as exc:
        logger.error("oauth.google.error", error=str(exc))
        return RedirectResponse(url=f"{frontend_url}/settings?error=Google_Auth_Failed")
    return RedirectResponse(url=f"{frontend_url}/settings?error=Google_Auth_Failed")


@router.delete("/google/{account_id}")
async def disconnect_google_account(
    account_id: str,
    principal: AuthPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    """Disconnect (delete) a Google account owned by the caller."""
    stmt = select(OAuthAccount).where(
        OAuthAccount.provider == "google",
        OAuthAccount.account_id == account_id,
    )
    if not principal.is_admin:
        stmt = stmt.where(OAuthAccount.user_id == principal.user_id)
    result = await db.execute(stmt)
    account = result.scalar_one_or_none()
    if not account:
        raise HTTPException(status_code=404, detail=f"Google account '{account_id}' not found")

    await db.delete(account)
    await log_action(
        db,
        action="oauth.google.disconnected",
        user_id=principal.user_id,
        actor_role=principal.role,
        resource_type="oauth_account",
        resource_id=account_id,
    )
    return {"message": f"Disconnected Google account: {account_id}"}


class LabelUpdate(BaseModel):
    label: str


@router.patch("/google/{account_id}")
async def update_google_account_label(
    account_id: str,
    data: LabelUpdate,
    principal: AuthPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    """Update the label (e.g., 'Work', 'Personal') for a caller-owned Google account."""
    stmt = select(OAuthAccount).where(
        OAuthAccount.provider == "google",
        OAuthAccount.account_id == account_id,
    )
    if not principal.is_admin:
        stmt = stmt.where(OAuthAccount.user_id == principal.user_id)
    result = await db.execute(stmt)
    account = result.scalar_one_or_none()
    if not account:
        raise HTTPException(status_code=404, detail=f"Google account '{account_id}' not found")

    account.label = data.label
    await db.commit()
    return {"message": f"Label updated to '{data.label}'", "account_id": account_id}


@router.post("/google/{account_id}/refresh")
async def force_refresh_google_token(
    account_id: str,
    principal: AuthPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    """Force-refresh the access token for a caller-owned Google account."""
    from jarvis.integrations.google_client import GoogleClient

    stmt = select(OAuthAccount).where(
        OAuthAccount.provider == "google",
        OAuthAccount.account_id == account_id,
    )
    if not principal.is_admin:
        stmt = stmt.where(OAuthAccount.user_id == principal.user_id)
    result = await db.execute(stmt)
    account = result.scalar_one_or_none()
    if not account:
        raise HTTPException(status_code=404, detail=f"Google account '{account_id}' not found")

    if not account.refresh_token:
        raise HTTPException(
            status_code=400,
            detail="No refresh token available. Please disconnect and reconnect this account.",
        )

    client = GoogleClient(db, account)
    success = await client._refresh_access_token()
    if not success:
        raise HTTPException(status_code=500, detail="Token refresh failed")

    return {
        "message": "Token refreshed successfully",
        "account_id": account_id,
        "expires_at": account.token_expires_at.isoformat() if account.token_expires_at else None,
    }


@router.get("/login/notion")
async def login_notion(
    request: Request,
    principal: AuthPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    if os.getenv("NOTION_CLIENT_ID", "stub_client_id") == "stub_client_id":
        return {
            "error": "Not Configured",
            "message": (
                "Please configure NOTION_CLIENT_ID and NOTION_CLIENT_SECRET in your .env file."
            ),
        }
    user_id = await _ensure_user_row(db, principal)
    request.session["oauth_user_id"] = user_id
    redirect_uri = str(request.url_for("auth_notion_callback"))
    return await get_notion_auth_url(request, redirect_uri)


@router.get("/auth/notion/callback")
async def auth_notion_callback(request: Request, db: AsyncSession = Depends(get_db)):
    frontend_url = os.getenv("FRONTEND_URL", "http://localhost:5173")
    user_id = request.session.pop("oauth_user_id", None)
    if not user_id:
        raise HTTPException(
            status_code=403, detail="OAuth session missing initiating owner context"
        )
    try:
        token = await oauth.notion.authorize_access_token(request)
        bot_id = token.get("bot_id", "default_notion_bot")
        result = await db.execute(
            select(OAuthAccount).where(
                OAuthAccount.user_id == int(user_id),
                OAuthAccount.provider == "notion",
                OAuthAccount.account_id == bot_id,
            )
        )
        account = result.scalar_one_or_none()
        if not account:
            account = OAuthAccount(user_id=int(user_id), provider="notion", account_id=bot_id)
            db.add(account)

        account.access_token = security_manager.encrypt_key(token.get("access_token", ""))
        await log_action(
            db,
            action="oauth.notion.linked",
            user_id=int(user_id),
            resource_type="oauth_account",
            resource_id=bot_id,
        )
        return RedirectResponse(url=f"{frontend_url}/settings")
    except Exception as exc:
        logger.error("oauth.notion.error", error=str(exc))
        return RedirectResponse(url=f"{frontend_url}/settings?error=Notion_Auth_Failed")


@router.get("/login/github")
async def login_github(
    request: Request,
    principal: AuthPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    if os.getenv("GITHUB_CLIENT_ID", "stub_client_id") == "stub_client_id":
        return {
            "error": "Not Configured",
            "message": (
                "Please configure GITHUB_CLIENT_ID and GITHUB_CLIENT_SECRET in your .env file."
            ),
        }
    user_id = await _ensure_user_row(db, principal)
    request.session["oauth_user_id"] = user_id
    redirect_uri = str(request.url_for("auth_github_callback"))
    return await get_github_auth_url(request, redirect_uri)


@router.get("/auth/github/callback")
async def auth_github_callback(request: Request, db: AsyncSession = Depends(get_db)):
    frontend_url = os.getenv("FRONTEND_URL", "http://localhost:5173")
    user_id = request.session.pop("oauth_user_id", None)
    if not user_id:
        raise HTTPException(
            status_code=403, detail="OAuth session missing initiating owner context"
        )
    try:
        token = await oauth.github.authorize_access_token(request)
        resp = await oauth.github.get("user", token=token)
        profile = resp.json()
        username = profile.get("login")
        result = await db.execute(
            select(OAuthAccount).where(
                OAuthAccount.user_id == int(user_id),
                OAuthAccount.provider == "github",
                OAuthAccount.account_id == username,
            )
        )
        account = result.scalar_one_or_none()
        if not account:
            account = OAuthAccount(user_id=int(user_id), provider="github", account_id=username)
            db.add(account)

        account.access_token = security_manager.encrypt_key(token.get("access_token", ""))
        await log_action(
            db,
            action="oauth.github.linked",
            user_id=int(user_id),
            resource_type="oauth_account",
            resource_id=username,
        )
        return RedirectResponse(url=f"{frontend_url}/settings")
    except Exception as exc:
        logger.error("oauth.github.error", error=str(exc))
        return RedirectResponse(url=f"{frontend_url}/settings?error=GitHub_Auth_Failed")
