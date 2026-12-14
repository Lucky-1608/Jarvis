"""Optional Windows acoustic test. No microphone bytes or transcripts saved by this test."""

from __future__ import annotations

import base64
import json
import os
import secrets
import sys
from urllib.parse import urlsplit

from audit_acceptance import ROOT, running


def main() -> None:
    if (
        sys.platform != "win32"
        or os.environ.get("JARVIS_AUDIO_ACCEPTANCE") != "1"
        or sys.argv[1:] != ["--play-aloud"]
    ):
        raise SystemExit("No audio started. Requires explicit microphone and speaker acceptance.")
    if (ROOT / ".env").exists():
        raise SystemExit("Use the isolated checkout without .env")
    import winsound

    from playwright.sync_api import sync_playwright

    area = ROOT / "build" / ("acoustic-" + secrets.token_hex(4))
    (area / "files").mkdir(parents=True)
    print(area.name, flush=True)
    key = secrets.token_urlsafe(32)
    with running(area, key, local_models=True) as (api, _), sync_playwright() as play:
        origin = str(api.base_url).rstrip("/")
        question = "Hey Jarvis. What is the capital of France?"
        speech = api.post("/api/voice/speak", json={"text": question}).raise_for_status().json()
        assert speech["backend"] == "pyttsx3" and not speech["text_sent_to_cloud"]
        sample = base64.b64decode(speech["audio_base64"], validate=True)
        browser = play.chromium.launch(
            channel="chrome", headless=True, ignore_default_args=["--mute-audio"]
        )
        try:
            ctx = browser.new_context(viewport={"width": 1360, "height": 920})
            ctx.grant_permissions(["microphone"], origin=origin)
            page = ctx.new_page()
            page.set_default_timeout(15000)
            posts = []
            sockets = []
            page.on(
                "request",
                lambda req: posts.append(urlsplit(req.url).path) if req.method == "POST" else None,
            )
            page.on("websocket", lambda ws: sockets.append(urlsplit(ws.url).path))
            page.add_init_script(
                f"localStorage.setItem('JARVIS_BACKEND_URL', {json.dumps(origin)})"
            )
            page.goto(origin, wait_until="domcontentloaded")
            page.get_by_role("tab", name="API key").click()
            page.locator("#jarvis-apikey").fill(key)
            page.get_by_role("button", name="Connect with API key").click()
            page.locator("[data-core-mode=command]").first.wait_for()
            page.evaluate("location.hash='/voice'")
            page.get_by_text("STT: openvino", exact=False).wait_for()
            page.evaluate("""() => {
              window.__activity = {frames: 0, audible: 0, tracks: []}
              const read = AnalyserNode.prototype.getByteFrequencyData
              AnalyserNode.prototype.getByteFrequencyData = function(data){
                read.call(this, data)
                window.__activity.frames++
                if (data.some(x => x>0)) window.__activity.audible++
              }
              const open = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices)
              navigator.mediaDevices.getUserMedia = async function(...args){
                const stream=await open(...args)
                window.__activity.tracks.push(...stream.getAudioTracks())
                return stream
              }
            }""")
            page.get_by_role("button", name="Record wake phrase").click()
            page.locator("[data-core-mode=voice][data-core-state=listening]").wait_for(timeout=6000)
            page.wait_for_function("window.__activity.frames > 1", timeout=3000)
            winsound.PlaySound(sample, winsound.SND_MEMORY)
            page.wait_for_function(
                "window.__activity.tracks.length===1 && "
                "window.__activity.tracks[0].readyState==='ended'",
                timeout=10000,
            )
            frames = page.evaluate("window.__activity.audible")
            print("live microphone ended, nonzero analyser frames", frames, flush=True)
            assert frames > 0
            assert "/api/voice/stream" not in sockets and "/api/voice/transcribe" not in posts
            draft = page.get_by_label("Review voice command")
            draft.wait_for(timeout=35000)
            assert posts.count("/api/voice/wake") == 1 and "/api/chat" not in posts
            # Never send ambient speech or an unexpected recognition result.
            valid = page.evaluate("""() => {
              const draft = document.querySelector('[aria-label="Review voice command"]')
              const text = draft.value.toLowerCase().replace(/[^a-z ]/g, '').trim()
              return text==='what is the capital of france'
                && /^[a-z ,.?!]+$/i.test(draft.value)
            }""")
            if not valid:
                raise RuntimeError("Fixed challenge did not match. No command sent.")
            page.evaluate("window.__activity.audible=0")
            with page.expect_response(
                lambda r: urlsplit(r.url).path == "/api/chat", timeout=60000
            ) as response:
                page.get_by_role("button", name="Send command").click()
            reply = response.value.json()
            assert reply["provider"] == "openvino_local" and "paris" in reply["content"].lower()
            page.locator("[data-core-mode=voice][data-core-state=speaking]").wait_for()
            page.wait_for_function("window.__activity.audible>0")
            page.locator("[data-core-mode=voice][data-core-state=idle]").wait_for()
            assert posts.count("/api/chat") == 1
            print(
                "One wake, verified question and reply, nonzero playback frames",
                page.evaluate("window.__activity.audible"),
                flush=True,
            )
        finally:
            browser.close()


if __name__ == "__main__":
    main()
