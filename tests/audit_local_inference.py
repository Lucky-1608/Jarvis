"""Live local model checks. No remote inference, microphone, camera or speaker access."""

import asyncio
import base64
import json
import os
import secrets
import socket
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

from audit_acceptance import ROOT, running
from websockets.sync.client import connect


def check_chat(api, key: str, area: Path) -> None:
    address = str(api.base_url).replace("http://", "ws://").rstrip("/") + "/api/chat/stream"
    with connect(address, additional_headers={"X-API-Key": key}, proxy=None) as ws:
        t = time.monotonic()
        ws.send(json.dumps({"message": "Explain why the sky is blue in two short sentences."}))
        pieces = []
        for _ in range(2200):
            data = json.loads(ws.recv(timeout=90))
            assert "error" not in data, data
            if data.get("chunk"):
                if not pieces:
                    print("first_delta_ms", int(1000 * (time.monotonic() - t)), flush=True)
                pieces.append(data["chunk"])
            if data.get("done"):
                break
        print(
            "chat",
            len(pieces),
            data.get("provider"),
            data.get("model"),
            ascii("".join(pieces)[:110]),
            flush=True,
        )
        assert len(pieces) > 1 and data["done"]
        assert data["model"] == Path(os.environ["OPENVINO_LLM_PATH"]).name
        assert data["provider"] == "openvino_local"
    print("stream_ms", int(1000 * (time.monotonic() - t)), flush=True)


