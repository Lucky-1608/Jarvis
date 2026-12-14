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
import asyncio
import difflib
import hashlib
import os
import re
import stat
import tempfile
import threading
from pathlib import Path
from typing import Any

import httpx
import structlog

from jarvis.security.approvals import approval_service
from jarvis.security.files import MAX_READ_BYTES, allowed_file_path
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


_patch_lock = threading.Lock()


def _read_source(path: Path) -> bytes:
    if not path.is_file():
        raise FileNotFoundError("Select an existing workspace file")
    with path.open("rb") as source:
        data = source.read(MAX_READ_BYTES + 1)
    if len(data) > MAX_READ_BYTES or b"\0" in data:
        raise ValueError("Use a UTF-8 text file up to 1 MiB")
    return data


def _replace_snippet(data: bytes, target: str, replacement: str) -> bytes:
    # Editors use LF. Preserve untouched bytes, including mixed line endings.
    text = data.decode("utf8")
    target = target.replace("\r\n", "\n")
    replacement = replacement.replace("\r\n", "\n")
    if not target or target == replacement or "\0" in replacement:
        raise ValueError("Select a non-empty snippet and make a change")
    offset = text.replace("\r\n", "\n").find(target)
    if offset == -1:
        raise ValueError("Target snippet no longer matches the source")
    # Each earlier CRLF contributes an extra character in the original string.
    prefix = 0
    limit = offset + len(target)
    start, end = offset, limit
    for pair in re.finditer("\r\n", text):
        pos = pair.start() - prefix
        if pos >= limit:
            break
        if pos < offset:
            start += 1
        end += 1
        prefix += 1
    if "\r\n" in text[start:end] or ("\n" not in text[start:end] and "\r\n" in text):
        replacement = replacement.replace("\n", "\r\n")
    output = (text[:start] + replacement + text[end:]).encode("utf8")
    if len(output) > MAX_READ_BYTES:
        raise ValueError("Patched file would exceed 1 MiB")
    return output


def _commit_patch(root: Path, path: Path, original: bytes, updated: bytes) -> None:
    from jarvis.security.policy import policy_engine

    with _patch_lock:
        temporary = None
        try:
            mode = stat.S_IMODE(path.stat().st_mode)
            if not mode & stat.S_IWUSR:
                raise PermissionError("Source file is read-only")
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(updated)
                stream.flush()
                os.fsync(stream.fileno())
            temporary.chmod(mode)
            if (
                allowed_file_path(str(path), root_override=root) != path
                or _read_source(path) != original
            ):
                raise ValueError("File changed during approval. Review a fresh diff")
            if policy_engine.is_paused:
                raise PermissionError("Emergency stop is active")
            os.replace(temporary, path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)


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
                    dirs.clear()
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
        data = _read_source(path)
        original = data.decode("utf8").replace("\r\n", "\n")
        proposed = (
            _replace_snippet(data, target_text, replacement_text)
            .decode("utf8")
            .replace("\r\n", "\n")
        )
        target_text = target_text.replace("\r\n", "\n")
        replacement_text = replacement_text.replace("\r\n", "\n")

        start_idx = original.index(target_text)
        start_line = original[:start_idx].count("\n") + 1
        end_line = start_line + target_text.count("\n")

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
            "source_sha256": hashlib.sha256(data).hexdigest(),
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
        source_sha256: str | None = None,
    ) -> dict[str, Any]:
        """Apply a patch ONLY after verifying a durable, single-use human approval."""
        path = self._safe_path(relative_path)
        rel = path.relative_to(self.workspace_root).as_posix()
        from jarvis.security.policy import policy_engine

        if policy_engine.is_paused:
            raise PermissionError("Emergency stop is active")
        data = await asyncio.to_thread(_read_source, path)
        digest = hashlib.sha256(data).hexdigest()
        if source_sha256 is not None and digest != source_sha256:
            raise PermissionError("File changed since preview. Review a fresh diff")
        validated_args = {
            "workspace_sha256": hashlib.sha256(os.fsencode(self.workspace_root)).hexdigest(),
            "source_sha256": digest,
            "file": rel,
            "target_text": target_text,
            "replacement_text": replacement_text,
        }

        if not approval_id:
            _replace_snippet(data, target_text, replacement_text)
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

        updated = _replace_snippet(data, target_text, replacement_text)
        await asyncio.to_thread(_commit_patch, self.workspace_root, path, data, updated)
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
