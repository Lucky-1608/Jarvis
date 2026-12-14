"""Opt-in loopback acceptance with real server processes, SQLite, Chromium and no mocks.

Run from a checkout without .env after npm run build. Results stay under build/.
"""

from __future__ import annotations

import asyncio
import json
import os
import secrets
import socket
import sqlite3
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import psutil

ROOT = Path(__file__).resolve().parents[1]
ROUTES = (
    "/",
    "/chat",
    "/voice",
    "/agents",
    "/agents?tab=inspector",
    "/desktop",
    "/desktop?tab=screen",
    "/workflows",
    "/workflows?tab=builder",
    "/developer?tab=workspace",
    "/developer",
    "/research",
    "/memory",
    "/memory?tab=graph",
    "/memory?tab=experience",
    "/personal",
    "/personal?tab=tasks",
    "/developer?tab=workspace",
    "/developer?tab=terminal",
    "/settings?tab=models",
    "/settings?tab=providers",
    "/tools",
    "/tools?tab=plugins",
    "/tools?tab=connectors",
    "/trust?tab=approvals",
    "/trust?tab=security",
    "/monitor",
    "/monitor?tab=logs",
    "/monitor?tab=notifications",
    "/settings",
)
BOOT = """
import os,threading,time,uvicorn
import psutil
server = uvicorn.Server(uvicorn.Config("jarvis.server.app:app",host="127.0.0.1",
    port=int(os.environ["JARVIS_PORT"]),proxy_headers=False,access_log=False))
def stop():
    # Do not block a thread on stdin. On Windows this can stall native module initialization.
    parent = psutil.Process().parent()
    while not os.path.exists(os.environ["AUDIT_STOP"]) and parent and parent.is_running():
        time.sleep(0.1)
    server.should_exit = True
threading.Thread(target=stop, daemon=True).start()
server.run()
"""


@contextmanager
def running(
    area: Path, key: str, *, local_models: bool = False
) -> Iterator[tuple[httpx.Client, psutil.Process]]:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {
            "SYSTEMROOT",
            "PATH",
            "PATHEXT",
            "APPDATA",
            "LOCALAPPDATA",
            "USERPROFILE",
            "PROGRAMFILES",
            "WINDIR",
            "SYSTEMDRIVE",
            "COMSPEC",
            "PROGRAMDATA",
        }
    }
    stop = area / ("stop-" + secrets.token_hex(8))
    env.update(
        AUDIT_STOP=str(stop),
        JARVIS_SECRET_KEY=key,
        JARVIS_REQUIRE_AUTH="true",
        JARVIS_APPROVAL_TTL_SECONDS="30",
        JARVIS_AUTO_MIGRATE="true",
        JARVIS_DEPLOYMENT_PROFILE="personal_prod",
        JARVIS_START_BRIDGES="false",
        EMBEDDINGS_ENABLED="false",
        GRAPHIFY_DATA_DIR=str(area / "graphs"),
        JARVIS_PLUGIN_STATE_FILE=str(area / "plugins.json"),
        JARVIS_PORT=str(port),
        JARVIS_DATABASE_URL=f"sqlite+aiosqlite:///{area.as_posix()}/run.db",
        JARVIS_FILE_ROOT=str(area / "files"),
        HF_HUB_OFFLINE="1",
        PYTHONUTF8="1",
        PYTHONPATH=str(ROOT),
        TEMP=str(area),
        TMP=str(area),
    )
    if local_models:
        env.update(
            PYTHONPATH=os.pathsep.join((str(ROOT), str(ROOT / "build" / "inference"))),
            OPENVINO_LLM_PATH=os.environ["OPENVINO_LLM_PATH"],
            OPENVINO_WHISPER_PATH=os.environ["OPENVINO_WHISPER_PATH"],
            OPENVINO_TELEMETRY_DISABLED="1",
            JARVIS_YUNET_MODEL=str(ROOT / "build/models/face_detection_yunet_2023mar.onnx"),
            JARVIS_SFACE_MODEL=str(ROOT / "build/models/face_recognition_sface_2021dec.onnx"),
            STT_PROVIDER="openvino",
            TTS_PROVIDER="pyttsx3",
            AI_PRIMARY_PROVIDER="openvino_local",
            AI_FALLBACK_PROVIDERS="",
        )
    base = f"http://127.0.0.1:{port}"
    start = time.perf_counter()
    with (
        (area / "api.log").open("ab") as log,
        httpx.Client(
            base_url=base,
            timeout=60,
            trust_env=False,
        ) as api,
    ):
        child = subprocess.Popen(
            [sys.executable, "-c", BOOT],
            cwd=area,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
        )
        try:
            for _ in range(300):
                if child.poll() is not None:
                    raise RuntimeError("Server exited. Inspect the isolated api.log")
                try:
                    if api.get("/api/health/ready").json().get("status") == "ready":
                        break
                except httpx.TransportError:
                    pass
                time.sleep(0.15)
            else:
                raise TimeoutError("Startup timed out")
            process = psutil.Process(child.pid)
            process = max(
                [process, *process.children(recursive=True)], key=lambda p: p.memory_info().rss
            )
            print(
                "ready_ms",
                round((time.perf_counter() - start) * 1000),
                "rss_MiB",
                round(process.memory_info().rss / 2**20),
                flush=True,
            )
            assert api.get("/api/tools").status_code == 403
            api.headers["X-API-Key"] = key
            yield api, process
        finally:
            stop.touch()
            try:
                child.wait(timeout=30)
            except subprocess.TimeoutExpired:
                for worker in psutil.Process(child.pid).children(recursive=True):
                    worker.terminate()
                child.terminate()
                child.wait(timeout=10)
                raise
            assert child.returncode == 0, "Server failed to shut down cleanly"


