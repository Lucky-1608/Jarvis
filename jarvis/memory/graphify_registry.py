from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path

import structlog

from jarvis.memory.graphify_memory import GraphifyMemory
from jarvis.security.files import allowed_file_path

logger = structlog.get_logger(__name__)


class GraphifyRegistry:
    """Registry for managing multiple Graphify knowledge graphs."""

    def __init__(self, base_data_dir: str):
        self.base_dir = Path(base_data_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self._lock = asyncio.Lock()
        self.projects_file = self.base_dir / "projects.json"

        self.projects: dict[str, str] = {}
        self.graphs: dict[str, GraphifyMemory] = {}

        if self.projects_file.exists():
            try:
                with open(self.projects_file, encoding="utf-8") as f:
                    data = json.load(f)
                    self.projects = data.get("projects", {})
            except Exception as e:
                logger.error("Failed to load projects.json", error=str(e), exc_info=True)

    def _project_dir(self, name: str) -> Path:
        path = self.base_dir / name
        if (
            not re.fullmatch(r"[\w-][\w. -]{0,79}", name) or name.endswith((" ", "."))
            or path.resolve() != self.base_dir.resolve() / name or path.is_reserved()
        ):
            raise ValueError("Invalid graph project name")
        return path

    async def _load_registry(self) -> None:
        """Instantiate and initialize GraphifyMemory for loaded projects."""
        for project_name, target_dir in self.projects.items():
            try:
                project_dir = self._project_dir(project_name)
                allowed_file_path(target_dir)
            except ValueError:
                logger.warning("graph.excluded_project")
                continue
            memory = GraphifyMemory(str(project_dir))
            memory.source = allowed_file_path(target_dir)
            await memory.initialize()
            self.graphs[project_name] = memory

    def get_graph(self, project_name: str) -> GraphifyMemory | None:
        """Get the graph memory for a specific project."""
        return self.graphs.get(project_name)

    def get_projects(self) -> dict:
        """Return the dictionary of loaded projects."""
        return {k: self.projects[k] for k in self.graphs}

    async def add_project(self, project_name: str, target_dir: str) -> dict:
        """Add a new project, build its graph, and save to registry."""
        project_dir = self._project_dir(project_name)
        directory = allowed_file_path(target_dir)
        async with self._lock:
            if any(project_name.casefold() == name.casefold() for name in self.projects):
                raise ValueError("Project already exists. Rebuild the registered project instead")
            memory = GraphifyMemory(str(project_dir))
            stats = await memory.build(str(directory))
            updated = {**self.projects, project_name: str(directory)}
            temp = self.projects_file.with_suffix(".json.tmp")
            temp.write_text(json.dumps({"projects": updated}, indent=2), encoding="utf-8")
            temp.replace(self.projects_file)
            self.projects = updated
            self.graphs[project_name] = memory
            return stats
