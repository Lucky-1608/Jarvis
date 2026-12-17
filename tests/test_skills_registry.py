"""Tests for the agentskills.io portable SKILL.md registry."""

from __future__ import annotations

from pathlib import Path

from jarvis.skills.registry import SkillRegistry


def _write_skill(root: Path, folder: str, content: str) -> Path:
    skill_dir = root / folder
    skill_dir.mkdir(parents=True, exist_ok=True)
    skill_file = skill_dir / "SKILL.md"
    skill_file.write_text(content, encoding="utf-8")
    return skill_file


def test_skill_registry_discovery_and_precedence(tmp_path: Path) -> None:
    global_root = tmp_path / "global_skills"
    workspace_root = tmp_path / "workspace_skills"

    _write_skill(
        global_root,
        "code-review",
        """---
name: code-review
description: Global code review checklist
allowed-tools: read_file grep_search
---
# Global Review
Check style and tests.
""",
    )
    _write_skill(
        workspace_root,
        "code-review",
        """---
name: code-review
description: Workspace-specific code review checklist
allowed-tools: read_file, run_command
metadata:
  owner: jarvis
---
# Workspace Review
Run pytest and ruff before approving.
""",
    )
    _write_skill(
        workspace_root,
        "invalid-skill",
        """---
name: invalid-skill
---
Missing description should be skipped.
""",
    )

    registry = SkillRegistry(roots=[global_root, workspace_root])
    skills = registry.list_skills()
    assert len(skills) == 1
    skill = registry.get("code-review")
    assert skill is not None
    assert skill.description == "Workspace-specific code review checklist"
    assert skill.allowed_tools == ("read_file", "run_command")
    assert skill.metadata == {"owner": "jarvis"}
    assert "Run pytest and ruff" in skill.load_instructions()


def test_skill_registry_match(tmp_path: Path) -> None:
    root = tmp_path / "skills"
    _write_skill(
        root,
        "desktop-typing",
        """---
name: desktop-typing
description: Automate Windows SendInput typing safely
---
Use notepad.exe for multiline drafts.
""",
    )
    _write_skill(
        root,
        "git-ops",
        """---
name: git-ops
description: Manage branches and pull requests
---
Check git status first.
""",
    )

    registry = SkillRegistry(roots=[root])
    matches = registry.match("windows typing")
    assert [m.name for m in matches] == ["desktop-typing"]
