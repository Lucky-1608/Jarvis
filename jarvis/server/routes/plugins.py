"""Jarvis OS — Plugin SDK Catalog, Toggle & Honest External Connector Status API."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException
from pydantic import BaseModel, Field

from jarvis.integrations.connectors import connector_registry
from jarvis.plugins.sdk import (
    SDK_VERSION,
    PluginManifest,
    plugin_sdk,
    sync_plugin_manifests_from_package,
)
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


@router.post("/connectors/{connector_id}/probe")
async def probe_connector(
    connector_id: str,
    principal: AuthPrincipal = Depends(require_roles("admin")),
):
    """Run the read-only readiness probe. Never reports success without a 2xx."""
    try:
        return await connector_registry.probe(connector_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/catalog")
async def plugin_catalog(
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Installed plugins plus externally supplied catalog entries and compatibility."""
    sync_plugin_manifests_from_package()
    entries = plugin_sdk.catalog()
    return {
        "sdk_version": SDK_VERSION,
        "count": len(entries),
        "plugins": sorted(entries, key=lambda p: p["plugin_id"]),
    }


class PluginInstallRequest(BaseModel):
    manifest: dict[str, Any] | None = Field(
        default=None, description="Optional manifest for a plugin not yet installed"
    )
    version: str | None = None
    install_dependencies: bool = True


@router.post("/{plugin_id}/install")
async def install_plugin(
    plugin_id: str,
    body: PluginInstallRequest = Body(default=PluginInstallRequest()),
    principal: AuthPrincipal = Depends(require_roles("admin")),
):
    sync_plugin_manifests_from_package()
    manifest = None
    if body.manifest is not None:
        try:
            manifest = PluginManifest(
                plugin_id=str(body.manifest["plugin_id"]),
                name=str(body.manifest.get("name") or body.manifest["plugin_id"]),
                version=str(body.manifest.get("version", "1.0.0")),
                sdk_version=str(body.manifest.get("sdk_version", SDK_VERSION)),
                description=str(body.manifest.get("description", "")),
                author=str(body.manifest.get("author", "Jarvis OS")),
                homepage=str(body.manifest.get("homepage", "")),
                capabilities=list(body.manifest.get("capabilities") or []),
                required_permissions=list(body.manifest.get("required_permissions") or []),
                dependencies=list(body.manifest.get("dependencies") or []),
                min_host_version=str(body.manifest.get("min_host_version", "")),
                max_host_version=str(body.manifest.get("max_host_version", "")),
            )
        except KeyError as exc:
            raise HTTPException(status_code=422, detail=f"Manifest missing field {exc}") from exc
    try:
        if body.install_dependencies and manifest is not None:
            for dep in manifest.dependencies:
                plugin_sdk.install(dep)
        return plugin_sdk.install(plugin_id, manifest=manifest, version=body.version)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


class PluginUpdateRequest(BaseModel):
    version: str = Field(..., min_length=3, max_length=32)


@router.post("/{plugin_id}/update")
async def update_plugin(
    plugin_id: str,
    body: PluginUpdateRequest,
    principal: AuthPrincipal = Depends(require_roles("admin")),
):
    sync_plugin_manifests_from_package()
    try:
        return plugin_sdk.update(plugin_id, body.version)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.delete("/{plugin_id}")
async def uninstall_plugin(
    plugin_id: str,
    principal: AuthPrincipal = Depends(require_roles("admin")),
):
    sync_plugin_manifests_from_package()
    try:
        return plugin_sdk.uninstall(plugin_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/{plugin_id}/permissions")
async def plugin_permissions(
    plugin_id: str,
    granted: str = "",
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Show declared vs granted permissions and whether a tool call would pass."""
    sync_plugin_manifests_from_package()
    granted_set = {p.strip() for p in granted.split(",") if p.strip()}
    try:
        missing = plugin_sdk.missing_permissions(plugin_id, granted_set)
        allowed, reason = plugin_sdk.check_tool_allowed(plugin_id, granted_set)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    manifest = plugin_sdk.get(plugin_id)
    return {
        "plugin_id": plugin_id,
        "required_permissions": manifest.required_permissions if manifest else [],
        "granted_permissions": sorted(granted_set),
        "missing_permissions": missing,
        "tool_execution_allowed": allowed,
        "reason": reason,
    }


@router.get("/logs")
async def plugin_logs(
    limit: int = 50,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    logs = plugin_sdk.get_logs(limit=limit)
    return {"count": len(logs), "logs": logs}
