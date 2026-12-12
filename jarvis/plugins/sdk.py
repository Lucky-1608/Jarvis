"""
Jarvis OS — Versioned Plugin SDK, Catalog & Honest External Connector Status.

Preserves original `Plugin`, `PluginMetadata`, `PluginHealth`, `PluginManager`
contracts while adding versioned `PluginManifest`, permission declarations,
enable/disable state, execution logs, and honest connector readiness probes.
"""

from __future__ import annotations

import importlib
import importlib.util
import json
import os
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import structlog

from jarvis.config.settings import PROJECT_ROOT
from jarvis.events.bus import EventBus, EventHandler, get_event_bus
from jarvis.tools.base import Tool
from jarvis.tools.registry import ToolRegistry

logger = structlog.get_logger(__name__)

SDK_VERSION = "1.0.0"
_STATE_FILE = Path(PROJECT_ROOT) / "data" / "plugins_state.json"


@dataclass
class PluginMetadata:
    """Descriptive information about a plugin."""

    name: str
    version: str
    description: str
    author: str = ""
    homepage: str = ""
    requires: list[str] = field(default_factory=list)


@dataclass
class PluginHealth:
    """Health status of a plugin."""

    name: str
    healthy: bool
    message: str = ""
    latency_ms: float = 0.0


class Plugin(ABC):
    """Abstract base class for class-based Jarvis plugins."""

    @abstractmethod
    def metadata(self) -> PluginMetadata: ...

    @abstractmethod
    async def register(self, bus: EventBus) -> None: ...

    @abstractmethod
    def tools(self) -> list[Tool]: ...

    def events(self) -> dict[str, EventHandler]:
        return {}

    def settings(self) -> dict[str, Any]:
        return {}

    async def health_check(self) -> PluginHealth:
        meta = self.metadata()
        return PluginHealth(name=meta.name, healthy=True, message="OK")

    async def unload(self) -> None:
        pass


class PluginManager:
    """Legacy class-based plugin loader preserved for backward compatibility."""

    def __init__(self) -> None:
        self._plugins: dict[str, Plugin] = {}
        self._bus = get_event_bus()

    async def register_plugin(self, plugin: Plugin) -> None:
        meta = plugin.metadata()
        if not meta.name:
            raise ValueError("Plugin must have a name")
        if meta.name in self._plugins:
            logger.warning("plugin_manager.duplicate", name=meta.name)
            return
        for dep in meta.requires:
            if dep not in self._plugins:
                raise RuntimeError(f"Plugin '{meta.name}' requires '{dep}', which is not loaded.")
        await plugin.register(self._bus)
        for event_type, handler in plugin.events().items():
            self._bus.subscribe(event_type, handler)
        self._plugins[meta.name] = plugin

    async def load_from_directory(self, directory: str | Path) -> int:
        path = Path(directory)
        if not path.exists():
            return 0
        count = 0
        for item in path.iterdir():
            if item.suffix == ".py" and not item.name.startswith("_"):
                try:
                    plugin = self._load_plugin_file(item)
                    if plugin:
                        await self.register_plugin(plugin)
                        count += 1
                except Exception as exc:
                    logger.error("plugin_manager.load_error", file=str(item), error=str(exc))
        return count

    def _load_plugin_file(self, filepath: Path) -> Plugin | None:
        spec = importlib.util.spec_from_file_location(filepath.stem, filepath)
        if spec is None or spec.loader is None:
            return None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        factory = getattr(module, "create_plugin", None)
        return factory() if factory else None

    def get(self, name: str) -> Plugin | None:
        return self._plugins.get(name)

    def list_all(self) -> list[PluginMetadata]:
        return [p.metadata() for p in self._plugins.values()]

    def get_all_tools(self) -> list[Tool]:
        tools = []
        for plugin in self._plugins.values():
            tools.extend(plugin.tools())
        return tools

    async def health_check_all(self) -> list[PluginHealth]:
        results = []
        for plugin in self._plugins.values():
            try:
                results.append(await plugin.health_check())
            except Exception as exc:
                meta = plugin.metadata()
                results.append(PluginHealth(name=meta.name, healthy=False, message=str(exc)))
        return results

    async def unload_all(self) -> None:
        for name, plugin in self._plugins.items():
            try:
                await plugin.unload()
            except Exception as exc:
                logger.error("plugin_manager.unload_error", name=name, error=str(exc))
        self._plugins.clear()

    @property
    def count(self) -> int:
        return len(self._plugins)