def browser_walk(api: httpx.Client, area: Path, key: str) -> None:
    from playwright.sync_api import sync_playwright

    base = str(api.base_url).rstrip("/")
    issues: list[str] = []
    with sync_playwright() as play:
        browser = play.chromium.launch(
            channel="chrome", headless=True, args=["--mute-audio", "--deny-permission-prompts"]
        )
        page = browser.new_page(viewport={"width": 1360, "height": 820})
        page.set_default_timeout(12000)
        page.add_init_script(f"localStorage.setItem('JARVIS_BACKEND_URL', {json.dumps(base)})")
        page.on("pageerror", lambda err: issues.append(type(err).__name__))

        def observe(response):
            url = urlsplit(response.url)
            if url.path.startswith("/api/") and response.status >= 400:
                issues.append(f"{response.status} {url.path}")

        page.on("response", observe)
        page.goto(base, wait_until="domcontentloaded")
        page.get_by_role("tab", name="API key").click()
        page.locator("#jarvis-apikey").fill(key)
        page.get_by_role("button", name="Connect with API key").click()
        page.locator("[data-core-mode=command]").first.wait_for(timeout=30000)
        page.wait_for_timeout(3500)
        print("fps", page.evaluate("window.__JARVIS_CORE_FPS__"), flush=True)
        page.screenshot(path=str(area / "command.png"), timeout=30000)
        page.keyboard.press("Control+k")
        dialog = page.get_by_role("dialog", name="Command palette and global search")
        dialog.wait_for()
        entry = dialog.get_by_label("Search workspaces and content")
        assert entry.evaluate("field => document.activeElement === field")
        page.keyboard.press("Escape")
        dialog.wait_for(state="hidden")
        toggle = page.get_by_title("Toggle 2D reduced-motion core")
        toggle.click()
        page.locator("[data-core-renderer=canvas-2d-fallback]").first.wait_for()
        page.wait_for_timeout(300)
        assert "FPS" not in page.locator("[data-core-mode=command]").first.inner_text()
        assert page.evaluate("window.__JARVIS_CORE_FPS__") is None
        page.screenshot(path=str(area / "fallback.png"))
        toggle.click()
        page.locator("[data-core-renderer=webgl-5layer]").first.wait_for()
        page.wait_for_function("() => window.__JARVIS_CORE_FPS__ > 0", timeout=30000)
        page.context.set_offline(True)
        try:
            page.get_by_text("Offline", exact=True).first.wait_for()
            page.screenshot(path=str(area / "offline.png"))
        finally:
            page.context.set_offline(False)
        page.get_by_text("Offline", exact=True).first.wait_for(state="hidden")
        print("palette focus, Escape, 2D fallback and network recovery passed", flush=True)
        page.wait_for_timeout(1500)
        pending = checkpoint(api, "cancel-me.txt")
        plan_route = "/api/plans/" + pending["id"]
        for state, operation in (
            ("awaiting_approval", ""),
            ("paused", "pause"),
            ("idle", "cancel"),
        ):
            if operation:
                api.post(plan_route + "/" + operation).raise_for_status()
            core = page.locator("[data-core-mode=command]").first
            page.wait_for_function(
                "() => document.querySelector('[data-core-mode=command]')?.dataset.coreState === "
                + json.dumps(state),
                timeout=10000,
            )
            assert core.get_attribute("data-core-state") == state
            page.wait_for_timeout(500)
            page.screenshot(path=str(area / f"{state}.png"))
        assert not (area / "files" / "cancel-me.txt").exists()
        stale = pending["steps"][1]["approval_id"]
        assert api.post(f"/api/trust/approvals/{stale}/approve").status_code == 400
        print("approval, paused and cancelled core states passed", flush=True)
        for i, route in enumerate(ROUTES, 1):
            page.evaluate("route => {location.hash=route}", route)
            page.wait_for_timeout(850)
            heading = page.locator("h1, h2").first
            title = heading.inner_text() if heading.count() else "no heading"
            overflow = page.evaluate("document.documentElement.scrollWidth>innerWidth")
            print(i, route, title[:44], "overflow", overflow, flush=True)
            if "no heading" == title or overflow:
                issues.append(f"render {route}")
            if route == "/voice" and "--check-mic-denial" in sys.argv:
                # Confirm denial before clicking. This run must never open a real microphone.
                page.context.grant_permissions([], origin=base)
                assert (
                    page.evaluate(
                        "async () => (await navigator.permissions.query({name:'microphone'})).state"
                    )
                    == "denied"
                )
                wake = page.get_by_role("button", name="Record wake phrase")
                wake.click()
                page.get_by_text("Microphone access", exact=True).first.wait_for()
                assert wake.is_enabled()
                assert not page.get_by_label("Review voice command").count()
                print("Denied microphone recovered without opening a voice turn", flush=True)
            if route == "/desktop":
                assert page.locator("#typing-profile option").count() == 5
            if route == "/developer?tab=workspace":
                # Projects and files share one route. Exercise a different task on each visit.
                page.get_by_role("button", name="Index Project", exact=True).first.click()
                files = page.get_by_label("Filter project files")
                files.wait_for()
                if i == 10:
                    page.get_by_text("class Planet", exact=True).first.wait_for()
                    print("project index and Python symbols passed", flush=True)
                else:
                    files.fill("not-an-indexed-file-876")
                    page.get_by_text("Files (0)", exact=True).wait_for()
                    files.fill("orbit.py")
                    page.get_by_role("button", name="sample/orbit.py", exact=True).click()
                    assert page.get_by_label("Target file path").input_value() == "sample/orbit.py"
                    print("file filter, no results and open in patch editor passed", flush=True)
            if route == "/developer":
                path = area / "files" / "sample" / "orbit.py"
                before = path.read_bytes()
                search = page.get_by_label("Search codebase")
                search.fill("class Planet")
                search.press("Enter")
                page.get_by_text("sample/orbit.py:1", exact=True).first.click()
                assert page.get_by_label("Target file path").input_value() == "sample/orbit.py"
                assert b"        pass" in before
                page.get_by_label("Original code snippet").fill("pass")
                replacement = page.get_by_label("Proposed replacement code")
                replacement.fill("return 2")
                with page.expect_response(
                    lambda r: urlsplit(r.url).path == "/api/developer/patch/propose"
                ) as diff:
                    page.get_by_role("button", name="Generate Unified Diff").click()
                assert diff.value.ok and "+        return 2" in diff.value.json()["unified_diff"]
                request = page.get_by_role("button", name="Request patch approval")
                request.wait_for()
                assert path.read_bytes() == before
                replacement.fill("return 3")
                assert not request.count()
                replacement.fill("return 2")
                request.click()
                apply = page.get_by_role("button", name="Apply approved patch")
                apply.wait_for()
                assert path.read_bytes() == before
                page.get_by_role("button", name="Approval center (").click()
                patch = (
                    page.get_by_role("dialog", name="Pending approvals")
                    .get_by_text("coding_apply_patch", exact=True)
                    .locator("../..")
                )
                assert "sample/orbit.py" in patch.inner_text()
                with page.expect_response(
                    lambda r: urlsplit(r.url).path.endswith("/approve")
                ) as approved:
                    patch.get_by_role("button", name="Approve", exact=True).click()
                assert approved.value.ok and path.read_bytes() == before
                page.get_by_role("button", name="Approval center (").click()
                apply.click()
                page.get_by_text("Applied to sample/orbit.py", exact=True).wait_for()
                assert path.read_bytes() == before.replace(b"pass", b"return 2")
                page.screenshot(path=str(area / "patch.png"))
                print(
                    "browser search, preview, changed input, approval menu and exact edit passed",
                    flush=True,
                )
            if route == "/developer?tab=terminal":
                page.get_by_label("Pytest target path").fill(
                    "fixture/data/worktrees/edit/test_sum.py"
                )
                page.get_by_role("button", name="Run Pytest", exact=True).click()
                page.get_by_text("Exit code 0", exact=True).wait_for(timeout=60000)
                page.get_by_text("1 passed", exact=False).first.wait_for()
                print("browser pytest against repaired Git worktree passed", flush=True)
            if route == "/memory?tab=graph":
                page.get_by_text("Index an authorized code folder").click()
                page.get_by_label("Graph project name").fill("orbit")
                page.get_by_label("Source directory").fill("sample")
                with page.expect_response(
                    lambda response: response.url.endswith("/api/graph/project"), timeout=130000
                ) as graph_response:
                    page.get_by_role("button", name="Add project", exact=True).click()
                assert graph_response.value.ok, graph_response.value.status
                page.get_by_label("Select Knowledge Graph project").locator(
                    "option[value=orbit]"
                ).wait_for(state="attached", timeout=30000)
                page.get_by_label("Knowledge graph search query").fill("Planet")
                page.get_by_role("button", name="Visualize Entity").click()
                page.locator(".react-flow__edge").first.wait_for(state="attached")
                page.get_by_text("orbit.py", exact=True).first.wait_for()
                page.wait_for_timeout(600)
                page.screenshot(path=str(area / "graph.png"))
                rel = (
                    api.get(
                        "/api/graph/path",
                        params={
                            "project_name": "orbit",
                            "source": "orbit",
                            "target": "orbit_planet",
                        },
                    )
                    .raise_for_status()
                    .json()
                )
                assert rel["path"][0]["edge_to_next"]["relation"]
                result = (
                    api.post(
                        "/api/tools/execute",
                        json={
                            "tool_name": "GraphQueryTool",
                            "params": {"entity": "Planet", "project_name": "orbit"},
                        },
                    )
                    .raise_for_status()
                    .json()
                )
                assert result["success"] and result["output"]["count"] > 0
                print("browser AST, plugin and graph path passed", flush=True)
            if route == "/trust?tab=security":
                page.get_by_text("approval.consumed", exact=True).first.wait_for(timeout=8000)
                page.get_by_text("write_file", exact=True).first.wait_for(timeout=8000)
                print("browser audit action and receipt passed", flush=True)
            if route == "/monitor?tab=logs":
                logs = api.get("/api/observability/logs").raise_for_status().json()
                write = next(
                    row
                    for row in logs["tool_calls"]
                    if row["tool_id"] == "write_file" and row["trace_id"]
                )
                field = page.get_by_label("Filter execution logs")
                field.fill(write["trace_id"])
                page.get_by_text("write_file", exact=True).first.wait_for(timeout=8000)
                page.get_by_text("trace=" + write["trace_id"], exact=True).first.wait_for()
                field.fill("no-logged-event-" + secrets.token_hex(6))
                page.get_by_text("No tool logs matched.", exact=True).wait_for()
                print("browser execution trace and empty filter passed", flush=True)
            if route == "/monitor":
                page.get_by_text("CPU / Memory", exact=True).first.wait_for()
                page.screenshot(path=str(area / "monitor.png"))
            if route == "/agents":
                page.screenshot(path=str(area / "agents.png"))
        page.set_viewport_size({"width": 390, "height": 844})
        page.evaluate("location.hash='/'")
        page.wait_for_timeout(2000)
        page.screenshot(path=str(area / "mobile.png"))
        assert not page.evaluate("document.documentElement.scrollWidth>innerWidth")
        page.get_by_role("button", name="Open navigation menu").click()
        drawer = page.get_by_role("dialog", name="Navigation drawer")
        drawer.wait_for()
        page.keyboard.press("Escape")
        drawer.wait_for(state="hidden")
        print("mobile navigation and Escape passed", flush=True)
        print("issues", sorted(set(issues)), flush=True)
        browser.close()
    assert not issues, "Unexpected API or rendering errors"


