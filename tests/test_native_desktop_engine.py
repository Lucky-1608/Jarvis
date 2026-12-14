"""Tests for the Native Windows Desktop Engine (DLL, SendInput Unicode, UIA, Guards)."""

from __future__ import annotations

import asyncio
import ctypes
import json
import os
import secrets
import subprocess
import sys
from collections.abc import AsyncIterator
from contextlib import aclosing
from pathlib import Path
from typing import Any

import psutil
import pytest

from jarvis.automation.desktop.native_engine import native_desktop_engine
from jarvis.automation.desktop.typing_scheduler import TypingConfig, TypingScheduler
from jarvis.security.policy import policy_engine


class _FakeDesktopEngine:
    """Deterministic engine double for unit-testing TypingScheduler edge cases."""

    def __init__(
        self,
        *,
        fail_focus_after: int | None = None,
        password_field: bool = False,
        fail_send: bool = False,
    ):
        self.typed_chars: list[str] = []
        self.is_emergency_stopped = False
        self.fail_focus_after = fail_focus_after
        self.password_field = password_field
        self.fail_send = fail_send

    def verify_target(self, **kwargs):
        if self.is_emergency_stopped:
            return False, "Emergency stop is active", {}
        if self.password_field and not kwargs.get("allow_password_field"):
            return (
                False,
                "Refused automatic input into password field",
                {"hwnd": 100, "pid": 1, "process": "app.exe", "title": "App"},
            )
        if self.fail_focus_after is not None and len(self.typed_chars) >= self.fail_focus_after:
            return (
                False,
                "Unexpected focus change",
                {"hwnd": 999, "pid": 2, "process": "other.exe", "title": "Other"},
            )
        return (
            True,
            "verified",
            {"hwnd": 100, "pid": 1, "process": "notepad.exe", "title": "Untitled - Notepad"},
        )

    def send_character(self, ch: str) -> bool:
        if self.fail_send or self.is_emergency_stopped:
            return False
        self.typed_chars.append(ch)
        return True


@pytest.mark.asyncio
async def test_typing_scheduler_unicode_profiles_pause_cancel_and_guards():
    # 1. Unicode + surrogate pair + multiline preservation
    fake = _FakeDesktopEngine()
    sched = TypingScheduler(engine=fake)  # type: ignore[arg-type]
    sample = "Hello Jarvis!\nLine 2: αβγ 🚀"
    res = await sched.type_text(sample, config=TypingConfig(profile="turbo", wpm=600))
    assert res["state"] == "completed"
    assert "".join(fake.typed_chars) == sample
    assert res["chars_typed"] == len(sample)

    # 2. Password field refusal
    pw_engine = _FakeDesktopEngine(password_field=True)
    pw_sched = TypingScheduler(engine=pw_engine)  # type: ignore[arg-type]
    pw_res = await pw_sched.type_text("secret123", config=TypingConfig(profile="turbo"))
    assert pw_res["state"] == "error"
    assert "password" in (pw_res["error"] or "").lower()
    assert len(pw_engine.typed_chars) == 0

    # 3. Unexpected focus loss stops typing immediately
    focus_engine = _FakeDesktopEngine(fail_focus_after=5)
    focus_sched = TypingScheduler(engine=focus_engine)  # type: ignore[arg-type]
    focus_res = await focus_sched.type_text(
        "0123456789ABCDEF", config=TypingConfig(profile="turbo", wpm=600)
    )
    assert focus_res["state"] == "error"
    assert "focus" in (focus_res["error"] or "").lower()
    assert len(focus_engine.typed_chars) == 5

    # 4. Failed SendInput detection
    err_engine = _FakeDesktopEngine(fail_send=True)
    err_sched = TypingScheduler(engine=err_engine)  # type: ignore[arg-type]
    err_res = await err_sched.type_text("abc", config=TypingConfig(profile="turbo"))
    assert err_res["state"] == "error"

    # 5. Pause & Resume + Cancellation
    slow_engine = _FakeDesktopEngine()
    slow_sched = TypingScheduler(engine=slow_engine)  # type: ignore[arg-type]

    async def _run_and_cancel():
        task = asyncio.create_task(
            slow_sched.type_text("ABCDEFGHIJKLMNOPQRSTUVWXYZ", config=TypingConfig(profile="slow"))
        )
        await asyncio.sleep(0.08)
        slow_sched.pause()
        assert slow_sched.status["state"] == "paused"
        slow_sched.resume()
        await asyncio.sleep(0.05)
        slow_sched.cancel()
        return await task

    cancel_res = await _run_and_cancel()
    assert cancel_res["state"] == "cancelled"
    assert cancel_res["chars_typed"] < 26


