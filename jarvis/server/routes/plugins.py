"""Jarvis OS — Plugin SDK Catalog, Toggle & Honest External Connector Status API."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from jarvis.plugins.sdk import SDK_VERSION, plugin_sdk, sync_plugin_manifests_from_package
from jarvis.server.auth import AuthPrincipal, get_current_principal, require_roles

router = APIRouter(prefix="/plugins", tags=["Plugins & Integrations"])


@router.get("")
async def list_plugins(principal: AuthPrincipal = Depends(get_current_principal)):
    items = sync_plugin_manifests_from_package()
    return {"sdk_version": SDK_VERSION, "count": len(items), "plugins": items}


@router.post("/{plugin_id}/enable")
async def enable_plugin(
    plugin_id: str,
    principal: AuthPrincipal = Depends(require_roles("admin")),
):
    sync_plugin_manifests_from_package()
    try:
        return plugin_sdk.set_enabled(plugin_id, True)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{plugin_id}/disable")
async def disable_plugin(
    plugin_id: str,
    principal: AuthPrincipal = Depends(require_roles("admin")),
):
    sync_plugin_manifests_from_package()
    try:
        return plugin_sdk.set_enabled(plugin_id, False)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/connectors")
async def list_connectors(principal: AuthPrincipal = Depends(get_current_principal)):
    connectors = plugin_sdk.get_connector_statuses()
    return {"count": len(connectors), "connectors": connectors}


@router.get("/logs")
async def plugin_logs(
    limit: int = 50,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    logs = plugin_sdk.get_logs(limit=limit)
    return {"count": len(logs), "logs": logs}