async def check_mcp(base: str, key: str, *, online: bool) -> None:
    from jarvis.tools.mcp_adapter import MCPClient, MCPServerConfig

    client = MCPClient(
        MCPServerConfig(
            server_id="audit",
            name="Audit",
            endpoint_url=base.rstrip("/") + "/api/tools/mcp/host",
            headers={"X-API-Key": key},
            allow_private_network=True,
            max_attempts=1,
            timeout_s=4,
        )
    )
    if online:
        await client.initialize()
        assert "get_datetime" in {tool["name"] for tool in await client.list_tools()}
        assert await client.list_resources() and await client.list_prompts()
        answer = await client.call_tool("get_datetime", {})
        assert not answer["isError"] and answer["structuredContent"]["untrusted"]
        assert datetime.now().date().isoformat() in answer["content"][0]["text"]
        try:
            await client.call_tool("write_file", {})
        except RuntimeError as exc:
            assert "Unknown tool" in str(exc)
        else:
            raise AssertionError("Unlisted tool available via MCP")
    else:
        assert not await client.ping() and not client.connected
    print("MCP online" if online else "MCP disconnect", "passed", flush=True)


def checkpoint(api: httpx.Client, name: str) -> dict:
    plan = {
        "goal": "Read the clock then save an approved local marker",
        "steps": [
            {"id": 0, "description": "Read clock", "tool_name": "get_datetime"},
            {
                "id": 1,
                "description": "Write marker",
                "tool_name": "write_file",
                "tool_params": {"file_path": name, "content": "checkpoint reached"},
                "depends_on": [0],
            },
        ],
    }
    saved = api.post("/api/plans/tools", json=plan).raise_for_status().json()
    assert saved["status"] == "pending" and len(saved["steps"]) == 2
    path = "/api/plans/" + saved["id"]
    pending = api.post(path + "/execute").raise_for_status().json()
    assert pending["status"] == "awaiting_approval", pending["status"]
    first, second = pending["steps"]
    assert first["status"] == "completed" and first["attempts"] == 1
    assert second["approval_id"] and second["status"] == "awaiting_approval"
    return pending