@pytest.mark.parametrize(
    ("profile", "speed", "sentence", "paragraph"),
    [
        ("slow", 35, 220, 380),
        ("natural", 65, 130, 240),
        ("fast", 115, 55, 110),
        ("turbo", 240, 15, 30),
        ("custom", 180, 42, 98),
    ],
)
async def test_profile_delays_preserve_punctuation_and_blank_lines(
    profile, speed, sentence, paragraph, monkeypatch
):
    engine = _FakeDesktopEngine()
    scheduler = TypingScheduler(engine)  # type: ignore[arg-type]
    delays = []

    async def record_delay(seconds: float) -> bool:
        delays.append(seconds)
        return True

    monkeypatch.setattr(scheduler, "_cancellable_sleep", record_delay)
    config = TypingConfig(profile=profile)
    if profile == "custom":
        config.wpm = speed
        config.sentence_pause_ms = sentence
        config.paragraph_pause_ms = paragraph
    result = await scheduler.type_text("A!?\r\n\r\n  B", config=config)
    assert result["wpm_target"] == speed and result["state"] == "completed"
    assert "".join(engine.typed_chars) == "A!?\n\n  B"
    extra = [0, sentence, 0, 0, paragraph, 0, 0, 0]
    assert delays == pytest.approx([12 / speed + ms / 1000 for ms in extra])


async def test_queue_saturation_and_cancel_release_owner():
    engine = _FakeDesktopEngine()
    scheduler = TypingScheduler(engine)  # type: ignore[arg-type]
    closed = asyncio.Event()

    async def chunks():
        try:
            while True:
                yield "X"
        finally:
            closed.set()

    job = asyncio.create_task(
        scheduler.type_stream(chunks(), config=TypingConfig(wpm=10, max_queue_size=1))
    )
    try:
        async with asyncio.timeout(2):
            while not engine.typed_chars:
                await asyncio.sleep(0.01)
        scheduler.pause()
        with pytest.raises(RuntimeError, match="owns the keyboard"):
            await scheduler.type_text("other")
        assert scheduler.status["chars_queued"] == 2
    finally:
        scheduler.cancel()
        result = await asyncio.wait_for(job, 1)
    await asyncio.wait_for(closed.wait(), 1)
    assert result["state"] == "cancelled"
    assert engine.typed_chars == ["X"]
    assert (await scheduler.type_text("Y"))["state"] == "completed"
    assert engine.typed_chars == ["X", "Y"]


async def test_stream_error_stops_after_delivered_prefix():
    engine = _FakeDesktopEngine()
    scheduler = TypingScheduler(engine)  # type: ignore[arg-type]
    starts = 0

    async def pieces():
        nonlocal starts
        starts += 1
        yield "A"
        while not scheduler.status["chars_typed"]:
            await asyncio.sleep(0.01)
        raise ConnectionError("sample sensitive text")

    result = await asyncio.wait_for(scheduler.type_stream(pieces()), 2)
    assert result["state"] == "error" and result["chars_typed"] == 1
    assert "ConnectionError" in result["error"] and "sensitive" not in result["error"]
    assert starts == 1 and engine.typed_chars == ["A"]


