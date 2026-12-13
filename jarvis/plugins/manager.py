"""
Jarvis OS - Plugin Manager

Handles dynamic discovery and loading of custom plugins.
"""

import importlib
import inspect
import pkgutil

import structlog

import jarvis.plugins
from jarvis.events.bus import EventBus
from jarvis.tools.registry import ToolRegistry

logger = structlog.get_logger(__name__)


class PluginManager:
    """
    Scans the jarvis.plugins namespace and dynamically loads any plugin modules.
    """

    def __init__(self, registry: ToolRegistry, bus: EventBus) -> None:
        self._registry = registry
        self._bus = bus
        self._loaded_plugins: list[str] = []

    def load_all(self) -> None:
        """
        Discover and load all plugins in the jarvis.plugins package.
        """
        logger.info("plugin_manager.scanning")

        # Discover all sub-modules in jarvis.plugins
        package = jarvis.plugins
        prefix = package.__name__ + "."

        for importer, modname, ispkg in pkgutil.iter_modules(package.__path__, prefix):
            if ispkg:
                self.load_plugin(modname)

        from jarvis.plugins.sdk import sync_plugin_manifests_from_package

        sync_plugin_manifests_from_package(self._registry)
        logger.info("plugin_manager.loaded_all", count=len(self._loaded_plugins))

    def load_plugin(self, module_name: str) -> None:
        """
        Load a specific plugin by its full module name.
        """
        from jarvis.plugins.sdk import plugin_sdk

        short_id = module_name.rsplit(".", 1)[-1]
        try:
            module = importlib.import_module(module_name)

            # Look for a setup() function
            if hasattr(module, "setup") and inspect.isfunction(module.setup):
                # Call the setup function, passing the registry and bus
                with self._registry.plugin_setup(short_id):
                    module.setup(self._registry, self._bus)
                self._loaded_plugins.append(module_name)
                plugin_sdk.record_execution(short_id, "load", "success")
                logger.info("plugin_manager.plugin_loaded", plugin=module_name)
            else:
                plugin_sdk.record_execution(short_id, "load", "skipped", "No setup() entrypoint")
                logger.warning("plugin_manager.no_setup_found", plugin=module_name)

        except Exception as e:
            plugin_sdk.record_execution(short_id, "load", "failed", str(e))
            logger.error("plugin_manager.load_failed", plugin=module_name, error=str(e))
