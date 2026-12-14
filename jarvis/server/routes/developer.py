"""Jarvis OS — Developer Studio API Routes (Read-Only Analysis + Approval-Gated Patches)."""

from __future__ import annotations

import asyncio
import subprocess
import sys
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from jarvis.engineering.coding_engine import CodingEngine
from jarvis.engineering.devops_engine import DevOpsEngine
from jarvis.engineering.worktree import WorktreeManager
from jarvis.security.files import allowed_file_path
from jarvis.server.auth import AuthPrincipal, get_current_principal, require_roles, workspace_owner
from jarvis.server.dependencies import get_brain
from jarvis.team.core.reviewer_agent import ReviewerAgent

router = APIRouter(
    prefix="/developer", tags=["Developer Studio"], dependencies=[Depends(workspace_owner)]
)


def _git_workspace() -> WorktreeManager:
    root = allowed_file_path(".")
    # Do not let Git silently ascend into a parent repository.
    if not (root / ".git").exists():
        raise HTTPException(409, "The configured workspace is not a Git repository")
    return WorktreeManager(root)


class SearchCodeRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=200)
    max_hits: int = Field(default=25, ge=1, le=100)


class DiagnoseArithmeticRequest(BaseModel):
    file_path: str = Field(min_length=1, max_length=1024)
    test_path: str = Field(min_length=1, max_length=1024)


class ProposePatchRequest(BaseModel):
    file_path: str
    target_text: str = Field(min_length=1, max_length=1048576)
    replacement_text: str = Field(max_length=1048576)
    bug_description: str = ""
    run_reviewer: bool = False


class ApplyPatchRequest(BaseModel):
    file_path: str
    target_text: str = Field(min_length=1, max_length=1048576)
    replacement_text: str = Field(max_length=1048576)
    approval_id: str | None = None
    source_sha256: str | None = Field(default=None, pattern="^[a-f0-9]{64}$")


class DiagnoseLogRequest(BaseModel):
    log_text: str = Field(..., min_length=1, max_length=50000)


class InspectPRRequest(BaseModel):
    repo: str
    pr_number: int = Field(..., ge=1)