def resume_checkpoint(api: httpx.Client, pending: dict, target: Path) -> None:
    path = "/api/plans/" + pending["id"]
    before = api.get(path).raise_for_status().json()
    assert before["status"] == "awaiting_approval" and not target.exists()
    token = pending["steps"][1]["approval_id"]
    assert before["steps"][1]["approval_id"] == token
    api.post(f"/api/trust/approvals/{token}/approve").raise_for_status()
    assert not target.exists()
    after = api.post(path + "/resume").raise_for_status().json()
    assert after["status"] == "completed", after["status"]
    assert after["response"]["provider"] == "deterministic"
    first = after["steps"][0]
    assert first["attempts"] == 1 and first["result"] == pending["steps"][0]["result"]
    assert target.read_text("utf8") == "checkpoint reached"
    unchanged = target.stat().st_mtime_ns
    assert api.post(path + "/resume").raise_for_status().json()["status"] == "completed"
    assert target.stat().st_mtime_ns == unchanged
    print("checkpoint restored across processes, approved once, no replay", flush=True)


def check_isolated_edit(api: httpx.Client, root: Path) -> None:
    """Use a real Git worktree, policy-approved edits and an unchanged test contract."""
    from jarvis.engineering.worktree import WorktreeManager

    repo = root / "fixture"
    repo.mkdir()

    def git(*args: str) -> None:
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
            cwd=repo,
            timeout=15,
            check=True,
            capture_output=True,
        )

    git("init")
    contract = (
        "from calc import add\n\ndef test_sum():\n"
        "    assert add(2, 3) == 5\n    assert add(-8, 3) == -5\n"
    )
    original = "def add(a, b):\n    return a - b\n"
    (repo / "test_sum.py").write_text(contract, encoding="utf8")
    (repo / "calc.py").write_text(original, encoding="utf8")
    git("add", "test_sum.py", "calc.py")
    git("commit", "-m", "fixture")
    trees = WorktreeManager(repo)
    tree = Path(trees.create_worktree("edit")["path"])
    assert tree.is_relative_to(root) and tree != repo
    manager = WorktreeManager(tree)
    before = manager.run_tests("test_sum.py")
    assert before["exit_code"] == 1 and "assert -1 == 5" in before["stdout"], before
    target = tree / "calc.py"
    request = {
        "file_path": target.relative_to(root).as_posix(),
        "test_path": (tree / "test_sum.py").relative_to(root).as_posix(),
    }
    proposal = api.post("/api/developer/patch/diagnose-arithmetic", json=request)
    diagnosis = proposal.raise_for_status().json()
    assert diagnosis["cases"] == 2 and not diagnosis["applied"]
    assert diagnosis["target_text"] == original and diagnosis["unified_diff"]
    edited = diagnosis["replacement_text"]
    compile(edited, str(target), "exec")
    payload = {
        "file_path": request["file_path"],
        "target_text": original,
        "replacement_text": edited,
    }
    action = "/api/developer/patch/apply"
    pending = api.post(action, json=payload).raise_for_status().json()
    assert pending["status"] == "awaiting_approval"
    token = pending["approval_id"]
    api.post(f"/api/trust/approvals/{token}/approve").raise_for_status()
    altered = dict(payload, approval_id=token, replacement_text="changed")
    assert api.post(action, json=altered).status_code == 403
    assert target.read_text("utf8") == original
    approved = dict(payload, approval_id=token)
    assert api.post(action, json=approved).raise_for_status().json()["applied"]
    assert api.post(action, json=approved).status_code == 403
    assert target.read_text("utf8") == edited
    assert (tree / "test_sum.py").read_text("utf8") == contract
    assert (repo / "calc.py").read_text("utf8") == original
    assert manager.run_tests("test_sum.py")["passed"]
    assert not trees.cleanup_worktree("edit") and target.exists()
    print(
        "approved Git worktree edit passed, test failed then passed, AST proposed fix",
        flush=True,
    )


