"""Security boundaries exercised with disposable users and isolated persistence."""

import asyncio
import secrets
from pathlib import Path

import httpx
import pytest
from test_security_and_e2e import e2e_env as isolated_environment
from test_security_and_e2e import owner_client as authenticated_client

from jarvis.security.audit import redact_sensitive_data
from jarvis.security.policy import PolicyEngine
from jarvis.server.app import create_app

e2e_env = isolated_environment
owner_client = authenticated_client


async def test_single_use_rotation_and_access_revocation(owner_client: httpx.AsyncClient) -> None:
    registration = {"username": "account", "password": secrets.token_urlsafe(18)}
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()), base_url="http://testserver"
    ) as client:
        assert (await client.post("/api/auth/register", json=registration)).status_code == 403
        session = await owner_client.post("/api/auth/register", json=registration)
        assert session.status_code == 201
        tokens = session.json()
        client.headers["Authorization"] = "Bearer " + tokens["access_token"]
        assert (await client.get("/api/auth/me")).status_code == 200

        async def rotate() -> httpx.Response:
            return await client.post(
                "/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
            )

        responses = await asyncio.gather(rotate(), rotate())
        assert sorted(r.status_code for r in responses) == [200, 401]
        assert (await client.get("/api/auth/me")).status_code == 403
        replacement = next(r.json() for r in responses if r.status_code == 200)
        client.headers["Authorization"] = "Bearer " + replacement["access_token"]
        assert (await client.get("/api/auth/me")).status_code == 200
        assert (await client.post("/api/auth/logout")).status_code == 200
        assert (await client.get("/api/auth/me")).status_code == 403


async def test_device_cannot_inherit_owner_session(owner_client: httpx.AsyncClient) -> None:
    pair = "/api/auth/devices/pair"
    assert (
        await owner_client.post(pair, json={"name": "device", "scopes": ["*"]})
    ).status_code == 403
    token = (await owner_client.post(pair, json={"name": "test device"})).json()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()),
        base_url="http://testserver",
        headers={"X-Device-Token": token["device_token"]},
    ) as client:
        assert (await client.get("/api/auth/me")).status_code == 200
        assert (await client.post(pair, json={"name": "extra"})).status_code == 403
        assert (await client.post("/api/trust/emergency/resume")).status_code == 403
        assert (await client.get("/api/desktop/status")).status_code == 403
        result = await owner_client.post(f"/api/auth/devices/{token['device_id']}/revoke")
        assert result.status_code == 200
        assert (await client.get("/api/auth/me")).status_code == 403


def test_atomic_emergency_state_and_redaction(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "state.json"
    monkeypatch.setattr(PolicyEngine, "_state_file", lambda self: path)
    engine = PolicyEngine()
    engine.revoke_tool("example")
    engine.pause_autonomous_execution()
    restored = PolicyEngine()
    assert restored.is_paused and restored.emergency_status()["revoked_tools"] == ["example"]
    assert list(tmp_path.iterdir()) == [path]
    path.write_text("{", encoding="utf8")
    assert PolicyEngine().is_paused
    payload = redact_sensitive_data({"log": "Bearer secretvalue token=secretvalue"})
    assert "secretvalue" not in str(payload)


async def test_trust_lists_respect_tenant_even_for_admin(owner_client: httpx.AsyncClient) -> None:
    from jarvis.database import core
    from jarvis.database.models import AuditLog, Organization, ProviderUsageRecord, ToolCallRecord
    from jarvis.security.approvals import approval_service
    from jarvis.verification.truth_seals import TruthSealManager

    async with core.AsyncSessionLocal() as db:
        db.add(Organization(id=999, slug="another", name="Another"))
        await db.commit()
        for org in (1, 999):
            db.add(
                ToolCallRecord(
                    id=f"c{org}", tool_name="test", organization_id=org, status="success"
                )
            )
            db.add(AuditLog(action="tenant.probe", resource_id=str(org), organization_id=org))
            db.add(ProviderUsageRecord(user_id=org, provider="test", model=f"m{org}"))
        await db.commit()
    for org in (1, 999):
        await approval_service.create_request(
            user_id=1,
            organization_id=org,
            tool_name=f"check{org}",
            validated_args={},
            risk_level="medium",
            reason="test",
        )
        await TruthSealManager.persist_receipt(
            action_type=f"check{org}",
            parameters={},
            result={},
            status="unverified",
            tool_call_id=f"c{org}",
            user_id=1,
        )
    response = await owner_client.get("/api/trust/approvals")
    assert [r["tool_name"] for r in response.json()["approvals"]] == ["check1"]
    response = await owner_client.get("/api/trust/receipts")
    assert [r["action_type"] for r in response.json()["receipts"]] == ["check1"]
    response = await owner_client.get("/api/trust/audit?action=tenant.probe")
    assert [r["resource_id"] for r in response.json()["events"]] == ["1"]
    logs = (await owner_client.get("/api/observability/logs")).raise_for_status().json()
    assert [r["tool_id"] for r in logs["tool_calls"]] == ["test"]
    assert [r["id"] for r in logs["tool_calls"]] == ["c1"]
    assert [r["model"] for r in logs["model_calls"]] == ["m1"]
    probes = [r for r in logs["audit_events"] if r["action"] == "tenant.probe"]
    assert [r["resource_id"] for r in probes] == ["1"]


async def test_no_receipt_or_valid_seal_when_commit_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    from jarvis.database import core
    from jarvis.verification.truth_seals import TruthSealManager

    def offline() -> None:
        raise OSError("Database unavailable")

    before = set(TruthSealManager._seals)
    monkeypatch.setattr(core, "AsyncSessionLocal", offline)
    result = await TruthSealManager.persist_receipt(
        action_type="check",
        parameters={},
        result={},
        status="verified",
        independent_check=True,
    )
    assert result["receipt_id"] is None and result["status"] == "unverified"
    assert set(TruthSealManager._seals) == before


async def test_legacy_executor_flags_cannot_grant_authority() -> None:
    from test_unified_intelligence import ProbeTool

    from jarvis.executor.executor import Executor
    from jarvis.planner.planner import PlanStep, StepStatus
    from jarvis.tools.registry import ToolRegistry
    from jarvis.verification.verifier import Verifier

    registry = ToolRegistry()
    action = ProbeTool("pending_write", "unreachable", writes=True)
    registry.register(action)
    executor = Executor(registry, Verifier())
    result = await executor.execute_single_tool(action.name, confirmed=True, enforce_policy=False)
    assert result.success is False and not action.calls
    step = PlanStep(0, "Requires an actual reasoning agent")
    await executor.execute_step(step)
    assert step.status == StepStatus.FAILED and step.verification_status == "failed_verification"


async def test_legacy_owner_reservation_and_enrollment(owner_client: httpx.AsyncClient) -> None:
    from sqlalchemy import select, text

    from jarvis.database import core
    from jarvis.database.models import Organization, User
    from jarvis.server.routes.auth import reserve_local_owner

    await reserve_local_owner()
    await reserve_local_owner()
    async with core.AsyncSessionLocal() as db:
        reserved = (await db.scalars(select(User))).one()
        assert reserved.id == reserved.organization_id == 1
        assert reserved.password_hash is None and reserved.role == "admin"
        assert await db.get(Organization, 1) is not None
        uname = reserved.username
    credentials = {"username": "enrolled", "password": secrets.token_urlsafe(22)}
    reserved_name = dict(credentials, username="demo_user")
    assert (await owner_client.post("/api/auth/register", json=reserved_name)).status_code == 409
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()), base_url="http://testserver"
    ) as anonymous:
        res = await anonymous.post("/api/auth/register", json=credentials)
        assert res.status_code == 403
        denied = await anonymous.post("/api/auth/login", json={**credentials, "username": uname})
        assert denied.status_code == 401
    user = (await owner_client.post("/api/auth/register", json=credentials)).raise_for_status()
    assert user.json()["user"]["id"] == 1 and user.json()["user"]["role"] == "admin"
    await reserve_local_owner()
    login = (await owner_client.post("/api/auth/login", json=credentials)).raise_for_status()
    assert login.json()["user"]["username"] == "enrolled"
    async with core.AsyncSessionLocal() as db:
        assert (await db.execute(text("PRAGMA foreign_key_check"))).all() == []
        assert (await db.scalars(select(User))).one().username == "enrolled"