def check_browser(api, key: str, area: Path) -> None:
    from playwright.sync_api import sync_playwright

    base = str(api.base_url).rstrip("/")
    frames = []
    sent = []
    with sync_playwright() as play:
        browser = play.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1360, "height": 820})
        page.set_default_timeout(60000)
        page.add_init_script(f"localStorage.setItem('JARVIS_BACKEND_URL', {json.dumps(base)})")

        def socket_open(ws):
            if urlsplit(ws.url).path == "/api/chat/stream":
                ws.on("framesent", lambda _: sent.append("stream"))
                ws.on("framereceived", lambda frame: frames.append(json.loads(frame)))

        page.on("websocket", socket_open)
        page.on(
            "request",
            lambda req: (
                sent.append("post")
                if req.method == "POST" and urlsplit(req.url).path == "/api/chat"
                else None
            ),
        )
        page.goto(base, wait_until="domcontentloaded")
        page.get_by_role("tab", name="API key").click()
        page.locator("#jarvis-apikey").fill(key)
        page.get_by_role("button", name="Connect with API key").click()
        page.locator("[data-core-mode=command]").first.wait_for()
        page.evaluate("location.hash='/chat'")
        editor = page.get_by_label("Message Jarvis", exact=True)
        model = Path(os.environ["OPENVINO_LLM_PATH"]).name
        page.get_by_label("Select model", exact=True).select_option(
            label=f"openvino_local · {model} (text only)", timeout=8000
        )
        editor.fill("What is Python? Answer in two sentences.")
        editor.press("Enter")
        page.get_by_text("openvino_local", exact=True).first.wait_for()
        model = Path(os.environ["OPENVINO_LLM_PATH"]).name
        page.get_by_text(model, exact=True).and_(page.locator("span")).first.wait_for(timeout=8000)
        # The provider badge appears on the first delta, before the terminal frame.
        page.get_by_role("button", name="Stop", exact=True).wait_for(state="hidden")
        assert frames and frames[-1].get("done") and frames[-1]["model"] == model
        assert frames[-1]["provider"] == "openvino_local"
        assert sum(bool(f.get("chunk")) for f in frames) > 1
        page.screenshot(path=area / "chat.png")
        frames.clear()
        editor.fill("Write a long essay on Python iterators with 15 examples.")
        editor.press("Enter")
        for _ in range(300):
            page.wait_for_timeout(50)
            if any(f.get("chunk") for f in frames):
                break
        assert frames and not any(f.get("done") for f in frames)
        page.get_by_role("button", name="Stop", exact=True).click()
        page.wait_for_timeout(1600)
        assert not page.get_by_role("button", name="Stop", exact=True).count()
        assert sent == ["stream", "stream"], sent
        assert not any(f.get("done") for f in frames)
        print("Chrome identity, live streaming and stop without HTTP replay passed", flush=True)
        page.get_by_label("Select specialist agent", exact=True).select_option("Finance Agent")
        assert page.get_by_label("Select model", exact=True).input_value() == "auto"
        editor.fill("Total expenses 1.25 and 7.50")
        editor.press("Enter")
        page.get_by_text("Total = 8.75", exact=True).first.wait_for(timeout=12000)
        print("Chrome direct model and finance selector passed", flush=True)
        # Observe actual frequency reads without substituting any audio or values.
        page.evaluate("""() => {
            window.__readings = []
            const get = AnalyserNode.prototype.getByteFrequencyData
            AnalyserNode.prototype.getByteFrequencyData = function (bins) {
              get.call(this, bins)
              window.__readings.push(Math.max(...bins))
            }
        }""")
        page.evaluate("location.hash='/voice'")
        page.get_by_text("STT: openvino", exact=False).wait_for(timeout=10000)
        assert page.get_by_label("Output voice").is_disabled()
        page.get_by_placeholder("Type text to synthesize", exact=False).fill(
            "Testing local speech synthesis. Listen to the sound of this voice. "
            "Testing cancellation. This sentence will stop before it reaches the end."
        )
        page.get_by_role("button", name="Speak Text", exact=True).click()
        page.wait_for_function("window.__readings.some(x => x > 0)", timeout=25000)
        page.locator("[data-core-mode=voice][data-core-state=speaking]").wait_for(timeout=5000)
        page.screenshot(path=area / "speaking.png")
        page.get_by_role("button", name="Barge-In / Stop").click()
        page.locator("[data-core-mode=voice][data-core-state=idle]").wait_for(timeout=5000)
        page.wait_for_timeout(200)
        count = page.evaluate("window.__readings.length")
        page.wait_for_timeout(500)
        assert page.evaluate("window.__readings.length") == count
        print("speech playback, measured audio frames and stop", count, flush=True)

        # Exercise the actual offline wake path without accessing the microphone.
        before = len(sent)
        question = api.post(
            "/api/voice/speak", json={"text": "Hey Jarvis. What is the capital of France?"}
        )
        clip = base64.b64decode(question.raise_for_status().json()["audio_base64"], validate=True)
        note = area / "wake.wav"
        note.write_bytes(clip)
        picker = page.get_by_label("Choose voice note")
        draft = page.get_by_label("Review voice command")
        picker.set_input_files(note)
        draft.wait_for(timeout=45000)
        assert "france" in draft.input_value().lower() and len(sent) == before
        page.get_by_role("button", name="Discard note").click()
        assert not draft.count() and len(sent) == before
        picker.set_input_files(note)
        draft.wait_for(timeout=45000)
        assert "france" in draft.input_value().lower() and len(sent) == before
        page.screenshot(path=area / "review.png")
        page.evaluate("window.__readings = []")
        with page.expect_response(
            lambda r: urlsplit(r.url).path == "/api/chat", timeout=60000
        ) as received:
            page.get_by_role("button", name="Send command").click()
        answer = received.value.json()
        assert answer["provider"] == "openvino_local" and "paris" in answer["content"].lower()
        page.wait_for_function("window.__readings.some(x => x > 0)", timeout=25000)
        assert sent[before:] == ["post"]
        page.locator("[data-core-mode=voice][data-core-state=idle]").wait_for(timeout=20000)
        print("Chrome WAV wake, discard, explicit send, local answer and audio passed", flush=True)

        from PIL import Image

        page.evaluate("location.hash='/vision'")
        first = area / "first.png"
        second = area / "second.png"
        Image.new("RGB", (320, 320), "black").save(first)
        Image.new("RGB", (320, 320), "white").save(second)
        for faces in (False, True):
            page.get_by_label("First image").set_input_files(first)
            page.get_by_label("Second image").set_input_files(second)
            button = page.get_by_role("button", name="Compare faces locally")
            assert button.is_disabled()
            if faces:
                page.get_by_label("I have consent").check()
                button.click()
                page.get_by_text("Provide exactly one clearly visible face", exact=False).wait_for(
                    timeout=10000
                )
                assert button.is_disabled()
            else:
                page.get_by_role("button", name="Compare Scenes").click()
                page.get_by_text("100.0% mean pixel difference", exact=False).wait_for(timeout=8000)
        print("scene comparison and real YuNet rejection of blank frames passed", flush=True)
        browser.close()


