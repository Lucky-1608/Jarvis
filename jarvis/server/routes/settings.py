"""
Jarvis OS — Settings Routes (RBAC-Protected, Sanitized & Audited).

Never exposes raw provider credentials to frontend clients.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from jarvis.config.settings import get_settings
from jarvis.database.core import get_db
from jarvis.database.models import OAuthAccount
from jarvis.security.audit import log_action
from jarvis.server.auth import AuthPrincipal, get_current_principal, require_roles
from jarvis.utils.env_updater import update_env_file

logger = structlog.get_logger(__name__)
router = APIRouter()


def mask_key(key: str, prefix: str = "sk-") -> str | None:
    if not key:
        return None
    if len(key) < 8:
        return f"{prefix}***"
    return f"{prefix}***"


@router.get("/keys")
async def get_api_keys(
    principal: AuthPrincipal = Depends(require_roles("admin")),
):
    """Return configured status (never raw credentials) for AI providers."""
    return {
        "opencode": bool(os.getenv("OPENCODE_API_KEY") or os.getenv("OPENCODE_API_KEYS")),
        "nvidia": bool(os.getenv("NVIDIA_API_KEY") or os.getenv("NVIDIA_API_KEYS")),
        "groq": bool(os.getenv("GROQ_API_KEY") or os.getenv("GROQ_API_KEYS")),
        "gemini": bool(os.getenv("GEMINI_API_KEY") or os.getenv("GEMINI_API_KEYS")),
        "jina": bool(os.getenv("JINA_API_KEY")),
        "ollama_gateway": get_settings().ollama_gateway.is_configured,
        "ollama_cloud": bool(
            os.getenv("OLLAMA_CLOUD_API_KEY") or os.getenv("OLLAMA_CLOUD_API_KEYS")
        ),
        "openrouter": bool(os.getenv("OPENROUTER_API_KEY") or os.getenv("OPENROUTER_API_KEYS")),
        "ollama_cloud_url": os.getenv("OLLAMA_CLOUD_BASE_URL", "https://ollama.com"),
    }


@router.get("/integrations")
async def get_integrations_status(
    principal: AuthPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    """Return OAuth & bridge integration statuses scoped to the caller."""
    stmt = select(OAuthAccount)
    if principal.user_id is not None:
        stmt = stmt.where(OAuthAccount.user_id == principal.user_id)
    result = await db.execute(stmt)
    accounts = result.scalars().all()

    def _account_info(acc: OAuthAccount) -> dict:
        info = {
            "id": acc.id,
            "account_id": acc.account_id,
            "label": getattr(acc, "label", None),
            "scopes": getattr(acc, "scopes", None),
        }
        expires = getattr(acc, "token_expires_at", None)
        if expires:
            info["token_expires_at"] = expires.isoformat()
            info["token_active"] = (
                datetime.now(UTC) < expires.replace(tzinfo=UTC)
                if expires.tzinfo is None
                else datetime.now(UTC) < expires
            )
        else:
            info["token_expires_at"] = None
            info["token_active"] = None
        return info

    return {
        "google": [_account_info(acc) for acc in accounts if acc.provider == "google"],
        "notion": [_account_info(acc) for acc in accounts if acc.provider == "notion"],
        "github": [_account_info(acc) for acc in accounts if acc.provider == "github"],
        "whatsapp": bool(os.getenv("WHATSAPP_OWNER_NUMBER")) if principal.is_admin else False,
        "telegram": bool(os.getenv("TELEGRAM_BOT_TOKEN")) if principal.is_admin else False,
    }


@router.get("/plugins")
async def get_plugin_keys(
    principal: AuthPrincipal = Depends(require_roles("admin")),
):
    return {
        "github_token": mask_key(os.getenv("GITHUB_TOKEN", ""), "ghp_"),
        "homeassistant_url": bool(os.getenv("HOMEASSISTANT_URL", "")),
        "eth_rpc_url": bool(os.getenv("ETH_RPC_URL", "")),
        "database_url": bool(os.getenv("DATABASE_URL", "")),
    }


@router.get("/system")
async def get_system_settings(
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Return non-secret system settings."""
    settings = get_settings()
    return {
        "ai_tool_selector_enabled": settings.ai_tool_selector_enabled,
        "deployment_profile": settings.server.deployment_profile,
        "primary_provider": settings.effective_ai_primary_provider,
        "fallback_providers": settings.effective_ai_fallback_providers,
        "rate_limit_rpm": settings.server.rate_limit_rpm,
        "local_first_privacy": settings.server.local_first_privacy,
    }