@pytest.mark.asyncio
async def test_policy_emergency_stop_halts_native_engine(tmp_path, monkeypatch):
    monkeypatch.setattr(policy_engine, "_state_file", lambda: tmp_path / "policy.json")
    if policy_engine.is_paused or native_desktop_engine.is_emergency_stopped:
        pytest.skip("Operator stop already active")
    fake = _FakeDesktopEngine()
    sched = TypingScheduler(engine=fake)  # type: ignore[arg-type]
    policy_engine.pause_autonomous_execution()
    try:
        assert native_desktop_engine.is_emergency_stopped is True
        fake.is_emergency_stopped = True
        res = await sched.type_text("blocked", config=TypingConfig(profile="turbo"))
        assert res["state"] == "error"
    finally:
        policy_engine.resume_autonomous_execution()
        native_desktop_engine.reset_emergency_stop()


def _is_restricted_sandbox_token() -> bool:
    """Return True when the current Windows process runs inside a restricted sandbox token."""
    if sys.platform != "win32":
        return False
    try:
        from ctypes import wintypes

        token = wintypes.HANDLE()
        k32 = ctypes.windll.kernel32
        adv = ctypes.windll.advapi32
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        k32.CloseHandle.restype = wintypes.BOOL
        adv.OpenProcessToken.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.HANDLE),
        ]
        adv.OpenProcessToken.restype = wintypes.BOOL
        adv.IsTokenRestricted.argtypes = [wintypes.HANDLE]
        adv.IsTokenRestricted.restype = wintypes.BOOL
        if not adv.OpenProcessToken(k32.GetCurrentProcess(), 0x0008, ctypes.byref(token)):
            return False
        try:
            return bool(adv.IsTokenRestricted(token))
        finally:
            k32.CloseHandle(token)
    except Exception:
        return False


async def test_desktop_progress_is_scoped_to_the_invoking_workspace():
    from jarvis.events.bus import EventBus
    from jarvis.server.auth import AuthPrincipal
    from jarvis.server.routes.hud import event_visible

    scheduler = TypingScheduler(_FakeDesktopEngine())  # type: ignore[arg-type]
    scheduler._bus = EventBus()
    await scheduler.type_text("A", user_id=1, organization_id=8)
    event = scheduler._bus.get_history("desktop.typing_completed")[0]
    assert event_visible(event, AuthPrincipal(1, "owner", "admin", 8))
    assert not event_visible(event, AuthPrincipal(1, "owner", "admin", 9))
    assert not event_visible(event, AuthPrincipal(2, "viewer", "user", 8))
    assert "target_title" not in event.data
    assert event.data["chars_typed"] == 1


async def test_document_scope_is_rechecked_during_typing():
    class ChangedDocument(_FakeDesktopEngine):
        def verify_target(self, **kwargs):
            if self.typed_chars and kwargs.get("expected_title_substr") == "Untitled":
                return False, "Target window title mismatch", {}
            return super().verify_target(**kwargs)

    engine = ChangedDocument()
    scheduler = TypingScheduler(engine)  # type: ignore[arg-type]
    result = await scheduler.type_text("AB", expected_title_substr="Untitled")
    assert result["state"] == "error"
    assert engine.typed_chars == ["A"]


def test_activation_fails_when_foreground_owner_changes(monkeypatch):
    from jarvis.automation.desktop.window import WindowManager

    if sys.platform != "win32":
        pytest.skip("Windows window manager")
    before = dict(hwnd=7, pid=11, process="demo.exe", title="draft", elevated=False)
    monkeypatch.setattr(native_desktop_engine, "enumerate_windows", lambda: [before])
    monkeypatch.setattr(native_desktop_engine, "activate_window", lambda hwnd: True)
    monkeypatch.setattr(native_desktop_engine, "get_foreground_info", lambda: dict(before, pid=12))
    result = WindowManager.activate_window("draft", hwnd=7)
    assert result["status"] == "failed"


