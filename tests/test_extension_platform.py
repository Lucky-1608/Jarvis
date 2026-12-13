"""Extension platform contracts: MCP, plugins, connectors, coding agent, memory scope."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest

from jarvis.config.settings import get_settings
from jarvis.engineering.coding_agent import (
    CodingAgentConfig,
    CodingAgentRunner,
    CodingAgentUnavailable,
)
from jarvis.integrations.connectors import (
    ConnectorNotConfigured,
    ConnectorRegistry,
)
from jarvis.plugins.sdk import PluginManifest, PluginSDKRegistry
from jarvis.security.policy import policy_engine
from jarvis.tools.base import (
    RiskLevel,
    Tool,
    ToolCategory,
    ToolMetadata,
    ToolParameter,
    ToolResult,
)
from jarvis.tools.mcp_adapter import MCPClient, MCPManager, MCPProxyTool, MCPServerConfig
from jarvis.tools.mcp_host import MCPHost
from jarvis.tools.registry import ToolRegistry

# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _clear_settings_cache():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


class FakeMCPServer:
    """In-memory MCP server: real JSON-RPC shapes, deterministic results."""

    def __init__(self, *, tools: list[dict[str, Any]] | None = None) -> None:
        self.tools = (
            tools
            if tools is not None
            else [
                {
                    "name": "echo",
                    "description": "Echo text back",
                    "inputSchema": {
                        "type": "object",
                        "properties": {"text": {"type": "string", "description": "text"}},
                        "required": ["text"],
                    },
                },
                {"name": "danger", "description": "Not allowlisted", "inputSchema": {}},
            ]
        )
        self.calls: list[dict[str, Any]] = []
        self.fail_times = 0

    async def __call__(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(payload)
        if self.fail_times > 0:
            self.fail_times -= 1
            raise ConnectionError("transient transport failure")
        method = payload.get("method")
        rid = payload.get("id")
        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": rid,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "serverInfo": {"name": "fake-server", "version": "0.1"},
                    "capabilities": {"tools": {}, "resources": {}, "prompts": {}},
                },
            }
        if method == "ping":
            return {"jsonrpc": "2.0", "id": rid, "result": {}}
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": rid, "result": {"tools": self.tools}}
        if method == "tools/call":
            name = payload["params"]["name"]
            args = payload["params"].get("arguments") or {}
            if name == "echo":
                return {
                    "jsonrpc": "2.0",
                    "id": rid,
                    "result": {"content": [{"type": "text", "text": args["text"]}]},
                }
            return {
                "jsonrpc": "2.0",
                "id": rid,
                "result": {"isError": True, "content": [{"type": "text", "text": "boom"}]},
            }
        if method == "resources/list":
            return {
                "jsonrpc": "2.0",
                "id": rid,
                "result": {"resources": [{"uri": "fake://doc", "name": "doc"}]},
            }
        if method == "resources/read":
            return {
                "jsonrpc": "2.0",
                "id": rid,
                "result": {"contents": [{"uri": "fake://doc", "text": "hello"}]},
            }
        if method == "prompts/list":
            return {
                "jsonrpc": "2.0",
                "id": rid,
                "result": {"prompts": [{"name": "greet", "description": "say hi"}]},
            }
        if method == "prompts/get":
            return {
                "jsonrpc": "2.0",
                "id": rid,
                "result": {
                    "messages": [{"role": "user", "content": {"type": "text", "text": "hi"}}]
                },
            }
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "no"}}

    def methods(self) -> list[str]:
        return [str(c.get("method")) for c in self.calls]


def _config(**kwargs: Any) -> MCPServerConfig:
    return MCPServerConfig(
        server_id=str(kwargs.pop("server_id", "fake")),
        name="Fake MCP",
        endpoint_url="https://mcp.example.invalid/rpc",
        timeout_s=5.0,
        **kwargs,
    )


class EchoTool(Tool):
    def __init__(self, *, name: str = "echo_tool", source: str = "builtin") -> None:
        self._meta = ToolMetadata(
            name=name,
            description="Echo a message",
            category=ToolCategory.CUSTOM,
            parameters=[ToolParameter(name="message", type="string", description="message")],
            risk_level=RiskLevel.LOW,
            source=source,
        )

    @property
    def metadata(self) -> ToolMetadata:
        return self._meta

    async def execute(self, **params: Any) -> ToolResult:
        return ToolResult(success=True, output=str(params.get("message", "")))


# ---------------------------------------------------------------------------
# MCP client
# ---------------------------------------------------------------------------


async def test_mcp_client_lifecycle_and_discovery() -> None:
    server = FakeMCPServer()
    client = MCPClient(_config(), transport=server)

    info = await client.initialize()
    assert info["serverInfo"]["name"] == "fake-server"
    assert client.connected is True
    assert client.protocol_version == "2024-11-05"
    assert "notifications/initialized" in server.methods()
    assert await client.ping() is True

    tools = await client.list_tools()
    assert {t["name"] for t in tools} == {"echo", "danger"}

    result = await client.call_tool("echo", {"text": "hi"})
    assert result["content"][0]["text"] == "hi"

    resources = await client.list_resources()
    assert resources[0]["uri"] == "fake://doc"
    assert (await client.read_resource("fake://doc"))["contents"][0]["text"] == "hello"

    prompts = await client.list_prompts()
    assert prompts[0]["name"] == "greet"
    assert (await client.get_prompt("greet"))["messages"][0]["role"] == "user"


async def test_mcp_client_enforces_allowlist_without_network_call() -> None:
    server = FakeMCPServer()
    client = MCPClient(_config(allowed_tools=["echo"]), transport=server)

    tools = await client.list_tools()
    assert [t["name"] for t in tools] == ["echo"]

    with pytest.raises(PermissionError):
        await client.call_tool("danger", {})
    assert not any(c.get("method") == "tools/call" for c in server.calls)


async def test_mcp_client_cancellation_is_best_effort_notification() -> None:
    server = FakeMCPServer()
    client = MCPClient(_config(), transport=server)

    await client.cancel_request("req-1", "user cancelled")
    notification = server.calls[-1]
    assert notification["method"] == "notifications/cancelled"
    assert "id" not in notification
    assert notification["params"]["requestId"] == "req-1"


async def test_mcp_client_retries_transient_transport_failure() -> None:
    server = FakeMCPServer()
    server.fail_times = 1
    client = MCPClient(_config(max_attempts=2), transport=server)

    await client.initialize()
    assert client.connected is True
    assert server.fail_times == 0


async def test_mcp_manager_reports_failed_recovery_honestly() -> None:
    manager = MCPManager()
    manager.add_server(_config(server_id="broken"), transport=FakeMCPServer())

    recovered = await manager.recover("broken")
    assert recovered["recovered"] is True

    async def failing(_: dict[str, Any]) -> dict[str, Any]:
        raise ConnectionError("down")

    manager.add_server(_config(server_id="down"), transport=failing)
    result = await manager.recover("down")
    assert result["recovered"] is False
    assert "down" in result["error"]
    assert manager.get("down").connected is False


async def test_mcp_proxy_tool_wraps_schema_and_flags_untrusted() -> None:
    server = FakeMCPServer()
    client = MCPClient(_config(default_risk_level=RiskLevel.MEDIUM), transport=server)
    await client.initialize()
    spec = (await client.list_tools())[0]

    proxy = MCPProxyTool(client, spec)
    assert proxy.name == "mcp_fake_echo"
    assert proxy.metadata.category == ToolCategory.MCP
    assert proxy.metadata.source == "mcp:fake"

    result = await proxy.execute(text="payload")
    assert result.success is True
    assert result.untrusted_data is True
    assert result.output[0]["text"] == "payload"

    invalid = await proxy.execute()
    assert invalid.success is False
    assert "Missing required parameter" in str(invalid.error)

    error_result = await MCPProxyTool(client, (await client.list_tools())[1]).execute()
    assert error_result.success is False


# ---------------------------------------------------------------------------
# MCP host
# ---------------------------------------------------------------------------


async def test_mcp_host_surface_and_authorization() -> None:
    registry = ToolRegistry()
    registry.register(EchoTool())
    registry.register(EchoTool(name="mcp_fake_echo", source="mcp:fake"))

    host = MCPHost(registry)
    init = await host.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert init["result"]["protocolVersion"]
    assert "untrusted" in init["result"]["instructions"]

    tools = (await host.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}))["result"][
        "tools"
    ]
    assert [t["name"] for t in tools] == ["echo_tool"]

    denied = await host.handle(
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "echo_tool"}}
    )
    assert denied["error"]["code"] == -32602
    assert "authorized" in denied["error"]["message"]

    reexport = await host.handle(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "mcp_fake_echo"},
        }
    )
    assert "re-exported" in reexport["error"]["message"]

    unknown = await host.handle({"jsonrpc": "2.0", "id": 5, "method": "nope"})
    assert unknown["error"]["code"] == -32601

    prompts = (await host.handle({"jsonrpc": "2.0", "id": 6, "method": "prompts/list"}))["result"][
        "prompts"
    ]
    names = {p["name"] for p in prompts}
    assert {"code_review", "bug_triage", "memory_recall"} <= names

    rendered = await host.handle(
        {
            "jsonrpc": "2.0",
            "id": 7,
            "method": "prompts/get",
            "params": {"name": "bug_triage", "arguments": {"report": "500 on login"}},
        }
    )
    assert "500 on login" in rendered["result"]["messages"][0]["content"]["text"]

    missing_arg = await host.handle(
        {"jsonrpc": "2.0", "id": 8, "method": "prompts/get", "params": {"name": "bug_triage"}}
    )
    assert missing_arg["error"]["code"] == -32602

    catalog = await host.handle(
        {
            "jsonrpc": "2.0",
            "id": 9,
            "method": "resources/read",
            "params": {"uri": "jarvis://tools/catalog"},
        }
    )
    assert catalog["result"]["contents"][0]["_meta"]["untrusted"] is True

    workspace = await host.handle(
        {
            "jsonrpc": "2.0",
            "id": 10,
            "method": "resources/read",
            "params": {"uri": "jarvis://workspace/secret.txt"},
        }
    )
    assert workspace["error"]["code"] == -32602


async def test_mcp_host_executes_only_through_executor_and_labels_output() -> None:
    registry = ToolRegistry()
    registry.register(EchoTool())

    seen: list[tuple[str, dict[str, Any]]] = []

    async def executor(name: str, args: dict[str, Any], principal: Any) -> dict[str, Any]:
        seen.append((name, args))
        return {"success": True, "output": "tooled", "metadata": {"source": "test"}}

    host = MCPHost(registry, tool_executor=executor)
    res = await host.handle(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "echo_tool", "arguments": {"message": "x"}},
        }
    )
    assert seen == [("echo_tool", {"message": "x"})]
    assert res["result"]["isError"] is False
    assert res["result"]["structuredContent"]["untrusted"] is True
    assert res["result"]["content"][0]["text"] == "tooled"

    bad = await host.handle(
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "echo_tool", "arguments": {}},
        }
    )
    assert bad["error"]["code"] == -32602


# ---------------------------------------------------------------------------
# Plugin SDK
# ---------------------------------------------------------------------------


def test_plugin_manifest_validation_rejects_unknown_contract(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("jarvis.plugins.sdk._STATE_FILE", tmp_path / "plugins.json")

    unknown_cap = PluginManifest(plugin_id="p1", name="P1", capabilities=["teleport"])
    assert any("unknown capabilities" in i for i in unknown_cap.validate())

    bad_version = PluginManifest(plugin_id="p2", name="P2", version="latest")
    assert any("semver-like" in i for i in bad_version.validate())

    too_new = PluginManifest(plugin_id="p3", name="P3", min_host_version="99.0.0")
    assert any("requires host >=" in i for i in too_new.validate())

    self_dep = PluginManifest(plugin_id="p4", name="P4", dependencies=["p4"])
    assert any("depend on itself" in i for i in self_dep.validate())


def test_plugin_install_update_uninstall_and_permission_gating(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("jarvis.plugins.sdk._STATE_FILE", tmp_path / "plugins.json")
    sdk = PluginSDKRegistry()

    sdk.register_manifest(PluginManifest(plugin_id="base", name="Base"))
    sdk.register_manifest(
        PluginManifest(
            plugin_id="child",
            name="Child",
            version="1.0.0",
            dependencies=["base"],
            required_permissions=["network"],
        )
    )

    installed = sdk.install("child")
    assert installed["enabled"] is True

    with pytest.raises(ValueError):
        sdk.update("child", "0.9.0")

    updated = sdk.update("child", "1.2.0")
    assert updated["version"] == "1.2.0"

    missing = sdk.missing_permissions("child", granted=set())
    assert missing == ["network"]
    allowed, reason = sdk.check_tool_allowed("child", granted=set())
    assert allowed is False and "lacks permissions" in reason
    allowed, _ = sdk.check_tool_allowed("child", granted={"network"})
    assert allowed is True

    with pytest.raises(ValueError):
        sdk.uninstall("base")

    sdk.set_enabled("child", False)
    allowed, reason = sdk.check_tool_allowed("child", granted={"network"})
    assert allowed is False and "disabled" in reason

    assert sdk.uninstall("child")["uninstalled"] is True
    assert sdk.uninstall("base")["uninstalled"] is True


def test_plugin_install_rejects_missing_dependency(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("jarvis.plugins.sdk._STATE_FILE", tmp_path / "plugins.json")
    sdk = PluginSDKRegistry()
    sdk.register_manifest(
        PluginManifest(plugin_id="orphan", name="Orphan", dependencies=["absent"])
    )
    with pytest.raises(KeyError):
        sdk.install("orphan")
    with pytest.raises(KeyError):
        sdk.install("never-registered")


# ---------------------------------------------------------------------------
# Connectors
# ---------------------------------------------------------------------------


async def test_connector_status_is_honest_about_placeholders(monkeypatch) -> None:
    registry = ConnectorRegistry()

    for name in (
        "GITHUB_TOKEN",
        "GOOGLE_CLIENT_ID",
        "GOOGLE_CLIENT_SECRET",
        "MICROSOFT_CLIENT_ID",
        "MICROSOFT_CLIENT_SECRET",
        "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY",
        "FIGMA_TOKEN",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GITHUB_TOKEN", "your_github_token_here")
    status = registry.status("github")
    assert status.configured is False
    assert status.status == "unconfigured"

    monkeypatch.setenv("GOOGLE_CLIENT_ID", "abc.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "real-secret-value")
    gw = registry.status("google_workspace")
    assert gw.configured is True
    assert gw.status == "configured_unverified"

    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "AKIAREAL")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "secretreal")
    assert registry.status("aws").status == "configured_unverified"

    assert registry.status("docker").status == "unconfigured"

    monkeypatch.setenv("VNEXUS_PAT", "vnexus_sk_test_dummy")
    monkeypatch.delenv("VNEXUS_BASE_URL", raising=False)
    vn = registry.status("v_nexus")
    assert vn.configured is True
    assert vn.status == "configured_unverified"
    probe = await registry.probe("v_nexus")
    assert probe["status"] == "unverified"


async def test_connector_probe_uses_mock_transport_and_reports_failure(monkeypatch) -> None:
    registry = ConnectorRegistry()
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_real_token_value")
    monkeypatch.delenv("GITHUB_API_URL", raising=False)

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer ghp_real_token_value"
        assert request.url.path == "/user"
        return httpx.Response(200, json={"login": "octocat"})

    result = await registry.probe("github", transport=httpx.MockTransport(handler))
    assert result["status"] == "ok"
    assert result["http_status"] == 200

    def unauthorized(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"message": "Bad credentials"})

    result = await registry.probe("github", transport=httpx.MockTransport(unauthorized))
    assert result["status"] == "error"
    assert result["http_status"] == 401

    blocked = await registry.probe("slack")
    assert blocked["status"] == "blocked"
    assert blocked["missing_env"] == ["SLACK_BOT_TOKEN"]


async def test_connector_probe_refuses_oauth_and_socket_without_claiming_success(
    monkeypatch,
) -> None:
    registry = ConnectorRegistry()
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "secret")
    oauth = await registry.probe("google_workspace")
    assert oauth["status"] == "blocked"
    assert "OAuth" in oauth["reason"]

    monkeypatch.setenv("DOCKER_HOST", "tcp://127.0.0.1:2375")
    sock = await registry.probe("docker")
    assert sock["status"] == "unverified"

    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "AKIAREAL")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "secret")
    signing = await registry.probe("aws")
    assert signing["status"] == "unverified"


async def test_connector_request_json_requires_configuration(monkeypatch) -> None:
    registry = ConnectorRegistry()
    monkeypatch.delenv("NOTION_API_KEY", raising=False)
    with pytest.raises(ConnectorNotConfigured):
        await registry.request_json("notion", "GET", "/users/me")


# ---------------------------------------------------------------------------
# Coding agent
# ---------------------------------------------------------------------------


def _write_script(tmp_path: Path, body: str) -> Path:
    script = tmp_path / "agent.py"
    script.write_text(body, encoding="utf-8")
    return script


async def test_coding_agent_reports_unavailable_without_executable(tmp_path) -> None:
    cfg = CodingAgentConfig(command="", args="", repo_root=tmp_path)
    cfg.resolved_command = lambda: ""  # type: ignore[method-assign]
    runner = CodingAgentRunner(cfg)
    with pytest.raises(CodingAgentUnavailable):
        await runner.run("do work", cwd=tmp_path)


async def test_coding_agent_bounded_run_streams_and_summarizes(tmp_path) -> None:
    script = _write_script(
        tmp_path,
        "import sys\ntask = sys.stdin.read().strip()\nprint('got:' + task)\nprint('done')\n",
    )
    cfg = CodingAgentConfig(
        command=sys.executable, args=str(script), timeout_s=30, repo_root=tmp_path
    )
    events: list[dict[str, Any]] = []
    runner = CodingAgentRunner(cfg)

    result = await runner.run("refactor module", cwd=tmp_path, on_event=events.append)
    assert result.available is True
    assert result.success is True
    assert result.exit_code == 0
    assert result.status == "completed"
    assert "got:refactor module" in result.stdout
    assert isinstance(result.changes["clean"], bool)
    assert "diff_stat" in result.changes
    types = [e["type"] for e in events]
    assert types[0] == "status" and types[-1] == "done"


async def test_coding_agent_enforces_time_budget(tmp_path) -> None:
    script = _write_script(tmp_path, "import time\ntime.sleep(30)\n")
    cfg = CodingAgentConfig(
        command=sys.executable, args=str(script), timeout_s=10, repo_root=tmp_path
    )
    cfg.timeout_s = 1  # minimal bounded budget
    runner = CodingAgentRunner(cfg)

    result = await runner.run("long task", cwd=tmp_path)
    assert result.timed_out is True
    assert result.status == "timed_out"
    assert result.success is False


async def test_coding_agent_cooperative_cancellation(tmp_path) -> None:
    script = _write_script(tmp_path, "import time\ntime.sleep(30)\n")
    cfg = CodingAgentConfig(
        command=sys.executable, args=str(script), timeout_s=60, repo_root=tmp_path
    )
    runner = CodingAgentRunner(cfg)
    cancel = asyncio.Event()

    async def trigger() -> None:
        await asyncio.sleep(0.6)
        cancel.set()

    task = asyncio.create_task(trigger())
    result = await runner.run("cancel me", cwd=tmp_path, cancel=cancel)
    await task
    assert result.cancelled is True
    assert result.status == "cancelled"
    assert result.success is False


# ---------------------------------------------------------------------------
# Memory scope, compression and provenance
# ---------------------------------------------------------------------------


@pytest.fixture
async def isolated_db(tmp_path, monkeypatch):
    from jarvis.database import core
    from jarvis.database.migrations import run_migrations

    monkeypatch.setenv("JARVIS_SECRET_KEY", "extension-test-secret-key-at-least-32b")
    monkeypatch.setenv("JARVIS_DEPLOYMENT_PROFILE", "personal_prod")
    monkeypatch.setenv("JARVIS_AUTO_MIGRATE", "true")
    monkeypatch.setenv("JARVIS_FILE_ROOT", str(tmp_path))
    get_settings.cache_clear()
    policy_engine.resume_autonomous_execution()
    url = f"sqlite+aiosqlite:///{(tmp_path / 'ext_test.db').as_posix()}"
    engine = core.configure_database(url)
    await run_migrations()
    yield engine
    await engine.dispose()
    get_settings.cache_clear()


async def test_memory_project_allowlist_blocks_cross_project_reads(
    isolated_db, monkeypatch
) -> None:
    from jarvis.memory.memory_manager import MemoryManager

    mm = MemoryManager()

    async def fake_embed(texts: list[str]) -> list[list[float]]:
        return [[float(len(t) % 7) / 7.0] * 8 for t in texts]

    monkeypatch.setattr(mm, "_embed_async", fake_embed)

    await mm.store(
        "alpha project deploys on Fridays", project_id="alpha", user_id=7, organization_id=1
    )
    await mm.store(
        "beta project uses redis caching", project_id="beta", user_id=7, organization_id=1
    )

    alpha_hits = await mm.search(
        "deploys", user_id=7, organization_id=1, project_ids=["alpha"], strict_scope=True
    )
    assert alpha_hits
    assert all(r.entry.project_id == "alpha" for r in alpha_hits)

    cross = await mm.search(
        "redis", user_id=7, organization_id=1, project_ids=["alpha"], strict_scope=True
    )
    assert all("redis" not in r.entry.content for r in cross)

    keyword_hits = await mm.search(
        "redis", user_id=7, organization_id=1, mode="keyword", project_id="beta"
    )
    assert keyword_hits and keyword_hits[0].entry.project_id == "beta"

    with pytest.raises(ValueError):
        await mm.search("x", user_id=7, mode="telepathy")

    other_user = await mm.search("redis", user_id=99, organization_id=1)
    assert other_user == []


async def test_memory_compression_preserves_provenance(isolated_db, monkeypatch) -> None:
    from jarvis.memory.memory_manager import MemoryManager

    mm = MemoryManager()

    async def fake_embed(texts: list[str]) -> list[list[float]]:
        return [[0.1] * 8 for _ in texts]

    monkeypatch.setattr(mm, "_embed_async", fake_embed)

    for idx in range(6):
        await mm.store(
            f"conversation note number {idx} about deployment",
            category="conversation",
            user_id=11,
            organization_id=2,
            project_id="gamma",
        )

    result = await mm.compress_memories(
        user_id=11,
        organization_id=2,
        category="conversation",
        project_id="gamma",
        max_items=10,
        min_items=4,
        retention_days=7,
    )
    assert result["compressed"] is True
    assert result["source_count"] == 6
    summary_id = result["summary_ids"][0]

    history = await mm.get_history(result["source_ids"][0], user_id=11)
    assert history is not None
    assert history["chain"][0]["superseded_by"] == summary_id
    assert history["chain"][0]["version"] >= 1

    with pytest.raises(PermissionError):
        await mm.get_history(result["source_ids"][0], user_id=999)

    exported = await mm.export_memories(user_id=11, organization_id=2)
    assert exported["count"] >= 1


async def test_experience_timeline_snapshot_and_scoped_deletion(isolated_db) -> None:
    from jarvis.memory.experience import experience_engine

    await experience_engine.record(
        kind="decision",
        subject="database",
        summary="Use SQLite for local dev",
        outcome="success",
        user_id=21,
        organization_id=3,
        project_id="delta",
    )
    await experience_engine.record(
        kind="correction",
        subject="routing",
        summary="Prefer fallback before retrying the same provider",
        outcome="failed",
        user_id=21,
        organization_id=3,
        project_id="delta",
    )

    listed = await experience_engine.list_experiences(user_id=21, organization_id=3)
    assert len(listed) == 2

    timeline = await experience_engine.timeline(user_id=21, organization_id=3, days=7)
    assert timeline["total"] == 2
    assert timeline["buckets"][0]["total"] == 2

    snapshot = await experience_engine.snapshot(user_id=21, organization_id=3, project_id="delta")
    assert snapshot["record_count"] == 2
    assert snapshot["decisions"] and snapshot["corrections"]

    exported = await experience_engine.export_experiences(user_id=21, organization_id=3)
    assert exported["count"] == 2

    first_id = listed[0]["id"]
    with pytest.raises(PermissionError):
        await experience_engine.delete_experience(first_id, user_id=999)

    assert await experience_engine.delete_experience(first_id, user_id=21) is True
    removed = await experience_engine.delete_scope(user_id=21, organization_id=3)
    assert removed == 1
    remaining = await experience_engine.list_experiences(user_id=21, organization_id=3)
    assert remaining == []


async def test_runner_preserves_argument_boundaries_and_caps_bytes(tmp_path: Path) -> None:
    script = _write_script(tmp_path, "import sys; print(sys.argv[1]); sys.stdout.flush()")
    cfg = CodingAgentConfig(command=sys.executable, args=[str(script), "a b"], repo_root=tmp_path)
    result = await CodingAgentRunner(cfg).run("task", cwd=tmp_path)
    assert result.success and result.stdout.strip() == "a b"
    script.write_text("import sys; sys.stdout.buffer.write(b'x'*100000)", encoding="utf8")
    cfg.max_output_bytes = 200
    result = await CodingAgentRunner(cfg).run("bounded", cwd=tmp_path)
    assert result.truncated and not result.success and result.status == "output_limit"


async def test_no_replay_after_ambiguous_mcp_delivery():
    server = FakeMCPServer()
    server.fail_times = 1
    client = MCPClient(_config(max_attempts=2), transport=server)
    client.connected = True
    with pytest.raises(ConnectionError):
        await client.call_tool("echo", {"text": "once"})
    assert len(server.calls) == 1
    assert not client.connected


async def test_mcp_rejects_mismatched_response_id():
    async def wrong_id(payload):
        return {"jsonrpc": "2.0", "id": "wrong", "result": {"tools": []}}

    client = MCPClient(_config(), transport=wrong_id)
    with pytest.raises(ValueError, match="response"):
        await client.list_tools()


async def test_cron_expression_controls_recurrence(isolated_db):
    from datetime import UTC, datetime

    from jarvis.personal.service import personal_service

    now = datetime(2026, 1, 5, 12, 2, tzinfo=UTC)
    kwargs = dict(
        user_id=1,
        organization_id=None,
        title="Review results",
        job_type="reminder",
        run_at_iso=now.isoformat(),
        timezone="Asia/Kolkata",
    )
    await personal_service.schedule_job(**kwargs, cron_expr="*/15 * * * *")
    await personal_service.process_due_jobs(now=now)
    jobs = await personal_service.list_jobs(user_id=1)
    assert jobs[0]["next_run_at"].startswith("2026-01-05T12:15")
    assert jobs[0]["attempts"] == 1
    with pytest.raises(ValueError):
        await personal_service.schedule_job(**kwargs, cron_expr="not cron")


async def test_research_actor_and_citation_integrity(isolated_db, monkeypatch):
    from types import SimpleNamespace

    from fastapi import HTTPException

    from jarvis.research.engine import ResearchEngine
    from jarvis.server.auth import AuthPrincipal
    from jarvis.server.routes import research

    async def chat(*args, **kwargs):
        return SimpleNamespace(content="Fictitious evidence [S99]")

    engine = ResearchEngine(router=SimpleNamespace(chat=chat))
    monkeypatch.setattr(research, "_get_engine", lambda: engine)
    monkeypatch.setattr(engine._memory._settings, "embeddings_enabled", False)
    report = await engine.deep_research(
        "Orbital records",
        user_id=1,
        organization_id=7,
        enable_web=False,
        documents=[{"title": "Handbook", "content": "Orbital records use UTC."}],
    )
    owner = AuthPrincipal(1, "local", "admin", 7)
    sid = report["session_id"]
    assert (await research.get_research_session(sid, owner))["claims"][0]["citations"] == ["S1"]
    for other in (AuthPrincipal(2, "other", "admin", 7), AuthPrincipal(1, "local", "admin", 8)):
        for get in (research.get_research_session, research.export_research_markdown):
            with pytest.raises(HTTPException) as exc:
                await get(sid, other)
            assert exc.value.status_code == 404
        assert (await research.list_research_sessions(principal=other))["count"] == 0
    assert "[S99]" not in report["report_markdown"]
    assert "[S1]" in report["report_markdown"]