@dataclass
class PluginManifest:
    plugin_id: str
    name: str
    version: str = "1.0.0"
    sdk_version: str = SDK_VERSION
    description: str = ""
    author: str = "Jarvis OS"
    capabilities: list[str] = field(default_factory=list)
    required_permissions: list[str] = field(default_factory=list)
    enabled: bool = True

    def validate(self) -> list[str]:
        issues: list[str] = []
        if not self.plugin_id or not self.plugin_id.replace("_", "").replace("-", "").isalnum():
            issues.append("plugin_id must be alphanumeric/underscore/hyphen")
        if not self.name:
            issues.append("name is required")
        if not self.sdk_version.startswith("1."):
            issues.append(f"Unsupported SDK major version '{self.sdk_version}' (expected 1.x)")
        return issues

    def to_dict(self) -> dict[str, Any]:
        return {
            "plugin_id": self.plugin_id,
            "name": self.name,
            "version": self.version,
            "sdk_version": self.sdk_version,
            "description": self.description,
            "author": self.author,
            "capabilities": list(self.capabilities),
            "required_permissions": list(self.required_permissions),
            "enabled": self.enabled,
        }


class PluginSDKRegistry:
    """Tracks discovered plugins, manifests, lifecycle state, logs, and connectors."""

    def __init__(self) -> None:
        self._manifests: dict[str, PluginManifest] = {}
        self._execution_logs: list[dict[str, Any]] = []
        self._disabled: set[str] = set()
        self._load_state()

    def _load_state(self) -> None:
        if _STATE_FILE.is_file():
            try:
                data = json.loads(_STATE_FILE.read_text(encoding="utf-8"))
                self._disabled = set(data.get("disabled_plugins") or [])
            except Exception:
                pass

    def _save_state(self) -> None:
        try:
            _STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
            _STATE_FILE.write_text(
                json.dumps({"disabled_plugins": sorted(self._disabled)}, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    def register_manifest(self, manifest: PluginManifest) -> None:
        issues = manifest.validate()
        if issues:
            raise ValueError(f"Invalid plugin manifest '{manifest.plugin_id}': {', '.join(issues)}")
        manifest.enabled = manifest.plugin_id not in self._disabled
        self._manifests[manifest.plugin_id] = manifest

    def list_plugins(self) -> list[dict[str, Any]]:
        return [m.to_dict() for m in self._manifests.values()]

    def set_enabled(self, plugin_id: str, enabled: bool) -> dict[str, Any]:
        if plugin_id not in self._manifests:
            raise KeyError(f"Plugin '{plugin_id}' not found")
        if enabled:
            self._disabled.discard(plugin_id)
        else:
            self._disabled.add(plugin_id)
        self._manifests[plugin_id].enabled = enabled
        self._save_state()
        return self._manifests[plugin_id].to_dict()

    def record_execution(self, plugin_id: str, action: str, status: str, detail: str = "") -> None:
        self._execution_logs.append(
            {
                "timestamp": time.time(),
                "plugin_id": plugin_id,
                "action": action,
                "status": status,
                "detail": detail[:300],
            }
        )
        if len(self._execution_logs) > 200:
            del self._execution_logs[:-200]

    def get_logs(self, limit: int = 50) -> list[dict[str, Any]]:
        return list(reversed(self._execution_logs[-limit:]))

    @staticmethod
    def get_connector_statuses() -> list[dict[str, Any]]:
        """Report honest runtime configuration & connection readiness for external connectors."""
        checks = [
            (
                "github",
                "GitHub",
                bool(os.getenv("GITHUB_TOKEN") or os.getenv("GITHUB_CLIENT_ID")),
                "GITHUB_TOKEN or OAuth",
            ),
            ("gitlab", "GitLab", bool(os.getenv("GITLAB_TOKEN")), "GITLAB_TOKEN"),
            (
                "notion",
                "Notion",
                bool(os.getenv("NOTION_CLIENT_ID") or os.getenv("NOTION_API_KEY")),
                "NOTION_API_KEY or OAuth",
            ),
            ("figma", "Figma", bool(os.getenv("FIGMA_TOKEN")), "FIGMA_TOKEN"),
            (
                "google_workspace",
                "Google Workspace (Gmail/Calendar/Drive/Docs/Sheets)",
                bool(os.getenv("GOOGLE_CLIENT_ID")),
                "GOOGLE_CLIENT_ID / OAuth",
            ),
            ("slack", "Slack", bool(os.getenv("SLACK_BOT_TOKEN")), "SLACK_BOT_TOKEN"),
            ("discord", "Discord", bool(os.getenv("DISCORD_BOT_TOKEN")), "DISCORD_BOT_TOKEN"),
            ("telegram", "Telegram", bool(os.getenv("TELEGRAM_BOT_TOKEN")), "TELEGRAM_BOT_TOKEN"),
            (
                "whatsapp",
                "WhatsApp Bridge",
                bool(os.getenv("WHATSAPP_OWNER_NUMBER")),
                "WHATSAPP_OWNER_NUMBER",
            ),
            (
                "homeassistant",
                "Home Assistant",
                bool(os.getenv("HOMEASSISTANT_URL") and os.getenv("HOMEASSISTANT_TOKEN")),
                "HOMEASSISTANT_URL + HOMEASSISTANT_TOKEN",
            ),
            (
                "docker",
                "Docker Engine",
                bool(os.path.exists("/var/run/docker.sock") or os.getenv("DOCKER_HOST")),
                "Docker daemon / DOCKER_HOST",
            ),
            (
                "s3",
                "S3-Compatible Storage",
                bool(os.getenv("AWS_ACCESS_KEY_ID") or os.getenv("S3_ENDPOINT_URL")),
                "AWS_ACCESS_KEY_ID / S3_ENDPOINT_URL",
            ),
            (
                "cloudflare",
                "Cloudflare",
                bool(os.getenv("CLOUDFLARE_API_TOKEN")),
                "CLOUDFLARE_API_TOKEN",
            ),
            (
                "v_nexus",
                "V-Nexus / LifeOS",
                bool(os.getenv("VNEXUS_PAT") or os.getenv("LIFEOS_PAT")),
                "VNEXUS_PAT (+ VNEXUS_BASE_URL)",
            ),
        ]
        return [
            {
                "id": cid,
                "name": name,
                "configured": configured,
                "status": "configured" if configured else "unconfigured",
                "required_env": req,
            }
            for cid, name, configured, req in checks
        ]


def sync_plugin_manifests_from_package(
    registry: ToolRegistry | None = None,
) -> list[dict[str, Any]]:
    """Discover all jarvis.plugins.* packages and register standardized PluginManifests."""
    import jarvis.plugins as pkg

    for mod_path in Path(pkg.__file__).parent.iterdir():
        if not mod_path.is_dir() or mod_path.name.startswith("__"):
            continue
        pid = mod_path.name
        manifest_file = mod_path / "plugin.json"
        if manifest_file.is_file():
            try:
                raw = json.loads(manifest_file.read_text(encoding="utf-8"))
                m = PluginManifest(
                    plugin_id=raw.get("id", pid),
                    name=raw.get("name", pid.replace("_", " ").title()),
                    version=raw.get("version", "1.0.0"),
                    description=raw.get("description", ""),
                    capabilities=list(raw.get("capabilities") or []),
                    required_permissions=list(raw.get("permissions") or []),
                )
            except Exception:
                m = PluginManifest(plugin_id=pid, name=pid.replace("_", " ").title())
        else:
            m = PluginManifest(
                plugin_id=pid,
                name=pid.replace("_", " ").title(),
                description=f"Built-in Jarvis plugin module '{pid}'",
                capabilities=[pid],
            )
        if pid not in plugin_sdk._manifests:
            plugin_sdk.register_manifest(m)
    return plugin_sdk.list_plugins()


plugin_sdk = PluginSDKRegistry()
