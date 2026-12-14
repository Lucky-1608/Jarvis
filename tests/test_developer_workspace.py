"""Exercise workspace selection and approval integrity on disposable files."""

from pathlib import Path

import pytest
from fastapi import HTTPException

from jarvis.database import core
from jarvis.database.migrations import run_migrations
from jarvis.engineering.coding_engine import CodingEngine
from jarvis.security.approvals import approval_service
from jarvis.server.auth import local_owner_principal
from jarvis.server.routes import developer


async def test_patch_approval_tracks_original_revision(tmp_path: Path) -> None:
    core.configure_database(f"sqlite+aiosqlite:///{tmp_path / 'approval.db'}")
    await run_migrations()
    actor = local_owner_principal()
    target = tmp_path / "math.py"
    code = b"# one\r\ndef inc(n):\r\n    return n - 1\r\n"
    target.write_bytes(code)
    engine = CodingEngine(tmp_path)
    args = dict(relative_path="math.py", target_text="n - 1", replacement_text="n + 1")

    async def authorize() -> str:
        receipt = await engine.apply_approved_patch(**args, principal=actor, approval_id=None)
        await approval_service.decide(
            receipt["approval_id"],
            decider_user_id=actor.user_id,
            decider_role=actor.role,
            approve=True,
        )
        return receipt["approval_id"]

    stale = await authorize()
    edited = code.replace(b"one", b"two")
    target.write_bytes(edited)
    with pytest.raises(PermissionError):
        await engine.apply_approved_patch(**args, principal=actor, approval_id=stale)
    assert target.read_bytes() == edited
    receipt = await authorize()
    assert (await engine.apply_approved_patch(**args, principal=actor, approval_id=receipt))[
        "applied"
    ]
    assert target.read_bytes() == edited.replace(b"n - 1", b"n + 1")
    with pytest.raises(PermissionError):
        await engine.apply_approved_patch(**args, principal=actor, approval_id=receipt)


async def test_authorized_project_runs_its_own_test(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("JARVIS_FILE_ROOT", str(tmp_path))
    test = tmp_path / "test_small_addition.py"
    test.write_text("def test_addition():\n    assert 21 + 21 == 42\n", "utf8")
    actor = local_owner_principal()
    result = await developer.run_tests_route(
        developer.RunTestsRequest(test_target=test.name), actor
    )
    assert result["passed"] and "1 passed" in result["stdout"]
    with pytest.raises(HTTPException) as denied:
        await developer.run_tests_route(developer.RunTestsRequest(test_target="../test.py"), actor)
    assert denied.value.status_code == 400


async def test_ungoverned_parent_git_checkout_is_not_a_workspace(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("JARVIS_FILE_ROOT", str(tmp_path))
    actor = local_owner_principal()
    with pytest.raises(HTTPException) as error:
        await developer.prepare_pr_route(developer.PreparePRRequest(title="Preview"), actor)
    assert error.value.status_code == 409


def test_atomic_patch_preserves_line_endings_and_rejects_changed_source(tmp_path: Path):
    from jarvis.engineering.coding_engine import _commit_patch, _replace_snippet

    root = tmp_path.resolve()
    path = root / "fixture.py"
    before = b"# comment\r\nfirst\r\nsecond\r\nlast\n"
    path.write_bytes(before)
    updated = _replace_snippet(before, "first\nsecond", "first\nrepaired")
    assert updated == b"# comment\r\nfirst\r\nrepaired\r\nlast\n"
    path.write_bytes(b"unsaved external edit")
    with pytest.raises(ValueError, match="changed"):
        _commit_patch(root, path, before, updated)
    assert path.read_bytes() == b"unsaved external edit"
    assert list(root.iterdir()) == [path]


@pytest.mark.parametrize("source,replacement", [("", "new"), ("old", "old"), ("old", "\0")])
def test_invalid_changes_are_refused_before_preview(tmp_path: Path, source, replacement):
    target = tmp_path / "example.py"
    target.write_bytes(b"old")
    with pytest.raises(ValueError):
        CodingEngine(tmp_path).propose_patch(
            relative_path=target.name, target_text=source, replacement_text=replacement
        )
    assert target.read_bytes() == b"old"