@router.get("/index")
async def index_workspace(
    max_files: int = 150,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    engine = CodingEngine(allowed_file_path("."))
    return await asyncio.to_thread(engine.index_repository, max_files=min(300, max(10, max_files)))


@router.post("/search")
async def search_code(
    body: SearchCodeRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    engine = CodingEngine(allowed_file_path("."))
    hits = await asyncio.to_thread(engine.search_code_evidence, body.query, max_hits=body.max_hits)
    return {"count": len(hits), "hits": hits}


@router.post("/patch/diagnose-arithmetic")
def diagnose_arithmetic(body: DiagnoseArithmeticRequest):
    """Read only. Return an exact patch for inspection before the usual approval flow."""
    from jarvis.engineering.arithmetic import propose

    try:
        path = allowed_file_path(body.file_path)
        tests = allowed_file_path(body.test_path)
        if any(
            p.suffix != ".py" or not p.is_file() or p.stat().st_size > 8192 for p in (path, tests)
        ):
            raise ValueError("Use two small Python files in the workspace")
        original = path.read_text("utf8")
        candidate, count = propose(original, tests.read_text("utf8"))
        proposal = CodingEngine(allowed_file_path(".")).propose_patch(
            relative_path=str(path),
            target_text=original,
            replacement_text=candidate,
            bug_description="Single arithmetic operator contradicts the supplied examples",
            generate_test_suggestion=False,
        )
        return dict(proposal, target_text=original, replacement_text=candidate, cases=count)
    except (OSError, ValueError) as exc:
        raise HTTPException(422, "No unique repair within the supported contract") from exc


@router.post("/patch/propose")
async def propose_patch(
    body: ProposePatchRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    engine = CodingEngine(allowed_file_path("."))
    try:
        proposal = await asyncio.to_thread(
            engine.propose_patch,
            relative_path=body.file_path,
            target_text=body.target_text,
            replacement_text=body.replacement_text,
            bug_description=body.bug_description,
        )
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if body.run_reviewer:
        try:
            brain = get_brain()
            reviewer = ReviewerAgent(router=brain._router)
            proposal["review"] = await reviewer.review_artifact(
                goal=body.bug_description or f"Review patch for {body.file_path}",
                artifact=proposal["unified_diff"],
            )
        except Exception as exc:
            proposal["review"] = {"approved": False, "summary": f"Reviewer unavailable: {exc}"}
    return proposal


@router.post("/patch/apply")
async def apply_patch(
    body: ApplyPatchRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Apply a proposed diff strictly after durable human approval."""
    engine = CodingEngine(allowed_file_path("."))
    try:
        return await engine.apply_approved_patch(
            relative_path=body.file_path,
            target_text=body.target_text,
            replacement_text=body.replacement_text,
            approval_id=body.approval_id,
            source_sha256=body.source_sha256,
            principal=principal,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/devops/audit")
async def devops_audit(principal: AuthPrincipal = Depends(get_current_principal)):
    dev = DevOpsEngine(allowed_file_path("."))
    return {
        "secrets": dev.scan_secrets(),
        "dependencies": dev.audit_dependencies(),
        "infrastructure": dev.review_infrastructure(),
    }


@router.post("/devops/diagnose-log")
async def diagnose_ci_log(
    body: DiagnoseLogRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    return DevOpsEngine.diagnose_ci_log(body.log_text)


@router.post("/github/pr")
async def inspect_github_pr(
    body: InspectPRRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    engine = CodingEngine(allowed_file_path("."))
    try:
        return await engine.inspect_github_pr(body.repo, body.pr_number)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"GitHub PR inspection failed: {exc}") from exc


class WorktreeCreateRequest(BaseModel):
    name: str | None = None


class RunTestsRequest(BaseModel):
    test_target: str = "tests"


class PreparePRRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    base_branch: str = "main"


class CodingAgentRunRequest(BaseModel):
    task: str = Field(..., min_length=4, max_length=20_000)
    worktree: str | None = Field(
        default=None,
        description="Existing worktree name; omit to run in the repository root",
    )
    create_worktree: bool = Field(
        default=False, description="Create a fresh isolated worktree for this task"
    )
    test_target: str | None = Field(
        default=None, description="Optional pytest target used to verify the change"
    )
    timeout_s: int | None = Field(default=None, ge=10, le=1800)


@router.get("/worktrees")
async def list_worktrees(principal: AuthPrincipal = Depends(get_current_principal)):
    manager = _git_workspace()
    entries = await asyncio.to_thread(manager.list_worktrees)
    trees = [
        tree
        for tree in entries
        if tree.get("path") and Path(tree["path"]).resolve().is_relative_to(manager.repo_root)
    ]
    return {"count": len(trees), "worktrees": trees}


@router.post("/worktrees")
async def create_worktree(
    body: WorktreeCreateRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    if not principal.is_admin:
        raise HTTPException(status_code=403, detail="Admin role required to create git worktrees")
    try:
        return await asyncio.to_thread(_git_workspace().create_worktree, body.name)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/test-run")
async def run_tests_route(
    body: RunTestsRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    if not principal.is_admin:
        raise HTTPException(status_code=403, detail="Admin role required to execute tests")
    try:
        manager = WorktreeManager(allowed_file_path("."))
        return await asyncio.to_thread(manager.run_tests, body.test_target)
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(504, "Pytest exceeded its time limit") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/pr/prepare")
async def prepare_pr_route(
    body: PreparePRRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    try:
        return await asyncio.to_thread(
            _git_workspace().prepare_pr_summary, title=body.title, base_branch=body.base_branch
        )
    except (RuntimeError, subprocess.TimeoutExpired) as exc:
        raise HTTPException(409, "Unable to read the workspace Git status") from exc


@router.get("/coding-agent/status")
async def coding_agent_status(principal: AuthPrincipal = Depends(get_current_principal)):
    """Report whether an authorized coding-agent executable is available."""
    from jarvis.engineering.coding_agent import CodingAgentConfig

    cfg = CodingAgentConfig.from_settings(allowed_file_path("."))
    resolved = cfg.resolved_command()
    return {
        "available": bool(resolved),
        "command": cfg.command,
        "resolved_command": resolved,
        "argument_count": len(cfg.argv()) - 1 if resolved else 0,
        "timeout_s": cfg.timeout_s,
        "max_output_bytes": cfg.max_output_bytes,
        "note": (
            "Configure JARVIS_CODING_AGENT_COMMAND or install 'opencode' on PATH."
            if not resolved
            else "Agent runs without a shell, inside a bounded worktree."
        ),
    }


@router.post("/coding-agent/run")
async def coding_agent_run(
    body: CodingAgentRunRequest,
    principal: AuthPrincipal = Depends(require_roles("admin")),
):
    """Run a coding agent inside an isolated worktree and return a change summary."""
    from jarvis.engineering.coding_agent import (
        CodingAgentConfig,
        CodingAgentError,
        CodingAgentRunner,
        CodingAgentUnavailable,
    )

    worktree_manager = WorktreeManager(allowed_file_path("."))
    workdir = worktree_manager.repo_root
    if body.worktree or body.create_worktree:
        worktree_manager = _git_workspace()
    worktree_info: dict[str, Any] = {}
    if body.worktree:
        match = next(
            (
                t
                for t in await asyncio.to_thread(worktree_manager.list_worktrees)
                if body.worktree in {t.get("name"), t.get("worktree"), t.get("path")}
                and Path(t["path"]).resolve().parent == worktree_manager.worktree_base
            ),
            None,
        )
        if match is None or not match.get("path"):
            raise HTTPException(status_code=404, detail="Unknown worktree")
        workdir = Path(str(match["path"])).resolve()
    elif body.create_worktree:
        try:
            worktree_info = await asyncio.to_thread(worktree_manager.create_worktree)
        except RuntimeError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        workdir = Path(worktree_info["path"]).resolve()

    cfg = CodingAgentConfig.from_settings(allowed_file_path("."))
    if body.timeout_s:
        cfg.timeout_s = body.timeout_s
    if body.test_target:
        try:
            test_path = allowed_file_path(body.test_target, root_override=workdir)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    test_command = (
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-q", "--", str(test_path)]
        if body.test_target
        else None
    )

    runner = CodingAgentRunner(cfg)
    try:
        result = await runner.run(body.task, cwd=workdir, test_command=test_command)
    except CodingAgentUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except CodingAgentError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    payload = result.to_dict()
    payload["cwd"] = str(workdir)
    payload["worktree"] = worktree_info
    return payload
