"""Behavioral checks against real package tools, local sources and disposable Git repositories."""

import subprocess
from pathlib import Path

import pytest

from jarvis.engineering.worktree import WorktreeManager
from jarvis.events.bus import get_event_bus
from jarvis.memory.graphify_registry import GraphifyRegistry
from jarvis.plugins import sdk
from jarvis.plugins.manager import PluginManager
from jarvis.security.policy import policy_engine
from jarvis.server.auth import local_owner_principal
from jarvis.tools.registry import ToolRegistry


async def test_plugin_toggle_restricts_catalog_and_cached_calls(tmp_path, monkeypatch):
    monkeypatch.setattr(sdk, "_STATE_FILE", tmp_path / "state.json")
    monkeypatch.setattr(sdk, "plugin_sdk", sdk.PluginSDKRegistry())
    registry = ToolRegistry()
    PluginManager(registry, get_event_bus()).load_plugin("jarvis.plugins.file_manager")
    sdk.sync_plugin_manifests_from_package()
    tool = registry.get("read_file")
    assert tool
    sdk.plugin_sdk.set_enabled("file_manager", False)
    assert registry.get("read_file") is None
    assert "read_file" not in registry.list_names()
    assert "write_file" not in registry.get_compact_catalog()
    decision = await policy_engine.evaluate_tool_call(
        principal=local_owner_principal(),
        tool=tool,
        validated_args={"file_path": "note.txt"},
        create_approval_if_needed=False,
    )
    assert decision.decision == "deny" and "disabled" in decision.reason
    monkeypatch.setattr(sdk, "plugin_sdk", sdk.PluginSDKRegistry())
    sdk.sync_plugin_manifests_from_package()
    assert registry.get("read_file") is None
    sdk.plugin_sdk.set_enabled("file_manager", True)
    assert registry.get("read_file") is tool


async def test_real_graph_extraction_and_reload(tmp_path, monkeypatch):
    source = tmp_path / "project"
    source.mkdir()
    monkeypatch.setenv("JARVIS_FILE_ROOT", str(source))
    root = str(tmp_path / "graphs")
    registry = GraphifyRegistry(root)
    (source / "orbit.py").write_text("class Planet:\n    def rotate(self):\n        pass\n")
    stats = await registry.add_project("orbit", ".")
    assert stats["status"] == "available" and stats["edges"] >= 1
    after = GraphifyRegistry(root)
    await after._load_registry()
    graph = after.get_graph("orbit")
    assert graph and graph.is_available()
    found = graph.search_entities("planet")
    assert any("planet" in n["id"].lower() for n in found)
    node = graph.explain(found[0]["id"])
    neighbor = node["connections"][0]["neighbor"]
    assert graph.find_path(node["id"], neighbor)[0]["edge_to_next"]["relation"]
    with pytest.raises(ValueError):
        await after.add_project("../outside", ".")
    with pytest.raises(ValueError):
        await after.add_project("bad", str(tmp_path))
    assert list(after.get_projects()) == ["orbit"]


def test_worktree_executes_and_protects_local_changes(tmp_path):
    def git(cwd, *args):
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=Acceptance",
                "-c",
                "user.email=test@example.invalid",
                "-c",
                "commit.gpgSign=false",
                *args,
            ],
            cwd=cwd,
            check=True,
            capture_output=True,
        )

    git(tmp_path, "init")
    git(tmp_path, "commit", "--allow-empty", "-m", "base")
    manager = WorktreeManager(tmp_path)
    tree = Path(manager.create_worktree("example")["path"])
    assert tree in {Path(t["path"]) for t in manager.list_worktrees()}
    target = tree / "test_module.py"
    target.write_text("def test_sum():\n    assert 2 + 3 == 4\n")
    run = WorktreeManager(tree)
    failure = run.run_tests(target.name)
    assert not failure["passed"] and "AssertionError" in failure["stdout"]
    target.write_text("def test_sum():\n    assert 2 + 3 == 5\n")
    assert run.run_tests(target.name)["passed"]
    assert not (tmp_path / target.name).exists()
    assert not manager.cleanup_worktree("example")
    assert target.exists()
    git(tree, "add", target.name)
    git(tree, "commit", "-m", "isolated")
    assert not manager.cleanup_worktree("example")
    assert target.exists()


def test_approval_lifetime_can_only_be_shortened(monkeypatch):
    from pydantic import ValidationError

    from jarvis.config.settings import ServerSettings

    monkeypatch.delenv("JARVIS_APPROVAL_TTL_SECONDS", raising=False)
    assert ServerSettings(_env_file=None).approval_ttl_seconds == 900
    monkeypatch.setenv("JARVIS_APPROVAL_TTL_SECONDS", "30")
    assert ServerSettings(_env_file=None).approval_ttl_seconds == 30
    for value in ("29", "901", "unlimited"):
        monkeypatch.setenv("JARVIS_APPROVAL_TTL_SECONDS", value)
        with pytest.raises(ValidationError, match="approval_ttl_seconds"):
            ServerSettings(_env_file=None)