async def test_demo_sessions_require_active_sandbox_identity(
    owner_client: httpx.AsyncClient, monkeypatch
) -> None:
    from jarvis.config.settings import get_settings
    from jarvis.database import core
    from jarvis.database.models import User
    from jarvis.server.routes.auth import reserve_local_owner

    monkeypatch.setattr(get_settings().server, "deployment_profile", "public_demo")
    await reserve_local_owner()
    endpoint = "/api/auth/demo-login"
    session = (await owner_client.post(endpoint)).raise_for_status().json()
    assert session["user"]["role"] == "demo" and session["user"]["organization_id"] != 1
    async with core.AsyncSessionLocal.begin() as db:
        user = await db.get(User, session["user"]["id"])
        user.is_active = False
    assert (await owner_client.post(endpoint)).status_code == 403
    async with core.AsyncSessionLocal.begin() as db:
        user = await db.get(User, session["user"]["id"])
        user.is_active = True
        user.role = "user"
    assert (await owner_client.post(endpoint)).status_code == 403
    credentials = {"username": "primary", "password": secrets.token_urlsafe(20)}
    response = await owner_client.post("/api/auth/register", json=credentials)
    assert response.raise_for_status().json()["user"]["id"] == 1


async def test_explicit_tool_plan_respects_policy(owner_client: httpx.AsyncClient) -> None:
    endpoint = "/api/plans/tools"
    write = {
        "id": 1,
        "description": "Save note",
        "tool_name": "write_file",
        "tool_params": {"file_path": "decision.txt", "content": "approved"},
    }
    goal = "Save a local note"
    for invalid in (
        [],
        [write, write],
        [dict(write, depends_on=[3])],
        [dict(write, tool_name="undefined_tool")],
        [dict(write, tool_params={})],
        [dict(write, agent_id="unexpected")],
    ):
        response = await owner_client.post(endpoint, json={"goal": goal, "steps": invalid})
        assert response.status_code == 422
    data = {"goal": goal, "steps": [write]}
    anonymous = httpx.Request("POST", owner_client.base_url.join(endpoint), json=data)
    assert (await owner_client.send(anonymous)).status_code == 403
    result = (await owner_client.post(endpoint, json=data)).raise_for_status().json()
    assert result["status"] == "pending" and result["requires_confirmation"]
    route = "/api/plans/" + result["id"]
    pending = (await owner_client.post(route + "/execute")).raise_for_status().json()
    assert pending["status"] == "awaiting_approval"
    assert pending["steps"][0]["approval_id"]
    cancelled = (await owner_client.post(route + "/cancel")).raise_for_status().json()
    assert cancelled["status"] == "cancelled"
    token = pending["steps"][0]["approval_id"]
    stale = await owner_client.post(f"/api/trust/approvals/{token}/approve")
    assert stale.status_code == 400
    queue = (await owner_client.get("/api/trust/approvals?status=pending")).json()
    assert token not in {row["id"] for row in queue["approvals"]}
    assert (await owner_client.post(route + "/resume")).json()["status"] == "cancelled"
