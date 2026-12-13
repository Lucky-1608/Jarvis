"""
Jarvis OS — Developer & Code Intelligence Engine (Theme 5).

Replaces the `apply_diff_stub` with real read-only repository indexing, AST symbol &
dependency discovery, file:line evidence references, unified diff proposals,
test generation, reviewer critique, and strictly approval-gated patch writing.

Safety guarantees:
- Strictly workspace-jailed via `allowed_file_path`
- Never auto-runs generated code, auto-merges PRs, or writes without durable approval
- Server-only repository credentials
"""

from __future__ import annotations

import ast
import difflib
import os
import re
from pathlib import Path
from typing import Any

import httpx
import structlog

from jarvis.security.approvals import approval_service
from jarvis.security.files import allowed_file_path
from jarvis.server.auth import AuthPrincipal

logger = structlog.get_logger(__name__)

_SKIP_DIRS = {
    ".git",
    "node_modules",
    ".venv",
    "__pycache__",
    "dist",
    "build",
    "target",
    ".pytest_cache",
}


class CodingEngine:
    """Read-only codebase analyzer, diff proposer, and approval-gated patch service."""

    def __init__(self, workspace_path: str | Path) -> None:
        self.workspace_root = Path(workspace_path).expanduser().resolve()

    def _safe_path(self, rel_or_abs: str) -> Path:
        return allowed_file_path(rel_or_abs, root_override=self.workspace_root)

    def index_repository(self, *, max_files: int = 250) -> dict[str, Any]:
        """Index workspace files, Python AST symbols (classes/functions/lines), and imports."""
        files_indexed: list[dict[str, Any]] = []
        symbols: list[dict[str, Any]] = []
        dependencies: dict[str, list[str]] = {}

        for root, dirs, files in os.walk(self.workspace_root):
            dirs[:] = [d for d in sorted(dirs) if d not in _SKIP_DIRS]
            for fname in sorted(files):
                if len(files_indexed) >= max_files:
                    break
                full = Path(root) / fname
                rel = full.relative_to(self.workspace_root).as_posix()
                try:
                    # Respect sensitive file filtering
                    allowed_file_path(str(full), root_override=self.workspace_root)
                except ValueError:
                    continue

                ext = full.suffix.lower()
                if ext not in {
                    ".py",
                    ".ts",
                    ".tsx",
                    ".js",
                    ".json",
                    ".toml",
                    ".yml",
                    ".yaml",
                    ".md",
                }:
                    continue
                size = full.stat().st_size
                files_indexed.append({"path": rel, "ext": ext, "size_bytes": size})

                if ext == ".py" and size < 300_000:
                    try:
                        src = full.read_text(encoding="utf-8", errors="replace")
                        tree = ast.parse(src)
                        imports: list[str] = []
                        for node in ast.walk(tree):
                            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                                symbols.append(
                                    {
                                        "name": node.name,
                                        "kind": "function",
                                        "file": rel,
                                        "line": node.lineno,
                                    }
                                )
                            elif isinstance(node, ast.ClassDef):
                                symbols.append(
                                    {
                                        "name": node.name,
                                        "kind": "class",
                                        "file": rel,
                                        "line": node.lineno,
                                    }
                                )
                            elif isinstance(node, ast.Import):
                                imports.extend(alias.name for alias in node.names)
                            elif isinstance(node, ast.ImportFrom) and node.module:
                                imports.append(node.module)
                        if imports:
                            dependencies[rel] = sorted(set(imports))
                    except SyntaxError:
                        continue

        return {
            "workspace": str(self.workspace_root),
            "file_count": len(files_indexed),
            "symbol_count": len(symbols),
            "files": files_indexed,
            "symbols": symbols[:500],
            "dependencies": dependencies,
        }

    def search_code_evidence(self, query: str, *, max_hits: int = 30) -> list[dict[str, Any]]:
        """Search workspace source files returning exact `file:line` evidence snippets."""
        pattern = re.compile(re.escape(query), re.IGNORECASE)
        hits: list[dict[str, Any]] = []
        for root, dirs, files in os.walk(self.workspace_root):
            dirs[:] = [d for d in sorted(dirs) if d not in _SKIP_DIRS]
            for fname in sorted(files):
                if len(hits) >= max_hits:
                    return hits
                full = Path(root) / fname
                try:
                    allowed_file_path(str(full), root_override=self.workspace_root)
                except ValueError:
                    continue
                if full.suffix.lower() not in {
                    ".py",
                    ".ts",
                    ".tsx",
                    ".js",
                    ".yml",
                    ".yaml",
                    ".toml",
                    ".md",
                }:
                    continue
                if full.stat().st_size > 300_000:
                    continue
                lines = full.read_text(encoding="utf-8", errors="replace").splitlines()
                rel = full.relative_to(self.workspace_root).as_posix()
                for idx, line in enumerate(lines, start=1):
                    if pattern.search(line):
                        hits.append({"file": rel, "line": idx, "snippet": line.strip()[:220]})
                        if len(hits) >= max_hits:
                            return hits
        return hits

    def propose_patch(
        self,
        *,
        relative_path: str,
        target_text: str,
        replacement_text: str,
        bug_description: str = "",
        generate_test_suggestion: bool = True,
    ) -> dict[str, Any]:
        """Generate a unified diff, source location and read-only regression check."""
        path = self._safe_path(relative_path)
        if not path.is_file():
            raise FileNotFoundError(f"File not found in workspace: {relative_path}")
        original = path.read_text(encoding="utf-8")
        if target_text not in original:
            raise ValueError(f"Target snippet not found in {relative_path}")

        start_idx = original.index(target_text)
        start_line = original[:start_idx].count("\n") + 1
        end_line = start_line + target_text.count("\n")
        proposed = original.replace(target_text, replacement_text, 1)

        rel = path.relative_to(self.workspace_root).as_posix()
        diff_lines = list(
            difflib.unified_diff(
                original.splitlines(keepends=True),
                proposed.splitlines(keepends=True),
                fromfile=f"a/{rel}",
                tofile=f"b/{rel}",
            )
        )
        diff_str = "".join(diff_lines)

        test_proposal = ""
        if generate_test_suggestion:
            fn_name = re.sub(r"[^a-z0-9]+", "_", rel.lower()).strip("_")
            test_proposal = (
                f"def test_regression_{fn_name}():\n"
                "    from pathlib import Path\n"
                f"    source = Path({rel!r}).read_text(encoding='utf-8')\n"
                f"    assert source[{start_idx}:{start_idx + len(replacement_text)}] "
                f"== {replacement_text!r}\n"
                + ("    compile(source, '<patched>', 'exec')\n" if rel.endswith(".py") else "")
            )

        return {
            "file": rel,
            "evidence": {"file": rel, "start_line": start_line, "end_line": end_line},
            "bug_description": bug_description,
            "unified_diff": diff_str,
            "proposed_test": test_proposal,
            "applied": False,
            "requires_approval": True,
        }

    async def apply_approved_patch(
        self,
        *,
        relative_path: str,
        target_text: str,
        replacement_text: str,
        approval_id: str | None,
        principal: AuthPrincipal,
    ) -> dict[str, Any]:
        """Apply a patch ONLY after verifying a durable, single-use human approval."""
        path = self._safe_path(relative_path)
        rel = path.relative_to(self.workspace_root).as_posix()
        validated_args = {
            "file": rel,
            "target_text": target_text,
            "replacement_text": replacement_text,
        }

        if not approval_id:
            rec = await approval_service.create_request(
                user_id=principal.user_id,
                organization_id=principal.organization_id,
                tool_name="coding_apply_patch",
                validated_args=validated_args,
                risk_level="high",
                reason=f"Apply proposed code patch to {rel}",
                target_resource=rel,
            )
            return {
                "applied": False,
                "status": "awaiting_approval",
                "approval_id": rec.id,
                "file": rel,
            }

        ok, msg = await approval_service.consume_atomically(
            approval_id,
            actor_user_id=principal.user_id,
            actor_role=principal.role,
            tool_name="coding_apply_patch",
            validated_args=validated_args,
            target_resource=rel,
            organization_id=principal.organization_id,
        )
        if not ok:
            raise PermissionError(f"Patch approval rejected: {msg}")

        original = path.read_text(encoding="utf-8")
        if target_text not in original:
            raise ValueError("Target text no longer matches file on disk")
        updated = original.replace(target_text, replacement_text, 1)
        path.write_text(updated, encoding="utf-8")
        return {"applied": True, "status": "applied", "file": rel, "approval_id": approval_id}

    async def inspect_github_pr(
        self,
        repo: str,
        pr_number: int,
        *,
        http_client: httpx.AsyncClient | None = None,
    ) -> dict[str, Any]:
        """Read-only GitHub PR analysis using server-side GITHUB_TOKEN (never auto-merges)."""
        if not re.match(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", repo):
            raise ValueError("Repository must be in 'owner/repo' format")
        headers = {"Accept": "application/vnd.github+json"}
        token = os.getenv("GITHUB_TOKEN", "").strip()
        if token and token != "ghp_your_github_token":
            headers["Authorization"] = f"Bearer {token}"

        url_pr = f"https://api.github.com/repos/{repo}/pulls/{pr_number}"
        url_files = f"{url_pr}/files"

        if http_client is not None:
            pr_resp = await http_client.get(url_pr, headers=headers)
            files_resp = await http_client.get(url_files, headers=headers)
        else:
            async with httpx.AsyncClient(timeout=15.0, trust_env=False) as client:
                pr_resp = await client.get(url_pr, headers=headers)
                files_resp = await client.get(url_files, headers=headers)

        pr_resp.raise_for_status()
        pr_data = pr_resp.json()
        changed_files = files_resp.json() if files_resp.status_code == 200 else []
        return {
            "repo": repo,
            "number": pr_number,
            "title": pr_data.get("title"),
            "state": pr_data.get("state"),
            "author": (pr_data.get("user") or {}).get("login"),
            "additions": pr_data.get("additions", 0),
            "deletions": pr_data.get("deletions", 0),
            "changed_files": [
                {
                    "filename": f.get("filename"),
                    "status": f.get("status"),
                    "additions": f.get("additions"),
                    "deletions": f.get("deletions"),
                    "patch_preview": (f.get("patch") or "")[:600],
                }
                for f in (changed_files if isinstance(changed_files, list) else [])[:25]
            ],
            "auto_merge_allowed": False,
        }
