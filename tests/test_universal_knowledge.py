"""Tests for scoped incremental knowledge indexing and research source ingestion."""

from __future__ import annotations

import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from jarvis.database import core as db_core
from jarvis.knowledge.index_engine import UniversalKnowledgeIndex
from jarvis.research.engine import ResearchEngine
from jarvis.tools.base import ToolResult


class FakeMemory:
    def __init__(self) -> None:
        self.entries: list[dict] = []

    async def store(self, content, **kwargs) -> list[str]:
        entry_id = f"mem_{len(self.entries) + 1}"
        self.entries.append({"id": entry_id, "content": content, **kwargs})
        return [entry_id]

    async def search(self, query, **kwargs):
        query_terms = set(query.lower().split())
        hits = []
        for entry in self.entries:
            if entry["project_id"] != kwargs.get("project_id"):
                continue
            overlap = len(query_terms & set(entry["content"].lower().split()))
            if overlap:
                hits.append(
                    SimpleNamespace(
                        entry=SimpleNamespace(
                            id=entry["id"],
                            content=entry["content"],
                            metadata=entry["metadata"],
                            source_trust=entry["source_trust"],
                        ),
                        score=min(1.0, overlap / max(len(query_terms), 1)),
                    )
                )
        return hits


class DictWebSearch:
    async def execute(self, **kwargs):
        return ToolResult(
            success=True,
            output={
                "query": kwargs["query"],
                "results_count": 1,
                "results": [
                    {
                        "title": "Fixture provenance",
                        "url": "https://example.com/source",
                        "snippet": "A sourced fixture says 42 percent.",
                    }
                ],
            },
        )


class FakeDBSession:
    def __init__(self) -> None:
        self.added = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    def add(self, value) -> None:
        self.added.append(value)

    async def commit(self) -> None:
        return None


@pytest.mark.asyncio
async def test_incremental_index_dedupes_and_scopes_entries(tmp_path: Path) -> None:
    root = tmp_path / "workspace"
    manifest_dir = tmp_path / "manifests"
    if manifest_dir.exists():
        shutil.rmtree(manifest_dir)
    root.mkdir()
    (root / "notes.md").write_text("# Jarvis\nKnowledge graph indexing.", encoding="utf-8")
    (root / "main.py").write_text("def hello():\n    return 'world'\n", encoding="utf-8")
    (root / ".env").write_text("SECRET=not-indexed", encoding="utf-8")

    memory = FakeMemory()
    index = UniversalKnowledgeIndex(
        memory,
        root=root,
        manifest_dir=tmp_path / "manifests",
    )

    first = await index.index_directory(
        ".",
        project_id="project-a",
        user_id=7,
        organization_id=3,
    )
    if first["indexed_count"] != 2:
        files = [(path.name, path.is_file()) for path in root.iterdir()]
        raise AssertionError(
            f"index result={first!r}; root={root}; files={files}"
        )
    assert {item["path"] for item in first["indexed"]} == {"main.py", "notes.md"}

    second = await index.index_directory(
        ".",
        project_id="project-a",
        user_id=7,
        organization_id=3,
    )
    assert second["indexed_count"] == 0
    assert set(second["unchanged"]) == {"main.py", "notes.md"}

    results = await index.search(
        "knowledge graph",
        project_id="project-a",
        user_id=7,
        organization_id=3,
        limit=10,
    )
    assert results["count"] == 1
    assert results["results"][0]["path"] == "notes.md"
    assert results["results"][0]["provenance"]["project_id"] == "project-a"

    (root / "main.py").unlink()
    third = await index.index_directory(
        ".",
        project_id="project-a",
        user_id=7,
        organization_id=3,
    )
    assert "main.py" in third["removed"]


@pytest.mark.asyncio
async def test_knowledge_search_rejects_path_escape(tmp_path: Path) -> None:
    memory = FakeMemory()
    index = UniversalKnowledgeIndex(
        memory,
        root=tmp_path,
        manifest_dir=tmp_path / "manifests",
    )
    outside = tmp_path.parent / "outside-workspace"
    with pytest.raises(ValueError, match="restricted"):
        await index.index_directory(
            str(outside),
            project_id="project-a",
            user_id=7,
            organization_id=3,
        )


@pytest.mark.asyncio
async def test_research_engine_accepts_web_search_dictionary_output(monkeypatch) -> None:
    monkeypatch.setattr(db_core, "AsyncSessionLocal", lambda: FakeDBSession())
    engine = ResearchEngine(memory=FakeMemory(), web_search=DictWebSearch())
    result = await engine.deep_research(
        "fixture evidence",
        enable_web=True,
        user_id=7,
        organization_id=3,
    )
    assert result["session_id"].startswith("res_")
    web_sources = [source for source in result["sources"] if source["source_type"] == "web"]
    assert len(web_sources) == 1
    assert web_sources[0]["url_or_ref"] == "https://example.com/source"
    assert web_sources[0]["excerpt"] == "A sourced fixture says 42 percent."


async def test_filter_stale_chunks_and_scope_manifests(tmp_path: Path) -> None:
    root = tmp_path / "docs"
    root.mkdir()
    memory = FakeMemory()
    index = UniversalKnowledgeIndex(memory, root=root, manifest_dir=tmp_path / "manifest")
    notes = root / "notes.md"
    notes.write_text("alpha private notes", encoding="utf8")
    args = dict(user_id=1, organization_id=1, project_id="work")
    await index.index_directory(**args)
    assert (await index.search("alpha", **args))["count"] == 1
    notes.write_text("beta updated notes", encoding="utf8")
    assert (await index.search("alpha", **args))["count"] == 0
    await index.index_directory(**args)
    assert (await index.search("beta", **args))["count"] == 1
    other = await index.index_directory(**{**args, "user_id": 2})
    assert other["indexed_count"] == 1
    notes.unlink()
    assert (await index.search("beta", **args))["count"] == 0
    await index.index_directory(**args)
    assert (await index.search("alpha", **args))["count"] == 0
