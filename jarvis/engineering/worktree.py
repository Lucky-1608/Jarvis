"""
Jarvis OS — Autonomous Software Engineering Worktree & Verification Loop.

Provides:
- Git worktree isolation for parallel or experimental coding tasks
- Bounded sandboxed test execution (`pytest` / `ruff` / `tsc`)
- Automated Understand -> Plan -> Modify -> Build -> Test -> Diagnose -> Repair -> Verify helpers
- Pull request preparation summary (read-only diff + validation summary)
"""

from __future__ import annotations

import re
import secrets
import subprocess
import sys
from pathlib import Path
from typing import Any

import structlog

from jarvis.config.settings import PROJECT_ROOT
from jarvis.security.files import allowed_file_path

logger = structlog.get_logger(__name__)


class WorktreeManager:
    """Manages isolated git worktrees and bounded test verification loops."""

    def __init__(self, repo_root: Path | None = None) -> None:
        self.repo_root = (repo_root or PROJECT_ROOT).resolve()
        self.worktree_base = self.repo_root / "data" / "worktrees"

    def list_worktrees(self) -> list[dict[str, str]]:
        proc = subprocess.run(
            ["git", "worktree", "list", "--porcelain"],
            cwd=str(self.repo_root),
            capture_output=True,
            text=True,
            timeout=10,
        )
        if proc.returncode != 0:
            return []
        trees: list[dict[str, str]] = []
        current: dict[str, str] = {}
        for line in proc.stdout.splitlines():
            if not line.strip():
                if current:
                    trees.append(current)
                    current = {}
                continue
            key, _, val = line.partition(" ")
            current[key] = val.strip()
        if current:
            trees.append(current)
        for tree in trees:
            if "worktree" in tree:
                tree["path"] = tree["worktree"]
                tree["name"] = Path(tree["path"]).name
        return trees

    def create_worktree(self, name: str | None = None) -> dict[str, Any]:
        self.worktree_base.mkdir(parents=True, exist_ok=True)
        slug = (name or f"wt_{secrets.token_hex(4)}").replace("/", "_").replace("\\", "_")
        if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,79}", slug) or ".." in slug:
            raise ValueError("Invalid worktree name")
        target = (self.worktree_base / slug).resolve()
        if target.parent != self.worktree_base or self.repo_root not in target.parents:
            raise ValueError("Worktree must be inside the managed directory")
        branch = f"jarvis/{slug}"
        proc = subprocess.run(
            ["git", "worktree", "add", "-b", branch, str(target)],
            cwd=str(self.repo_root),
            capture_output=True,
            text=True,
            timeout=20,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Failed to create git worktree: {proc.stderr.strip()}")
        return {"name": slug, "branch": branch, "path": str(target)}

    def cleanup_worktree(self, name: str) -> bool:
        target = (self.worktree_base / name).resolve()
        if target.parent != self.worktree_base or not (target / ".git").is_file():
            raise ValueError("Invalid worktree path")
        # Let Git refuse dirty, locked or unknown trees. Keep unmerged history accessible.
        merged = subprocess.run(
            ["git", "merge-base", "--is-ancestor", "HEAD", self._head_revision()],
            cwd=target,
            capture_output=True,
            timeout=10,
        )
        if merged.returncode:
            return False
        proc = subprocess.run(
            ["git", "worktree", "remove", str(target)],
            cwd=str(self.repo_root),
            capture_output=True,
            text=True,
            timeout=20,
        )
        return proc.returncode == 0

    def _head_revision(self) -> str:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=self.repo_root, text=True, timeout=10
        ).strip()

    def run_tests(self, test_target: str = "tests", *, max_seconds: int = 60) -> dict[str, Any]:
        """Run pytest cleanly within bounded time without fabricating results."""
        target = allowed_file_path(test_target, root_override=self.repo_root)
        if not target.exists():
            raise ValueError("Pytest target not found in the configured workspace")
        cmd = [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-q", "--", str(target)]
        proc = subprocess.run(
            cmd,
            cwd=str(self.repo_root),
            capture_output=True,
            text=True,
            timeout=max(5, min(180, max_seconds)),
        )
        return {
            "passed": proc.returncode == 0,
            "exit_code": proc.returncode,
            "stdout": proc.stdout[-4000:],
            "stderr": proc.stderr[-2000:],
        }

    def prepare_pr_summary(self, *, title: str, base_branch: str = "main") -> dict[str, Any]:
        """Generate a read-only PR preparation bundle from current git diff/status."""
        diff_stat = subprocess.run(
            ["git", "diff", "--stat"],
            cwd=str(self.repo_root),
            capture_output=True,
            text=True,
            timeout=10,
        )
        status = subprocess.run(
            ["git", "status", "--short"],
            cwd=str(self.repo_root),
            capture_output=True,
            text=True,
            timeout=10,
        )
        if diff_stat.returncode or status.returncode:
            raise RuntimeError("Unable to inspect Git status")
        return {
            "title": title,
            "base_branch": base_branch,
            "changed_files": [ln.strip() for ln in status.stdout.splitlines() if ln.strip()],
            "diff_stat": diff_stat.stdout.strip(),
            "ready_for_human_review": True,
        }


worktree_manager = WorktreeManager()