class SystemSettingsUpdate(BaseModel):
    ai_tool_selector_enabled: bool


@router.post("/system")
async def update_system_settings(
    data: SystemSettingsUpdate,
    request: Request,
    principal: AuthPrincipal = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
):
    settings = get_settings()
    settings.ai_tool_selector_enabled = data.ai_tool_selector_enabled

    env_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))), ".env"
    )
    try:
        update_env_file(
            env_path,
            {"AI_TOOL_SELECTOR_ENABLED": "true" if data.ai_tool_selector_enabled else "false"},
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    await log_action(
        db,
        action="settings.system_updated",
        user_id=principal.user_id,
        actor_role=principal.role,
        correlation_id=getattr(request.state, "correlation_id", None),
        details={"ai_tool_selector_enabled": data.ai_tool_selector_enabled},
    )
    return {"success": True, "ai_tool_selector_enabled": settings.ai_tool_selector_enabled}


@router.post("/plugins")
async def update_plugin_keys(
    keys: dict[str, str],
    request: Request,
    principal: AuthPrincipal = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
):
    env_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))), ".env"
    )
    key_mapping = {
        "github_token": "GITHUB_TOKEN",
        "homeassistant_url": "HOMEASSISTANT_URL",
        "eth_rpc_url": "ETH_RPC_URL",
        "database_url": "DATABASE_URL",
        "telegram_bot_token": "TELEGRAM_BOT_TOKEN",
        "whatsapp_owner_number": "WHATSAPP_OWNER_NUMBER",
    }

    updates: dict[str, str] = {}
    for k, v in keys.items():
        if k in key_mapping and v and "***" not in v and "..." not in v:
            updates[key_mapping[k]] = v

    if updates:
        try:
            update_env_file(env_path, updates)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        await log_action(
            db,
            action="settings.plugins_updated",
            user_id=principal.user_id,
            actor_role=principal.role,
            correlation_id=getattr(request.state, "correlation_id", None),
            details={"updated_keys": list(updates.keys())},
        )

    return {"success": True, "updated_keys": list(updates.keys())}


@router.post("/keys")
async def update_api_keys(
    keys: dict[str, str],
    request: Request,
    principal: AuthPrincipal = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
):
    env_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))), ".env"
    )
    key_mapping = {
        "opencode": "OPENCODE_API_KEY",
        "nvidia": "NVIDIA_API_KEY",
        "groq": "GROQ_API_KEY",
        "gemini": "GEMINI_API_KEY",
        "jina": "JINA_API_KEY",
        "openrouter": "OPENROUTER_API_KEY",
    }

    updates: dict[str, str] = {}
    for k, v in keys.items():
        if k in key_mapping and v and "***" not in v and "..." not in v:
            updates[key_mapping[k]] = v

    if updates:
        try:
            update_env_file(env_path, updates)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        for k, v in updates.items():
            os.environ[k] = v
            if k == "GROQ_API_KEY":
                os.environ["GROQ_API_KEYS"] = v
        await log_action(
            db,
            action="settings.api_keys_updated",
            user_id=principal.user_id,
            actor_role=principal.role,
            correlation_id=getattr(request.state, "correlation_id", None),
            details={"updated_keys": list(updates.keys())},
        )

    return {"success": True, "updated_keys": list(updates.keys())}
