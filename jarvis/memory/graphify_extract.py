"""Bounded code-only extraction worker. Never execute the indexed source files."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from jarvis.security.files import MAX_READ_BYTES, allowed_file_path

EXTENSIONS = {
    ".py",
    ".js",
    ".ts",
    ".tsx",
    ".jsx",
    ".rs",
    ".go",
    ".java",
    ".c",
    ".cpp",
    ".h",
    ".cs",
    ".kt",
    ".swift",
    ".rb",
    ".php",
    ".vue",
    ".svelte",
}
SKIP = {"node_modules", "build", "dist", "target", "venv", "__pycache__", "graphify-out"}


def extract_workspace(directory: str, output: Path) -> None:
    import networkx as nx
    from graphify.build import build_from_json
    from graphify.extract import extract

    root = allowed_file_path(directory)
    sources = []
    size = 0
    for folder, dirs, files in os.walk(root):
        base = Path(folder)
        dirs[:] = [
            d
            for d in dirs
            if not d.startswith(".") and d.lower() not in SKIP and (base / d).resolve() == base / d
        ]
        for name in sorted(files):
            path = base / name
            if path.suffix.lower() not in EXTENSIONS or name.startswith("."):
                continue
            try:
                if path.is_symlink() or allowed_file_path(str(path)) != path:
                    continue
            except ValueError:
                continue
            length = path.stat().st_size
            if length > MAX_READ_BYTES:
                continue
            size += length
            if size > 32 * 1024**2 or len(sources) >= 5000:
                raise ValueError("Choose a smaller source directory")
            sources.append(path)
    if not sources:
        raise ValueError("No supported source files")
    result = extract(sources, root=root, cache_root=output.parent, parallel=False)
    graph = build_from_json(result, directed=True, root=root)
    if not len(graph):
        raise ValueError("No extractable code entities")
    with output.open("w", encoding="utf-8") as stream:
        json.dump(nx.node_link_data(graph), stream)


if __name__ == "__main__":
    extract_workspace(sys.argv[1], Path(sys.argv[2]))