def _approved_chrome_turn(tmp_path: Path, marker: str, target: dict[str, Any], text: str) -> None:
    """Require real HTTP approvals, single-use binding, UIA and a matching HUD event."""
    from urllib.parse import urlsplit

    from audit_acceptance import ROOT, running
    from websockets.sync.client import connect

    if (ROOT / ".env").exists():
        raise RuntimeError("Use an isolated checkout without .env")
    area = tmp_path / "api"
    (area / "files").mkdir(parents=True)
    engine = native_desktop_engine
    key = secrets.token_urlsafe(32)

    def verified_editor() -> bool:
        return (
            engine.verify_target(**target)[0]
            and engine.get_focused_element().get("automation_id") == "target"
        )

    with running(area, key) as (api, _):

        def approved(path: str, payload: dict[str, Any]) -> dict[str, Any]:
            assert verified_editor()
            pending = api.post(path, json=payload).raise_for_status().json()
            assert pending.get("status") == "awaiting_approval"
            token = pending["approval_id"]
            assert verified_editor()
            api.post(f"/api/trust/approvals/{token}/approve").raise_for_status()
            assert verified_editor()
            signed = dict(payload, approval_id=token)
            result = api.post(path, json=signed).raise_for_status().json()
            assert verified_editor()
            assert api.post(path, json=signed).status_code == 403
            return result

        hwnd = target["expected_hwnd"]
        activation = approved("/api/desktop/window/activate", {"hwnd": hwnd, "title": marker})
        assert activation["status"] == "success" and activation["hwnd"] == hwnd
        assert verified_editor()
        assert activation["pid"] == target["expected_pid"]
        host = urlsplit(str(api.base_url)).netloc
        with connect(
            f"ws://{host}/api/hud/ws", additional_headers={"X-API-Key": key}, proxy=None
        ) as ws:
            args = dict(target)
            args["expected_title"] = args.pop("expected_title_substr")
            result = approved("/api/desktop/type", {**args, "text": text, "wpm": 240})
            assert result["state"] == "completed" and result["chars_typed"] == len(text)
            seen = []
            for _ in range(40):
                frame = json.loads(ws.recv(timeout=5))
                if not frame["type"].startswith("desktop.typing_"):
                    continue
                assert frame["data"]["session_id"] == result["session_id"]
                assert "target_title" not in frame["data"]
                seen.append(frame["type"])
                if frame["type"] == "desktop.typing_completed":
                    assert frame["data"]["chars_typed"] == len(text)
                    break
            assert seen == ["desktop.typing_started", "desktop.typing_completed"]
        # The common readback loop below waits for the Chrome renderer and window
        # manager to publish the verified title. SendInput alone is insufficient.
        assert verified_editor()


