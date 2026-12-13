"""
Jarvis OS â€” Versioned Plugin SDK, Catalog & Honest External Connector Status.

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
HOST_VERSION = "1.0.0"
_STATE_FILE = Path(
    os.getenv("JARVIS_PLUGIN_STATE_FILE") or Path(PROJECT_ROOT) / "data" / "plugins_state.json"
)

# Capabilities a plugin may declare. Unknown declarations are rejected so the
# catalog cannot promise functionality the host does not understand.
KNOWN_CAPABILITIES = {
    "agent",
    "tool",
    "workflow",
    "connector",
    "model_provider",
    "memory_provider",
    "skill",
    "widget",
}


def _semver(value: str) -> tuple[int, int, int] | None:
    parts = str(value or "").strip().split(".")
    if len(parts) < 2:
        return None
    try:
        nums = [int(p) for p in parts[:3]] + [0] * (3 - len(parts[:3]))
    except ValueError:
        return None
    return nums[0], nums[1], nums[2]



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
    homepage: str = ""
    capabilities: list[str] = field(default_factory=list)
    required_permissions: list[str] = field(default_factory=list)
    dependencies: list[str] = field(default_factory=list)
    min_host_version: str = ""
    max_host_version: str = ""
    enabled: bool = True

    def validate(self) -> list[str]:
        issues: list[str] = []
        if not self.plugin_id or not self.plugin_id.replace("_", "").replace("-", "").isalnum():
            issues.append("plugin_id must be alphanumeric/underscore/hyphen")
        if not self.name:
            issues.append("name is required")
        if not self.sdk_version.startswith("1."):
            issues.append(f"Unsupported SDK major version '{self.sdk_version}' (expected 1.x)")
        if _semver(self.version) is None:
            issues.append(f"version '{self.version}' is not semver-like")

        unknown = sorted(set(self.capabilities) - KNOWN_CAPABILITIES)
        if unknown:
            issues.append(f"unknown capabilities: {', '.join(unknown)}")
        for dep in self.dependencies:
            if dep == self.plugin_id:
                issues.append("plugin cannot depend on itself")
            elif not dep.replace("_", "").replace("-", "").isalnum():
                issues.append(f"invalid dependency id '{dep}'")

        host = _semver(HOST_VERSION)
        minimum = _semver(self.min_host_version) if self.min_host_version else None
        maximum = _semver(self.max_host_version) if self.max_host_version else None
        if minimum is not None and host is not None and host < minimum:
            issues.append(
                f"requires host >= {self.min_host_version}, running {HOST_VERSION}"
            )
        if maximum is not None and host is not None and host > maximum:
            issues.append(
                f"requires host <= {self.max_host_version}, running {HOST_VERSION}"
            )
        return issues

    def to_dict(self) -> dict[str, Any]:
        return {
            "plugin_id": self.plugin_id,
            "name": self.name,
            "version": self.version,
            "sdk_version": self.sdk_version,
            "description": self.description,
            "author": self.author,
            "homepage": self.homepage,
            "capabilities": list(self.capabilities),
            "required_permissions": list(self.required_permissions),
            "dependencies": list(self.dependencies),
            "min_host_version": self.min_host_version,
            "max_host_version": self.max_host_version,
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
        _STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        temp = _STATE_FILE.with_suffix(".json.tmp")
        temp.write_text(
            json.dumps({"disabled_plugins": sorted(self._disabled)}, indent=2),
            encoding="utf-8",
        )
        temp.replace(_STATE_FILE)

    def register_manifest(self, manifest: PluginManifest) -> None:
        issues = manifest.validate()
        if issues:
            raise ValueError(f"Invalid plugin manifest '{manifest.plugin_id}': {', '.join(issues)}")
        manifest.enabled = manifest.plugin_id not in self._disabled
        self._manifests[manifest.plugin_id] = manifest

    def list_plugins(self) -> list[dict[str, Any]]:
        return [m.to_dict() for m in self._manifests.values()]

    def is_enabled(self, plugin_id: str) -> bool:
        manifest = self._manifests.get(plugin_id)
        return bool(manifest and manifest.enabled and plugin_id not in self._disabled)

    def set_enabled(self, plugin_id: str, enabled: bool) -> dict[str, Any]:
        if plugin_id not in self._manifests:
            raise KeyError(f"Plugin '{plugin_id}' not found")
        previous = self._disabled.copy()
        if enabled:
            self._disabled.discard(plugin_id)
        else:
            self._disabled.add(plugin_id)
        try:
            self._save_state()
        except OSError:
            self._disabled = previous
            raise
        self._manifests[plugin_id].enabled = enabled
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

    # -- Catalog, install and compatibility ---------------------------------

    def get(self, plugin_id: str) -> PluginManifest | None:
        return self._manifests.get(plugin_id)

    def catalog(self, extra_entries: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
        """Merged view of installed plugins and externally supplied catalog entries."""
        entries = {m.plugin_id: m.to_dict() for m in self._manifests.values()}
        for raw in extra_entries or []:
            if not isinstance(raw, dict):
                continue
            try:
                manifest = PluginManifest(
                    plugin_id=str(raw["plugin_id"]),
                    name=str(raw.get("name") or raw["plugin_id"]),
                    version=str(raw.get("version", "1.0.0")),
                    sdk_version=str(raw.get("sdk_version", SDK_VERSION)),
                    description=str(raw.get("description", "")),
                    author=str(raw.get("author", "Jarvis OS")),
                    homepage=str(raw.get("homepage", "")),
                    capabilities=list(raw.get("capabilities") or []),
                    required_permissions=list(raw.get("required_permissions") or []),
                    dependencies=list(raw.get("dependencies") or []),
                    min_host_version=str(raw.get("min_host_version", "")),
                    max_host_version=str(raw.get("max_host_version", "")),
                )
            except (KeyError, TypeError) as exc:
                logger.warning("plugin_catalog.invalid_entry", error=str(exc))
                continue
            issues = manifest.validate()
            item = manifest.to_dict()
            item["installed"] = manifest.plugin_id in self._manifests
            item["compatible"] = not issues
            item["issues"] = issues
            entries.setdefault(manifest.plugin_id, item)
        return list(entries.values())

    def resolve_install_order(self, plugin_ids: list[str]) -> list[str]:
        """Topologically order installs; fails on missing dependencies or cycles."""
        wanted = [pid for pid in plugin_ids if pid]
        ordered: list[str] = []
        visiting: set[str] = set()

        def visit(pid: str) -> None:
            if pid in ordered:
                return
            manifest = self._manifests.get(pid)
            if manifest is None:
                raise KeyError(f"Plugin '{pid}' is not in the catalog")
            if pid in visiting:
                raise ValueError(f"Dependency cycle detected at '{pid}'")
            visiting.add(pid)
            for dep in manifest.dependencies:
                if dep not in self._manifests:
                    raise KeyError(f"Plugin '{pid}' requires missing plugin '{dep}'")
                visit(dep)
            visiting.discard(pid)
            ordered.append(pid)

        for pid in wanted:
            visit(pid)
        return ordered

    def install(
        self,
        plugin_id: str,
        *,
        manifest: PluginManifest | None = None,
        version: str | None = None,
    ) -> dict[str, Any]:
        """Install (register + enable) a plugin, validating compatibility first."""
        if manifest is not None and manifest.plugin_id != plugin_id:
            raise ValueError("manifest plugin_id does not match the requested install")
        if plugin_id not in self._manifests:
            if manifest is None:
                raise KeyError(
                    f"Plugin '{plugin_id}' is not installed and no manifest was supplied"
                )
            self.register_manifest(manifest)
        target = self._manifests[plugin_id]
        issues = target.validate()
        if issues:
            self.record_execution(plugin_id, "install", "failed", "; ".join(issues))
            raise ValueError(f"Plugin '{plugin_id}' is incompatible: {'; '.join(issues)}")
        missing = [dep for dep in target.dependencies if dep not in self._manifests]
        if missing:
            self.record_execution(plugin_id, "install", "failed", f"missing deps: {missing}")
            raise KeyError(f"Plugin '{plugin_id}' requires missing plugins: {', '.join(missing)}")
        for dep in target.dependencies:
            if not self._manifests[dep].enabled:
                self.set_enabled(dep, True)
        if version:
            self.update(plugin_id, version)
        self.set_enabled(plugin_id, True)
        self.record_execution(plugin_id, "install", "success", target.version)
        return self._manifests[plugin_id].to_dict()

    def update(self, plugin_id: str, version: str) -> dict[str, Any]:
        """Update a plugin version after compatibility and downgrade checks."""
        manifest = self._manifests.get(plugin_id)
        if manifest is None:
            raise KeyError(f"Plugin '{plugin_id}' not found")
        current = _semver(manifest.version)
        proposed = _semver(version)
        if proposed is None:
            raise ValueError(f"version '{version}' is not semver-like")
        if current is not None and proposed < current:
            self.record_execution(plugin_id, "update", "failed", "downgrade refused")
            raise ValueError(
                f"Refusing to downgrade '{plugin_id}' from {manifest.version} to {version}"
            )
        manifest.version = version
        issues = manifest.validate()
        if issues:
            self.record_execution(plugin_id, "update", "failed", "; ".join(issues))
            raise ValueError(f"Plugin '{plugin_id}' update is incompatible: {'; '.join(issues)}")
        self.record_execution(plugin_id, "update", "success", version)
        return manifest.to_dict()

    def uninstall(self, plugin_id: str) -> dict[str, Any]:
        manifest = self._manifests.pop(plugin_id, None)
        if manifest is None:
            raise KeyError(f"Plugin '{plugin_id}' not found")
        dependents = [
            m.plugin_id for m in self._manifests.values() if plugin_id in m.dependencies
        ]
        if dependents:
            self._manifests[plugin_id] = manifest
            raise ValueError(
                f"Cannot uninstall '{plugin_id}': required by {', '.join(dependents)}"
            )
        self._disabled.add(plugin_id)
        self._save_state()
        self.record_execution(plugin_id, "uninstall", "success")
        return {"plugin_id": plugin_id, "uninstalled": True}

    def missing_permissions(self, plugin_id: str, granted: set[str]) -> list[str]:
        manifest = self._manifests.get(plugin_id)
        if manifest is None:
            raise KeyError(f"Plugin '{plugin_id}' not found")
        return sorted(set(manifest.required_permissions) - set(granted))

    def check_tool_allowed(self, plugin_id: str, granted: set[str]) -> tuple[bool, str]:
        """Gate plugin tool execution on declared permissions and enabled state."""
        manifest = self._manifests.get(plugin_id)
        if manifest is None:
            return False, f"Plugin '{plugin_id}' is not installed"
        if not manifest.enabled:
            return False, f"Plugin '{plugin_id}' is disabled"
        missing = self.missing_permissions(plugin_id, granted)
        if missing and "*" not in granted:
            return False, f"Plugin '{plugin_id}' lacks permissions: {', '.join(missing)}"
        return True, ""

    @staticmethod
    def get_connector_statuses() -> list[dict[str, Any]]:
        """Delegate to the connector catalog so status comes from one place."""
        from jarvis.integrations.connectors import connector_registry

        return connector_registry.list_statuses()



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
                capabilities=["tool"] if (mod_path / "tools.py").is_file() else [],
            )
        if pid not in plugin_sdk._manifests:
            try:
                plugin_sdk.register_manifest(m)
            except ValueError as exc:
                logger.warning("plugin_discovery.invalid_manifest", plugin=pid, error=str(exc))
    return plugin_sdk.list_plugins()


plugin_sdk = PluginSDKRegistry()