def check_speech(api, key: str, area: Path) -> None:
    start = time.monotonic()
    response = api.post(
        "/api/voice/speak", json={"text": "Hey Jarvis. What is the capital of France?"}
    )
    clip = response.raise_for_status().json()
    assert clip["backend"] == "pyttsx3" and not clip["text_sent_to_cloud"]
    data = base64.b64decode(clip["audio_base64"], validate=True)
    assert data.startswith(b"RIFF")
    (area / "question.wav").write_bytes(data)
    result = api.post("/api/voice/transcribe", files={"file": ("speech.wav", data, "audio/wav")})
    info = result.raise_for_status().json()
    print(
        "speech",
        info["backend"],
        ascii(info["text"]),
        int(1000 * (time.monotonic() - start)),
        flush=True,
    )
    assert info["backend"] == "openvino" and not info["audio_sent_to_cloud"]
    assert "france" in info["text"].lower()
    address = str(api.base_url).replace("http://", "ws://").rstrip("/") + "/api/voice/stream"
    with connect(address, additional_headers={"X-API-Key": key}, proxy=None) as ws:
        ws.send(data)
        interim = json.loads(ws.recv(timeout=45))
        assert "france" in interim["text"].lower() and interim["interim"]
        assert interim["backend"] == "openvino" and not interim["audio_sent_to_cloud"]

    from jarvis.config.settings import get_settings
    from jarvis.voice.audio import _audio_activity
    from jarvis.voice.intel_speech import decode_clip
    from jarvis.voice.offline import OfflineSpeechEngine
    from jarvis.voice.wake_word import WakeWordDetector

    os.environ["STT_PROVIDER"] = "openvino"
    get_settings.cache_clear()
    detector = WakeWordDetector()
    utterances: list[str] = []
    detector.on_wake(utterances.append)
    pcm = (decode_clip(data) * 32767).astype("<i2").tobytes()
    assert asyncio.run(detector.listen_once(pcm))
    assert not detector.is_active and len(utterances) == 1
    assert "france" in utterances[0]
    command = utterances[0].split("jarvis", 1)[1].strip(" ,.!")
    reply = (
        api.post("/api/chat", json={"message": command, "channel": "voice"})
        .raise_for_status()
        .json()
    )
    print("voice reply", reply["provider"], ascii(reply["content"][:65]), flush=True)
    assert reply["provider"] == "openvino_local" and "paris" in reply["content"].lower()
    audio = api.post("/api/voice/speak", json={"text": reply["content"]}).raise_for_status().json()
    assert audio["backend"] == "pyttsx3" and not audio["text_sent_to_cloud"]
    wav = base64.b64decode(audio["audio_base64"], validate=True)
    (area / "reply.wav").write_bytes(wav)
    metrics = _audio_activity(decode_clip(wav), 16000)
    print("local wake, question, answer and synthesis", metrics, flush=True)
    assert metrics["peak"] > metrics["rms"] > 0
    if os.environ.get("FASTER_WHISPER_PATH"):
        other = asyncio.run(OfflineSpeechEngine().transcribe_bytes(data, language="en"))
        print("faster whisper", ascii(other[:100]), flush=True)
        assert "france" in other.lower()


def check_selection(api) -> None:
    model = Path(os.environ["OPENVINO_LLM_PATH"]).name
    req = {"provider": "openvino_local", "message": "Name a primary color."}
    assert api.post("/api/chat", json=dict(req, model="unknown")).status_code == 422
    selected = api.post("/api/chat", json=dict(req, model=model)).raise_for_status().json()
    assert selected["model"] == model and selected["provider"] == req["provider"]
    assert selected["content"]
    for role, goal, expected in (
        ("Finance", "Total the provided expense amounts 12 and 15, no advice.", "Total = 27"),
        ("Analytics", "Summarize the change in daily downloads from 100 to 125.", "Change = 25"),
        ("Data Science", "Report the median of 1, 4, 90.", "Median = 4.0"),
    ):
        result = api.post("/api/agents/spawn", json={"name": role + " Agent", "task": goal})
        report = result.raise_for_status().json()
        print(role, report["success"], ascii(report["result"][:75]), flush=True)
        assert report["provider"] == "deterministic" and report["result"] == expected
        assert report["success"]
        step = report["plan"]["steps"][0]
        assert step["agent_id"] == role + " Agent"
        assert step["result"]["tool_calls"][0]["evidence"]


def check_collaboration(api, area: Path) -> None:
    result = api.post(
        "/api/plans/collaborate",
        json={
            "goal": "Implement add(a, b) to return the sum of two numbers. Python code only.",
            "arithmetic_tests": "assert add(2,3) == 5\nassert add(5,-2) == 3",
            "specialist": "Coding Agent",
            "max_review_turns": 1,
        },
        timeout=180,
    )
    print("collaboration_http", result.status_code, flush=True)
    plan = result.raise_for_status().json()["plan"]
    (area / "collaboration.json").write_text(json.dumps(plan), "utf8")
    print(
        "collaboration",
        plan["status"],
        [(s["agent_id"], s["status"], s["error"]) for s in plan["steps"]],
        flush=True,
    )
    assert len(plan["steps"]) == 2 and plan["steps"][1]["depends_on"] == [0]
    assert all(s["result"] for s in plan["steps"])
    assert plan["status"] == "completed"
    from jarvis.engineering.arithmetic import verify_answer

    verify_answer(
        plan["steps"][0]["result"]["content"], "assert add(-3, 5) == 2\nassert add(11, 9) == 20"
    )
    trace = api.get(f"/api/plans/{plan['id']}/trace").raise_for_status().json()
    assert {s["result"]["artifact_id"] for s in plan["steps"]} <= {
        artifact["id"] for artifact in trace["artifacts"]
    }
    assert any(e["type"] == "verification.completed" for e in trace["events"])