async def _exercise_chrome_safety(
    scheduler: TypingScheduler,
    marker: str,
    target: dict[str, Any],
    focus_id: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Read back real keyboard events only on the inert, isolated test page."""
    from jarvis.providers.base import Message
    from jarvis.providers.openvino_local import OpenVINOLocalProvider

    engine = native_desktop_engine
    provider = OpenVINOLocalProvider()
    sample: list[str] = []

    async def readback(expected: str) -> None:
        async with asyncio.timeout(4):
            while True:
                current = engine.get_foreground_info()
                assert current["hwnd"] == target["expected_hwnd"]
                assert current["pid"] == target["expected_pid"]
                if marker + "-" + expected + "-end" in current["title"]:
                    return
                await asyncio.sleep(0.03)

    async def generated() -> AsyncIterator[str]:
        prompt = Message(role="user", content="List the English names of numbers one to fifty.")
        async with aclosing(provider.chat_stream([prompt], temperature=0, max_tokens=180)) as parts:
            async for part in parts:
                for char in part.content:
                    if char.isascii() and char.isalnum():
                        sample.append(char)
                        yield char
                        if len(sample) == 1:
                            await readback(char)
                            assert provider.busy, "No generation overlap with native readback"
                        if len(sample) == 12:
                            return

    async with asyncio.timeout(60):
        result = await scheduler.type_stream(
            generated(),
            config=TypingConfig(expected_focus_id=focus_id, max_queue_size=2, wpm=240),
            **target,
        )
        assert result["state"] == "completed", result["error"]
        assert len(sample) == result["chars_typed"] == 12
        assert not provider.busy
        await readback("".join(sample))
        # A '!' on this page moves focus to a second inert input in the SAME window.
        lost = await scheduler.type_text(
            "!X", config=TypingConfig(expected_focus_id=focus_id, wpm=30), **target
        )
        assert lost["state"] == "error" and "focus" in lost["error"].casefold()
        assert lost["chars_typed"] == 1
        await readback("moved")
        ok, _, fg = engine.verify_target(**target)
        assert ok and fg["focus_id"] != focus_id
        assert engine.get_focused_element().get("automation_id") == "sink"
        # Use the real stop hooks and persist only to this disposable session.
        monkeypatch.setattr(policy_engine, "_state_file", lambda: tmp_path / "policy.json")
        assert not engine.is_emergency_stopped
        try:
            job = asyncio.create_task(
                scheduler.type_text(
                    "ABCD", config=TypingConfig(expected_focus_id=fg["focus_id"], wpm=10), **target
                )
            )
            try:
                await readback("sinkA")
                policy_engine.pause_autonomous_execution()
                stopped = await job
                assert engine.is_emergency_stopped and stopped["state"] == "emergency_stopped"
                assert stopped["chars_typed"] == 1
                await asyncio.sleep(1.3)
                await readback("sinkA")
            finally:
                if not job.done():
                    scheduler.cancel()
                    await job
        finally:
            if (tmp_path / "policy.json").exists():
                policy_engine.resume_autonomous_execution()
                engine.reset_emergency_stop()


@pytest.fixture
def notepad_api(application: str, tmp_path: Path):
    """Start the server before any test document owns the foreground."""
    if application != "notepad" or os.getenv("JARVIS_NOTEPAD_STREAM_TEST") != "1":
        yield None
        return
    from audit_acceptance import ROOT, running

    if (ROOT / ".env").exists():
        raise RuntimeError("Use the isolated checkout")
    area = tmp_path / "notepad-api"
    (area / "files").mkdir(parents=True)
    with running(area, secrets.token_urlsafe(32), local_models=True) as (api, _):
        yield api


async def _approved_notepad_stream(
    api: Any, target: dict[str, Any], focus: str, document: Path, original: str
) -> None:
    """Check a real local stream, pausing and cancelling in an owned scratch editor."""
    engine = native_desktop_engine

    def verify() -> None:
        valid, reason, fg = engine.verify_target(**target)
        if not valid:
            pytest.fail(f"Scratch editor verification failed: {reason.split(':')[0]}")
        assert fg["focus_id"] == focus and fg["process"].lower() == "notepad.exe"

    verify()
    data = dict(target)
    data["expected_title"] = data.pop("expected_title_substr")
    data.update(
        stream_prompt="Write a short paragraph about the seasons. Plain English prose only.",
        profile="custom",
        wpm=100,
    )
    path = "/api/desktop/type"
    pending = api.post(path, json=data).raise_for_status().json()
    assert pending["status"] == "awaiting_approval"
    approval = pending["approval_id"]
    verify()
    api.post(f"/api/trust/approvals/{approval}/approve").raise_for_status()
    data["approval_id"] = approval
    verify()
    job = asyncio.create_task(asyncio.to_thread(api.post, path, json=data))
    try:
        async with asyncio.timeout(45):
            while True:
                await asyncio.sleep(0.12)
                verify()
                if job.done():
                    result = job.result().raise_for_status().json()
                    pytest.fail(f"Stream ended before pause: {result.get('state')}")
                info = api.get("/api/desktop/status").raise_for_status().json()["typing"]
                if info["chars_typed"] >= 3:
                    break
            paused = api.post("/api/desktop/pause").raise_for_status().json()
            assert paused["state"] == "paused"
            await asyncio.sleep(0.25)
            before = api.get("/api/desktop/status").raise_for_status().json()["typing"]
            await asyncio.sleep(0.55)
            after = api.get("/api/desktop/status").raise_for_status().json()["typing"]
            assert before["chars_typed"] == after["chars_typed"]
            verify()
            assert api.post("/api/desktop/resume").raise_for_status().json()["state"] == "typing"
            await asyncio.sleep(0.8)
    finally:
        api.post("/api/desktop/cancel").raise_for_status()
        response = await asyncio.wait_for(job, timeout=8)
    result = response.raise_for_status().json()
    assert result["state"] == "cancelled" and result["session_id"] == info["session_id"]
    assert result["chars_typed"] > after["chars_typed"]
    verify()
    assert api.post(path, json=data).status_code == 403
    verify()
    assert engine.send_hotkey(["ctrl", "s"])
    for _ in range(40):
        await asyncio.sleep(0.1)
        saved = document.read_text(encoding="utf-8-sig")
        if saved != original:
            break
    assert saved.startswith(original) and len(saved) - len(original) == result["chars_typed"]
    print("Notepad API paused, resumed and cancelled after", result["chars_typed"], "chars")


@pytest.mark.skipif(
    sys.platform != "win32" or os.environ.get("JARVIS_DESKTOP_ACCEPTANCE") != "1",
    reason="Requires explicit interactive Windows acceptance session",
)
@pytest.mark.parametrize("application", ["notepad", "chrome", "vscode"])
async def test_native_win32_dll_and_live_notepad_typing(
    application: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, notepad_api: Any
) -> None:
    """Use a unique temporary document. Never select an existing application by class."""
    engine = native_desktop_engine
    assert engine.is_available
    if _is_restricted_sandbox_token() or engine.is_emergency_stopped:
        pytest.skip("Restricted process or operator stop is active")
    marker = f"jarvis-{secrets.token_hex(10)}"
    document = tmp_path / f"{marker}.txt"
    document.write_text("", encoding="utf8")
    profile = tmp_path / "profile"
    local = Path(os.environ["LOCALAPPDATA"])
    programs = Path(os.environ["ProgramFiles"])
    text = "Jarvis \u03b1\u03b2\u03b3 \U0001f680"
    if application == "chrome":
        extended = os.getenv("JARVIS_DESKTOP_SAFETY_ACCEPTANCE") == "1"
        probe = ""
        if extended:
            probe = (
                "const sink=document.createElement('textarea');sink.id='sink';"
                "document.body.appendChild(sink);"
                f"const report=v=>document.title='{marker}-'+v+'-end';"
                "sink.oninput=()=>report('sink'+sink.value);"
                "box.addEventListener('input',()=>{"
                f"const v=box.value.slice({json.dumps(text)}.length);"
                "if(v.endsWith('!')){sink.focus();report('moved')}else if(v)report(v)});"
            )
        document = document.with_suffix(".html")
        document.write_text(
            f"<title>{marker}</title><textarea id='target' autofocus></textarea>"
            f"<script>const box=document.getElementById('target');"
            f"const sample={json.dumps(text)};"
            f"box.oninput=()=>{{document.title='{marker}-'+(box.value===sample?'verified':"
            "(sample.startsWith(box.value)?'prefix':'mismatch')+box.value.length)};"
            f"{probe}box.focus()</script>",
            encoding="utf8",
        )
        executable = programs / "Google/Chrome/Application/chrome.exe"
        args = [
            f"--user-data-dir={profile}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-background-networking",
            "--disable-sync",
            "--force-renderer-accessibility",
            "--app=" + document.as_uri(),
        ]
    elif application == "vscode":
        executable = local / "Programs/Microsoft VS Code/Code.exe"
        if not executable.exists():
            executable = programs / "Microsoft VS Code/Code.exe"
        settings = profile / "User/settings.json"
        settings.parent.mkdir(parents=True)
        settings.write_text(
            json.dumps(
                {
                    "workbench.startupEditor": "none",
                    "editor.accessibilitySupport": "on",
                    "telemetry.telemetryLevel": "off",
                    "update.mode": "none",
                    "workbench.welcomePage.walkthroughs.openOnInstall": False,
                    "editor.autoIndent": "none",
                    "editor.quickSuggestions": False,
                }
            ),
            encoding="utf8",
        )
        args = [
            "--new-window",
            "--disable-extensions",
            "--force-renderer-accessibility",
            "--user-data-dir",
            str(profile),
            "--extensions-dir",
            str(tmp_path / "extensions"),
            str(document),
        ]
        text += "\n  code"
    else:
        executable = Path(os.environ["SystemRoot"]) / "System32/notepad.exe"
        args = [str(document)]
        text += "\n  line"
    if not executable.is_file():
        pytest.skip(f"{application} is unavailable")
    prior = set(psutil.pids())
    if application == "notepad" and any(
        (p.info["name"] or "").casefold() == "notepad.exe" for p in psutil.process_iter(["name"])
    ):
        pytest.skip("Notepad already running. Do not attach to its existing host.")
    proc = subprocess.Popen([str(executable), *args])
    owned = None
    try:
        for _ in range(100):
            await asyncio.sleep(0.2)
            matches = [
                w
                for w in engine.enumerate_windows()
                if marker in w["title"]
                and w["pid"] not in prior
                and w["process"].lower() == executable.name.lower()
            ]
            if len(matches) == 1:
                owned = matches[0]
                break
        if not owned:
            pytest.skip("No unique test-owned window appeared")
        # Electron can replace its splash HWND during startup. Resolve the test
        # document again after the workbench has loaded, before requesting focus.
        if application == "vscode":
            await asyncio.sleep(6)
            ready = [
                w
                for w in engine.enumerate_windows()
                if marker in w["title"]
                and w["pid"] not in prior
                and w["process"].lower() == executable.name.lower()
            ]
            if len(ready) != 1:
                pytest.skip("Unable to isolate the VS Code workbench")
            owned = ready[0]
        hwnd, pid = owned["hwnd"], owned["pid"]
        # Activation is asynchronous during startup. Never steal focus or retry
        # activation on a different HWND. Wait for the owned document only.
        engine.activate_window(hwnd)
        for _ in range(40):
            current = engine.get_foreground_info()
            if current.get("hwnd") == hwnd and current.get("pid") == pid:
                break
            await asyncio.sleep(0.2)
        else:
            pytest.skip("Windows refused foreground activation")
        await asyncio.sleep(1)
        target = dict(
            expected_hwnd=hwnd,
            expected_pid=pid,
            expected_process=executable.name,
            expected_title_substr=marker,
        )
        ok = False
        for _ in range(50):
            ok, _, fg = engine.verify_target(**target)
            if ok and fg.get("control_type") in (50004, 50030):
                if application != "vscode" or fg.get("local_code_editor"):
                    break
            if fg.get("hwnd") != hwnd:
                pytest.skip(f"{application} no longer owns foreground. No input sent")
            await asyncio.sleep(0.2)
        else:
            details = engine.get_focused_element()
            name = str(details.get("name", "")).casefold()
            pytest.skip(
                f"Could not verify {application} focused editor. No input sent. "
                f"Target verified={ok}, UIA type={details.get('control_type')}, "
                f"document marker={marker in name}, editor label={'editor' in name}"
            )
        if application == "chrome":
            # The local test page owns a single accessible text input.
            focused = engine.get_focused_element()
            if focused.get("automation_id") != "target":
                pytest.skip("Cannot distinguish the test textarea from browser UI")
        assert not engine.verify_target(expected_pid=0xFFFFFFFF)[0]
        scheduler = TypingScheduler(engine)

        async def stream() -> AsyncIterator[str]:
            yield text[:3]
            async with asyncio.timeout(5):
                while scheduler.status["chars_typed"] < 1:
                    if scheduler.status["state"] == "error":
                        raise RuntimeError("Native input failed")
                    await asyncio.sleep(0.01)
            yield text[3:]

        if application == "chrome" and os.getenv("JARVIS_DESKTOP_API_ACCEPTANCE") == "1":
            await asyncio.to_thread(_approved_chrome_turn, tmp_path, marker, target, text)
        else:
            result = await asyncio.wait_for(
                scheduler.type_stream(
                    stream(),
                    config=TypingConfig(profile="turbo", wpm=480, expected_focus_id=fg["focus_id"]),
                    **target,
                ),
                20,
            )
            assert result["state"] == "completed", result["error"]
            assert result["chars_typed"] == len(text)
        if application != "chrome":
            ok, _, current = engine.verify_target(**target)
            assert ok and current["focus_id"] == fg["focus_id"]
            assert engine.send_hotkey(["ctrl", "s"])
        for _ in range(40):
            await asyncio.sleep(0.1)
            if application == "chrome":
                if any(
                    w["hwnd"] == hwnd and marker + "-verified" in w["title"]
                    for w in engine.enumerate_windows()
                ):
                    if extended:
                        await _exercise_chrome_safety(
                            scheduler, marker, target, fg["focus_id"], monkeypatch, tmp_path
                        )
                    return
            elif document.read_text(encoding="utf-8-sig") == text:
                if notepad_api is not None:
                    await _approved_notepad_stream(
                        notepad_api, target, fg["focus_id"], document, text
                    )
                return
        if application == "chrome":
            title = engine.get_foreground_info().get("title", "")
            if title.startswith(marker + "-prefix"):
                pytest.fail("Chrome received only a prefix of the sample")
            if title.startswith(marker + "-mismatch"):
                pytest.fail("Chrome received a different sample")
        pytest.fail("Exact application readback did not match the test document")
    finally:
        if owned and any(
            w["hwnd"] == owned["hwnd"] and w["pid"] == owned["pid"] and marker in w["title"]
            for w in engine.enumerate_windows()
        ):
            engine.close_window(owned["hwnd"])
        if proc.poll() is None:
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                # Never kill a host process that might now contain other documents.
                pass


def test_desktop_tools_registry_and_native_cursor_exports():
    from jarvis.automation.desktop.tools import get_desktop_tools

    names = {t.metadata.name for t in get_desktop_tools()}
    expected = {
        "desktop_mouse_move",
        "desktop_mouse_click",
        "desktop_mouse_drag",
        "desktop_drag_drop",
        "desktop_get_cursor",
        "desktop_scroll",
        "desktop_keyboard_type",
        "desktop_type_stream",
        "desktop_typing_control",
        "desktop_keyboard_hotkey",
        "desktop_window_manager",
        "desktop_uia_inspect",
        "desktop_uia_click",
        "desktop_read_clipboard",
        "desktop_screen_capture",
    }
    assert expected.issubset(names)

    if sys.platform == "win32" and native_desktop_engine.is_available:
        pos = native_desktop_engine.get_cursor_pos()
        assert "x" in pos and "y" in pos
        assert isinstance(pos["x"], int) and isinstance(pos["y"], int)
        # Verify merged DLL symbols are bound on the loaded handle
        dll = native_desktop_engine._dll
        assert dll is not None
        for sym in (
            "jarvis_capture_monitor",
            "jarvis_mouse_button",
            "jarvis_get_cursor_pos",
            "jarvis_send_mouse_move_smooth",
            "jarvis_send_mouse_drag",
            "jarvis_click_uia_element",
            "jarvis_get_clipboard_text",
        ):
            assert hasattr(dll, sym), f"Missing C++ export {sym}"
        # Verify emergency stop cleanly refuses drag & UIA click
        if native_desktop_engine.is_emergency_stopped:
            pytest.skip("Operator stop already active")
        native_desktop_engine.emergency_stop()
        try:
            assert native_desktop_engine.drag_mouse(20, 20, start_x=10, start_y=10) is False
            assert native_desktop_engine.click_uia_element("File") is False
            assert native_desktop_engine.move_mouse_smooth(10, 10) is False
        finally:
            native_desktop_engine.reset_emergency_stop()