def backup_and_restore(area: Path) -> Path:
    """Use the online backup API twice and retain the original and backup unmodified."""
    restored = area / "restore"
    restored.mkdir()
    (restored / "files").mkdir()
    backup = area / "copy.db"
    for source, dest in ((area / "run.db", backup), (backup, restored / "run.db")):
        assert source.is_file() and not dest.exists()
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as conn:
            with closing(sqlite3.connect(dest)) as copy:
                conn.backup(copy)
                assert copy.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
                assert copy.execute("PRAGMA foreign_key_check").fetchall() == []
    return restored


def main() -> None:
    sys.path.insert(0, str(ROOT))
    (ROOT / "build").mkdir(exist_ok=True)
    area = ROOT / "build" / ("audit-" + secrets.token_hex(4))
    area.mkdir()
    print(area.name, flush=True)
    key = secrets.token_urlsafe(32)
    (area / "files").mkdir()
    with running(area, key) as (api, process):
        for label in ("tools", "agents/definitions", "agents/roles"):
            result = api.get("/api/" + label).raise_for_status().json()
            print(label, result["count"], flush=True)
            (area / (label.replace("/", "-") + ".json")).write_text(
                json.dumps(result), encoding="utf8"
            )
        data = {"content": "orbital canary", "project_id": "audit"}
        ids = api.post("/api/memory", json=data).raise_for_status().json()["ids"]
        assert len(ids) == 1
        restored = backup_and_restore(area)
        saved = checkpoint(api, "checkpoint.txt")
        due = datetime.now(UTC) + timedelta(seconds=3)
        job = (
            api.post(
                "/api/personal/jobs",
                json={
                    "title": "Audit reminder",
                    "run_at_iso": due.isoformat(),
                    "idempotency_key": "once",
                    "job_type": "reminder",
                },
            )
            .raise_for_status()
            .json()
        )
        assert job["status"] == "scheduled"
        print("active_MiB", round(process.memory_info().rss / 2**20), flush=True)
    with running(area, key) as (api, process):
        resume_checkpoint(api, saved, area / "files" / "checkpoint.txt")
        for _ in range(30):
            jobs = api.get("/api/personal/jobs").raise_for_status().json()["jobs"]
            row = next(j for j in jobs if j["id"] == job["id"])
            if row["status"] == "completed":
                break
            time.sleep(0.5)
        assert row["status"] == "completed" and row["attempts"] == 1
        assert not api.post("/api/personal/jobs/run-due").raise_for_status().json()["processed"]
        print("scheduled job after restart passed", flush=True)
        base = str(api.base_url)
        asyncio.run(check_mcp(base, key, online=True))
        query = "/api/memory/search?mode=keyword&query=orbital&project_id="
        start = time.perf_counter()
        found = api.get(query + "audit").raise_for_status().json()["results"]
        print("search_ms", round((time.perf_counter() - start) * 1000, 2))
        assert [item["id"] for item in found] == ids
        assert not api.get(query + "other").raise_for_status().json()["results"]
        api.delete("/api/memory/" + ids[0]).raise_for_status()
        assert not api.get(query + "audit").raise_for_status().json()["results"]
        print("restart, project separation, delete passed", flush=True)
        note = area / "files" / "notes.md"
        note.write_text("orbital notebook", encoding="utf8")
        args = {"project_id": "audit"}
        index = api.post("/api/knowledge/index", json=args).raise_for_status().json()
        assert index["indexed_count"] == 2
        args["query"] = "orbital"
        search = "/api/knowledge/search"
        assert api.post(search, json=args).raise_for_status().json()["count"] == 1
        note.unlink()
        assert api.post(search, json=args).raise_for_status().json()["count"] == 0
        print("live indexing and removal passed", flush=True)
        report = (
            api.post(
                "/api/research/run",
                json={
                    "query": "Orbit timing",
                    "enable_web": False,
                    "enable_synthesis": False,
                    "documents": [
                        {
                            "title": "Handbook",
                            "content": "Orbit timing uses UTC.",
                            "ref": "doc://handbook",
                        }
                    ],
                },
            )
            .raise_for_status()
            .json()
        )
        assert report["claims"][0]["citations"] == ["S1"]
        assert report["sources"][0]["url_or_ref"] == "doc://handbook"
        export = api.get("/api/research/sessions/" + report["session_id"] + "/export.md")
        assert "Orbit timing uses UTC. [S1]" in export.raise_for_status().text
        print("document citation and export passed", flush=True)
        request = {
            "tool_name": "write_file",
            "params": {
                "file_path": "approved.txt",
                "content": "approved text ✓",
            },
        }
        action = "/api/tools/execute"
        target = area / "files" / "approved.txt"
        pending = api.post(action, json=request).raise_for_status().json()
        assert pending["status"] == "awaiting_approval" and not target.exists()
        token = pending["approval_id"]
        api.post(f"/api/trust/approvals/{token}/approve").raise_for_status()
        assert not target.exists()
        request["approval_id"] = token
        start = time.perf_counter()
        assert api.post(action, json=request).raise_for_status().json()["success"]
        print("approved_write_ms", round((time.perf_counter() - start) * 1000, 2), flush=True)
        assert target.read_text(encoding="utf8") == request["params"]["content"]
        assert api.post(action, json=request).status_code == 403
        print("approval, content and replay passed", flush=True)
        toggle = "/api/plugins/file_manager/"
        api.post(toggle + "disable").raise_for_status()
        assert api.post(action, json=request).status_code == 404
        api.post(toggle + "enable").raise_for_status()
        assert api.post(action, json=request).status_code == 403
        print("plugin revocation and restore passed", flush=True)
        stale = {
            "tool_name": "write_file",
            "params": {"file_path": "expired.txt", "content": "must not be written"},
        }
        p = api.post(action, json=stale).raise_for_status().json()
        assert p["status"] == "awaiting_approval"
        stale_id = p["approval_id"]
        api.post(f"/api/trust/approvals/{stale_id}/approve").raise_for_status()
        deadline = time.monotonic() + 31
        check_isolated_edit(api, area / "files")
        source = area / "files" / "sample"
        source.mkdir()
        (source / "orbit.py").write_text(
            "class Planet:\n    def rotate(self):\n        pass\n", encoding="utf8"
        )
        metrics = api.get("/api/observability/system").raise_for_status().json()
        assert 0 <= metrics["cpu_percent"] <= 100 and metrics["memory"]
        print("metrics", list(metrics), "cpu", metrics["cpu_percent"], flush=True)
        if "--browser" in sys.argv:
            browser_walk(api, area, key)
        time.sleep(max(0, deadline - time.monotonic()))
        denied = api.post(action, json=dict(stale, approval_id=stale_id))
        assert denied.status_code == 403 and "expired" in denied.text.lower(), denied.status_code
        expired = api.get("/api/trust/approvals?status=expired").raise_for_status().json()
        assert stale_id in {r["id"] for r in expired["approvals"]}
        assert not (area / "files" / "expired.txt").exists()
        print("elapsed approval rejected and persisted as expired", flush=True)
    asyncio.run(check_mcp(base, key, online=False))
    with running(restored, key) as (api, _):
        recovered = api.get(query + "audit").raise_for_status().json()["results"]
        assert [item["id"] for item in recovered] == ids
        assert not api.get(query + "other").raise_for_status().json()["results"]
        print("SQLite backup, integrity and restored API read passed", flush=True)
        credentials = {"username": "fixture", "password": secrets.token_urlsafe(24)}
        session = api.post("/api/auth/register", json=credentials).raise_for_status().json()
        assert session["user"]["id"] == 1 and session["user"]["role"] == "admin"
        with httpx.Client(
            base_url=api.base_url,
            trust_env=False,
            headers={"Authorization": "Bearer " + session["access_token"]},
        ) as account:
            assert account.get("/api/auth/me").raise_for_status().json()["user_id"] == 1
            own = account.get(query + "audit").raise_for_status().json()["results"]
            assert [item["id"] for item in own] == ids
            account.post("/api/auth/logout").raise_for_status()
            assert account.get("/api/auth/me").status_code == 403
        print("restored owner registration, memory continuity and JWT logout passed", flush=True)


if __name__ == "__main__":
    main()
