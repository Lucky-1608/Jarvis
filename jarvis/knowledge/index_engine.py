"""Incremental, project-scoped local knowledge indexing.

The index stores only authorized text/code/document content in the existing
memory subsystem. A separate JSON manifest records file hashes and versions
for incremental updates and deduplication.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from jarvis.config.settings import PROJECT_ROOT
from jarvis.memory.embeddings import chunk_text
from jarvis.memory.memory_manager import MemoryManager
from jarvis.security.files import MAX_READ_BYTES, allowed_file_path

SUPPORTED_SUFFIXES = {
    ".txt",
    ".md",
    ".markdown",
    ".csv",
    ".json",
    ".log",
    ".py",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".html",
    ".css",
    ".yaml",
    ".yml",
    ".toml",
    ".xml",
    ".pdf",
}
SKIPPED_DIRS = {
    ".git",
    ".venv",
    "node_modules",
    "__pycache__",
    "dist",
    "build",
    ".mypy_cache",
    ".pytest_cache",
}


@dataclass
class IndexedDocument:
    path: str
    content_hash: str
    version: int
    size: int
    updated_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "content_hash": self.content_hash,
            "version": self.version,
            "size": self.size,
            "updated_at": self.updated_at,
        }


class UniversalKnowledgeIndex:
    def __init__(
        self,
        memory: MemoryManager,
        *,
        root: str | Path | None = None,
        manifest_dir: str | Path | None = None,
    ) -> None:
        self._memory = memory
        self._root = Path(root or PROJECT_ROOT).expanduser().resolve()
        self._manifest_dir = Path(
            manifest_dir or (Path(PROJECT_ROOT) / "data" / "knowledge-index")
        ).expanduser()
        self._manifest_dir.mkdir(parents=True, exist_ok=True)

    def _manifest_path(self, project_id: str) -> Path:
        digest = hashlib.sha256(project_id.encode("utf-8")).hexdigest()[:20]
        return self._manifest_dir / f"{digest}.json"

    def _load_manifest(self, project_id: str) -> dict[str, dict[str, Any]]:
        path = self._manifest_path(project_id)
        if not path.is_file():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (json.JSONDecodeError, OSError):
            return {}

    def _save_manifest(self, project_id: str, manifest: dict[str, dict[str, Any]]) -> None:
        path = self._manifest_path(project_id)
        path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    @staticmethod
    def _extract_text(path: Path) -> str:
        if path.suffix.lower() == ".pdf":
            try:
                import pypdf

                reader = pypdf.PdfReader(str(path))
                return "\n\n".join(page.extract_text() or "" for page in reader.pages[:20])
            except ImportError as exc:
                raise ValueError("PDF indexing requires pypdf") from exc
        return path.read_text(encoding="utf-8", errors="replace")

    async def index_directory(
        self,
        directory: str = ".",
        *,
        project_id: str,
        user_id: int | None,
        organization_id: int | None,
    ) -> dict[str, Any]:
        base = allowed_file_path(directory, root_override=self._root)
        if not base.exists() or not base.is_dir():
            raise ValueError("Index directory must be an existing authorized directory")

        manifest = self._load_manifest(project_id)
        indexed: list[dict[str, Any]] = []
        unchanged: list[str] = []
        removed: list[str] = []
        seen: set[str] = set()
        scanned: list[str] = []
        skipped: list[dict[str, str]] = []

        for path in base.rglob("*"):
            if not path.is_file():
                continue
            if path.suffix.lower() not in SUPPORTED_SUFFIXES:
                continue
            try:
                authorized = allowed_file_path(str(path), root_override=self._root)
            except ValueError as exc:
                skipped.append({"path": str(path), "reason": str(exc)})
                continue
            relative = authorized.relative_to(self._root)
            if any(part.lower() in SKIPPED_DIRS for part in relative.parts):
                continue
            scanned.append(str(relative))
            if authorized.stat().st_size > MAX_READ_BYTES * 5:
                continue
            rel = str(authorized.relative_to(self._root)).replace("\\", "/")
            seen.add(rel)

            try:
                content = self._extract_text(authorized)
            except (OSError, ValueError):
                continue
            digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
            old = manifest.get(rel)
            if old and old.get("content_hash") == digest:
                unchanged.append(rel)
                continue

            version = int(old.get("version", 0)) + 1 if old else 1
            document = IndexedDocument(
                path=rel,
                content_hash=digest,
                version=version,
                size=authorized.stat().st_size,
                updated_at=datetime.now(UTC).isoformat(),
            )
            manifest[rel] = document.to_dict()

            for index, chunk in enumerate(chunk_text(content, chunk_size=800, overlap=80)):
                await self._memory.store(
                    chunk,
                    category="semantic",
                    user_id=user_id,
                    organization_id=organization_id,
                    project_id=project_id,
                    source_trust="authorized_local",
                    metadata={
                        "kind": "knowledge_document",
                        "path": rel,
                        "content_hash": digest,
                        "document_version": version,
                        "chunk_index": index,
                        "source": "local_file",
                    },
                    chunk=False,
                )
            indexed.append(document.to_dict())

        for rel in list(manifest):
            if rel not in seen:
                removed.append(rel)
                manifest.pop(rel, None)

        self._save_manifest(project_id, manifest)
        return {
            "project_id": project_id,
            "indexed": indexed,
            "indexed_count": len(indexed),
            "unchanged": unchanged,
            "removed": removed,
            "manifest_count": len(manifest),
            "scanned": scanned,
            "skipped": skipped,
        }

    async def search(
        self,
        query: str,
        *,
        project_id: str,
        user_id: int | None,
        organization_id: int | None,
        is_admin: bool = False,
        limit: int = 20,
        source: str | None = None,
        suffix: str | None = None,
    ) -> dict[str, Any]:
        semantic_hits = await self._memory.search(
            query,
            limit=max(limit * 2, 20),
            min_relevance=0.05,
            project_id=project_id,
            user_id=user_id,
            organization_id=organization_id,
            strict_scope=True,
            is_admin=is_admin,
        )
        query_terms = {
            term for term in re.findall(r"[a-zA-Z0-9_]+", query.lower()) if len(term) > 1
        }
        combined: dict[str, dict[str, Any]] = {}

        for hit in semantic_hits:
            metadata = hit.entry.metadata or {}
            if metadata.get("kind") != "knowledge_document":
                continue
            path = str(metadata.get("path") or "")
            if source and str(metadata.get("source")) != source:
                continue
            if suffix and not path.lower().endswith(suffix.lower()):
                continue
            chunk_terms = set(re.findall(r"[a-zA-Z0-9_]+", hit.entry.content.lower()))
            keyword_score = len(query_terms & chunk_terms) / max(len(query_terms), 1)
            hybrid = round((0.7 * hit.score) + (0.3 * keyword_score), 6)
            key = f"{path}:{metadata.get('chunk_index', 0)}"
            combined[key] = {
                "path": path,
                "chunk_index": metadata.get("chunk_index", 0),
                "document_version": metadata.get("document_version"),
                "content_hash": metadata.get("content_hash"),
                "excerpt": hit.entry.content[:800],
                "semantic_score": round(hit.score, 6),
                "keyword_score": round(keyword_score, 6),
                "hybrid_score": hybrid,
                "source": "local_file",
                "provenance": {
                    "memory_id": hit.entry.id,
                    "project_id": project_id,
                    "source_trust": hit.entry.source_trust,
                },
            }

        results = sorted(combined.values(), key=lambda item: item["hybrid_score"], reverse=True)
        return {
            "query": query,
            "project_id": project_id,
            "count": len(results[:limit]),
            "results": results[:limit],
        }
