"""Jarvis OS — Developer Studio API Routes (Read-Only Analysis + Approval-Gated Patches)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from jarvis.config.settings import PROJECT_ROOT
from jarvis.engineering.coding_engine import CodingEngine
from jarvis.engineering.devops_engine import DevOpsEngine
from jarvis.server.auth import AuthPrincipal, get_current_principal
from jarvis.server.dependencies import get_brain
from jarvis.team.core.reviewer_agent import ReviewerAgent

router = APIRouter(prefix="/developer", tags=["Developer Studio"])


class SearchCodeRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=200)
    max_hits: int = Field(default=25, ge=1, le=100)


class ProposePatchRequest(BaseModel):
    file_path: str
    target_text: str
    replacement_text: str
    bug_description: str = ""
    run_reviewer: bool = False


class ApplyPatchRequest(BaseModel):
    file_path: str
    target_text: str
    replacement_text: str
    approval_id: str | None = None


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
    engine = CodingEngine(PROJECT_ROOT)
    return engine.index_repository(max_files=min(300, max(10, max_files)))


@router.post("/search")
async def search_code(
    body: SearchCodeRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    engine = CodingEngine(PROJECT_ROOT)
    hits = engine.search_code_evidence(body.query, max_hits=body.max_hits)
    return {"count": len(hits), "hits": hits}


@router.post("/patch/propose")
async def propose_patch(
    body: ProposePatchRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    engine = CodingEngine(PROJECT_ROOT)
    try:
        proposal = engine.propose_patch(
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
    engine = CodingEngine(PROJECT_ROOT)
    try:
        return await engine.apply_approved_patch(
            relative_path=body.file_path,
            target_text=body.target_text,
            replacement_text=body.replacement_text,
            approval_id=body.approval_id,
            principal=principal,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/devops/audit")
async def devops_audit(principal: AuthPrincipal = Depends(get_current_principal)):
    dev = DevOpsEngine(PROJECT_ROOT)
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
    engine = CodingEngine(PROJECT_ROOT)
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


@router.get("/worktrees")
async def list_worktrees(principal: AuthPrincipal = Depends(get_current_principal)):
    from jarvis.engineering.worktree import worktree_manager

    trees = worktree_manager.list_worktrees()
    return {"count": len(trees), "worktrees": trees}


@router.post("/worktrees")
async def create_worktree(
    body: WorktreeCreateRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    from jarvis.engineering.worktree import worktree_manager

    if not principal.is_admin:
        raise HTTPException(status_code=403, detail="Admin role required to create git worktrees")
    try:
        return worktree_manager.create_worktree(body.name)
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/test-run")
async def run_tests_route(
    body: RunTestsRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    from jarvis.engineering.worktree import worktree_manager

    if not principal.is_admin:
        raise HTTPException(status_code=403, detail="Admin role required to execute tests")
    try:
        return worktree_manager.run_tests(body.test_target)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/pr/prepare")
async def prepare_pr_route(
    body: PreparePRRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    from jarvis.engineering.worktree import worktree_manager

    return worktree_manager.prepare_pr_summary(title=body.title, base_branch=body.base_branch)
