"""Opt-in loopback acceptance with real server processes, SQLite, Chromium and no mocks.

Run from a checkout without .env after npm run build. Results stay under build/.
"""

from __future__ import annotations

import asyncio
import json
import os
import secrets
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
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
import os,sys,threading,uvicorn
server = uvicorn.Server(uvicorn.Config("jarvis.server.app:app",host="127.0.0.1",
    port=int(os.environ["JARVIS_PORT"]),proxy_headers=False,access_log=False))
def stop():
    sys.stdin.readline()
    server.should_exit = True
threading.Thread(target=stop, daemon=True).start()
server.run()
"""


@contextmanager
def running(area: Path, key: str) -> Iterator[tuple[httpx.Client, psutil.Process]]:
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
    env.update(
        JARVIS_SECRET_KEY=key,
        JARVIS_REQUIRE_AUTH="true",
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
            stdin=subprocess.PIPE,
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
            assert child.stdin
            child.stdin.close()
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
        browser = play.chromium.launch(channel="chrome", headless=True)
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
        for i, route in enumerate(ROUTES, 1):
            page.evaluate("route => {location.hash=route}", route)
            page.wait_for_timeout(850)
            heading = page.locator("h1, h2").first
            title = heading.inner_text() if heading.count() else "no heading"
            overflow = page.evaluate("document.documentElement.scrollWidth>innerWidth")
            print(i, route, title[:44], "overflow", overflow, flush=True)
            if "no heading" == title or overflow:
                issues.append(f"render {route}")
            if route == "/desktop":
                assert page.locator("#typing-profile option").count() == 5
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
        assert index["indexed_count"] == 1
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
    asyncio.run(check_mcp(base, key, online=False))


if __name__ == "__main__":
    main()