async def check_router() -> None:
    from jarvis.providers.base import Message
    from jarvis.router.ai_router import AIRouter

    with socket.socket() as offline:
        offline.bind(("127.0.0.1", 0))
        os.environ.update(
            OPENAI_COMPAT_BASE_URL=f"http://127.0.0.1:{offline.getsockname()[1]}/v1",
            OPENAI_COMPAT_MODEL="unavailable",
            OPENAI_COMPAT_MAX_RETRIES="1",
            AI_PRIMARY_PROVIDER="openai_compat",
            AI_FALLBACK_PROVIDERS="openvino_local",
            PROVIDER_RPM_LIMITS="openvino_local=2",
        )
        from jarvis.config.settings import get_settings

        get_settings.cache_clear()
        router = AIRouter()
        messages = [Message("user", "Explain gravity in three sentences.")]
        result = await router.chat(messages, temperature=0, max_tokens=45)
        print("fallback", result.model, result.usage, flush=True)
        assert (
            result.provider == "openvino_local"
            and result.content
            and result.usage["total_tokens"] > 0
        )
        assert router._error_counts["openai_compat"] == 1
        cancel = asyncio.Event()
        frames = []
        async for item in router.chat_stream(messages, cancel=cancel, max_tokens=120):
            frames.append(item)
            if item.content:
                cancel.set()
        assert [item.type for item in frames] == ["text", "cancelled"]
        assert not router.get_provider("openvino_local").busy
        assert router._request_counts["openvino_local"] == 2
        try:
            await router.chat(messages, provider="openvino_local", max_tokens=12)
        except ConnectionError:
            pass
        else:
            raise AssertionError("The third call exceeded the configured 2 RPM")
        assert router._request_counts["openvino_local"] == 2
        print("fallback, cancellation after first delta, no replay and RPM cap passed", flush=True)

        os.environ.update(
            AI_PRIMARY_PROVIDER="openvino_local",
            AI_FALLBACK_PROVIDERS="openai_compat",
            PROVIDER_RPM_LIMITS="openvino_local=40",
        )
        get_settings.cache_clear()
        timeout_router = AIRouter()
        local = timeout_router.primary
        await timeout_router.chat(messages, max_tokens=5, temperature=0)
        local.timeout_seconds = 3
        partial = []
        try:
            async for chunk in timeout_router.chat_stream(
                [Message("user", "Give 50 detailed Python programming exercises.")],
                max_tokens=700,
                temperature=0,
            ):
                partial.append(chunk)
                if chunk.content:
                    # A slow reader puts backpressure on the actual 16-entry generation queue.
                    await asyncio.sleep(3.1)
        except TimeoutError:
            pass
        else:
            raise AssertionError("Missing generation timeout")
        assert len(partial) == 1 and partial[0].content
        assert timeout_router._request_counts.get("openai_compat", 0) == 0
        assert not local.busy
        print("partial stream hit deadline, worker stopped without fallback replay", flush=True)


def main() -> None:
    sys.path.insert(0, str(ROOT))
    if (ROOT / ".env").exists():
        raise RuntimeError("Use an isolated checkout without .env")
    area = ROOT / "build" / ("inference-" + secrets.token_hex(4))
    area.mkdir(parents=True)
    (area / "files").mkdir()
    os.environ["JARVIS_DATABASE_URL"] = f"sqlite+aiosqlite:///{area.as_posix()}/checks.db"
    print(area.name, flush=True)
    key = secrets.token_urlsafe(32)
    failures = []
    selected = set(sys.argv[1:] or ["chat", "speech", "collaboration", "router"])
    if selected - {"router", "browser", "speech", "chat", "collaboration", "selection"}:
        raise ValueError("Unknown test selection")
    if selected - {"router"}:
        with running(area, key, local_models=True) as (api, process):
            for name, run in (
                ("chat", lambda: check_chat(api, key, area)),
                ("selection", lambda: check_selection(api)),
                ("browser", lambda: check_browser(api, key, area)),
                ("speech", lambda: check_speech(api, key, area)),
                ("collaboration", lambda: check_collaboration(api, area)),
            ):
                if name in selected:
                    try:
                        run()
                    except Exception as exc:
                        import traceback

                        line = traceback.extract_tb(exc.__traceback__)[-1].lineno
                        print(name, type(exc).__name__, line, str(exc)[:180], flush=True)
                        failures.append(name)
            print("active_MiB", round(process.memory_info().rss / 2**20), flush=True)
    if "router" in selected:
        asyncio.run(check_router())
    assert not failures, failures


if __name__ == "__main__":
    main()
