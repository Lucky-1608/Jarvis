"""Optional Windows acoustic test. No microphone bytes or transcripts saved by this test."""

from __future__ import annotations

import base64
import io
import json
import os
import secrets
import sys
import time
import wave
from typing import Any
from urllib.parse import urlsplit

from audit_acceptance import ROOT, running


def output_index(name: str, devices: list[dict[str, Any]], hosts: list[dict[str, Any]]) -> int:
    """Require a unique physical WASAPI sink. Never use an OS default alias."""
    matches = [
        i
        for i, device in enumerate(devices)
        if device["max_output_channels"] > 0
        and hosts[device["hostapi"]]["name"] == "Windows WASAPI"
        and name.casefold() in device["name"].casefold()
    ]
    if not name.strip() or len(matches) != 1:
        raise RuntimeError("Expected one matching Windows playback device")
    return matches[0]


def main() -> None:
    name = os.environ.get("JARVIS_AUDIO_DEVICE", "").strip()
    mic = os.environ.get("JARVIS_AUDIO_INPUT", "").strip() or name
    preflight = sys.argv[1:] == ["--preflight"]
    spoken = sys.argv[1:] == ["--speak-live"]
    fixture = sys.argv[1:] == ["--wav-regression"]
    if (
        sys.platform != "win32"
        or (not name and not fixture)
        or os.environ.get("JARVIS_AUDIO_ACCEPTANCE") != "1"
        or not (preflight or spoken or fixture or sys.argv[1:] == ["--play-aloud"])
    ):
        raise SystemExit("No audio started. Requires explicit microphone and speaker acceptance.")
    if (ROOT / ".env").exists():
        raise SystemExit("Use the isolated checkout without .env")
    import sounddevice as sd
    from playwright.sync_api import sync_playwright

    index = (
        None if fixture else output_index(name, list(sd.query_devices()), list(sd.query_hostapis()))
    )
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
        args = []
        if fixture:
            # Browser regression only. This clip cannot certify physical audio.
            path = area / "generated.wav"
            with wave.open(io.BytesIO(sample), "rb") as wav, wave.open(str(path), "wb") as out:
                out.setparams(wav.getparams())
                out.writeframes(bytes(wav.getframerate()))
                out.writeframes(wav.readframes(wav.getnframes()))
                out.writeframes(bytes(14 * wav.getframerate()))
            args = [
                "--use-fake-device-for-media-stream",
                f"--use-file-for-fake-audio-capture={path}%noloop",
                "--mute-audio",
            ]
            print("Generated WAV regression only, no physical audio", flush=True)
        browser = play.chromium.launch(
            channel="chrome",
            args=args,
            headless=not spoken,
            ignore_default_args=[] if preflight else ["--mute-audio"],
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
            page.add_init_script("""{
              window.__mesh = {listening:0, speaking:0}
              const names = new WeakMap()
              const gl = WebGL2RenderingContext.prototype
              const locate = gl.getUniformLocation
              const scalar = gl.uniform1f
              gl.getUniformLocation = function(program, name) {
                const id = locate.call(this, program, name)
                if (id && name === 'uAmplitude') names.set(id, name)
                return id
              }
              gl.uniform1f = function(loc, value) {
                scalar.call(this, loc, value)
                if (!names.has(loc) || value <= 0) return
                const core = this.canvas.closest('[data-core-mode=voice]')
                const state = core?.dataset.coreState
                if (state in window.__mesh) window.__mesh[state]++
              }
            }""")
            page.goto(origin, wait_until="domcontentloaded")
            page.get_by_role("tab", name="API key").click()
            page.locator("#jarvis-apikey").fill(key)
            page.get_by_role("button", name="Connect with API key").click()
            page.locator("[data-core-mode=command]").first.wait_for()
            page.evaluate("location.hash='/voice'")
            page.get_by_text("STT: openvino", exact=False).wait_for()
            routes = (
                ["", ""]
                if fixture
                else page.evaluate(
                    """async names => {
              const all = await navigator.mediaDevices.enumerateDevices()
              return ['audioinput','audiooutput'].map(kind => {
                const devices = all.filter(d => d.kind === kind &&
                  !['', 'default', 'communications'].includes(d.deviceId) &&
                  d.label.toLowerCase().includes(names[kind].toLowerCase()))
                if (devices.length !== 1) throw Error('Ambiguous or missing ' + kind)
                return devices[0].deviceId
              })
            }""",
                    {"audioinput": mic, "audiooutput": name},
                )
            )
            if not fixture:
                for kind, route in zip(("input", "output"), routes, strict=True):
                    page.get_by_label(f"Audio {kind} device").select_option(route)
                assert page.evaluate("sessionStorage.getItem('JARVIS_VOICE_SINK')") == routes[1]
            page.evaluate("""() => {
              window.__activity = {frames: 0, audible: 0, tracks: [], sinks: new Set(), peak: 0}
              const sample = AnalyserNode.prototype.getByteTimeDomainData
              AnalyserNode.prototype.getByteTimeDomainData = function(data) {
                sample.call(this, data)
                for (const b of data)
                  window.__activity.peak = Math.max(window.__activity.peak, Math.abs(b - 128))
              }
              const read = AnalyserNode.prototype.getByteFrequencyData
              AnalyserNode.prototype.getByteFrequencyData = function(data){
                read.call(this, data)
                window.__activity.frames++
                window.__activity.sinks.add(this.context.sinkId)
                if (data.some(x => x>0)) window.__activity.audible++
              }
              const open = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices)
              navigator.mediaDevices.getUserMedia = async function(...args){
                const stream=await open(...args)
                window.__activity.tracks.push(...stream.getAudioTracks())
                window.__activity.start = performance.now()
                return stream
              }
              const start = MediaRecorder.prototype.start
              MediaRecorder.prototype.start = function(...args) {
                this.addEventListener('stop', () => {
                  const tracks = this.stream.getTracks()
                  window.__activity.released = tracks.every(t => t.readyState === 'ended')
                }, {once:true})
                return start.apply(this, args)
              }
            }""")
            core = page.locator("[data-core-mode=voice]").first
            core.locator("canvas").first.wait_for()
            print("Voice renderer", core.get_attribute("data-core-renderer"), flush=True)
            if preflight:
                page.get_by_label("Audio output device").scroll_into_view_if_needed()
                page.screenshot(path=area / "routing.png")
                page.get_by_role("button", name="Preview", exact=True).click()
                page.wait_for_function("window.__activity.audible>0")
                page.wait_for_function("window.__mesh.speaking > 0", timeout=4000)
                assert page.evaluate("Array.from(window.__activity.sinks)") == [routes[1]]
                assert page.evaluate("window.__activity.tracks.length") == 0
                page.get_by_role("button", name="Barge-In / Stop").click()
                page.locator("[data-core-mode=voice][data-core-state=idle]").wait_for()
                page.evaluate("sessionStorage.setItem('JARVIS_VOICE_SINK','missing-device')")
                page.reload()
                page.get_by_text("Speech paused.", exact=False).wait_for()
                assert page.get_by_role("button", name="Preview", exact=True).is_disabled()
                print("Muted route, interruption and unavailable output refusal passed", flush=True)
                return
            record = page.get_by_role("button", name="Record wake phrase")
            record.scroll_into_view_if_needed()
            if spoken:
                record.evaluate("button => button.scrollIntoView({block:'center'})")
                record.evaluate("""button => {
                  button.style.outline='3px solid #38d2f4'
                  document.querySelector('[aria-label="Start speaking"]').disabled=true
                }""")
                # The operator starts the real control. The cue changes only
                # after the selected capture track is live.
                page.evaluate(
                    """question => {
                  const cue = document.createElement('div')
                  cue.id = 'audit-cue'
                  cue.style.cssText = 'position:fixed;top:8px;left:5%;width:90%;z-index:99999;' +
                    'background:#142636;color:white;text-align:center;padding:16px;' +
                    'font:600 21px Segoe UI;border-radius:10px;pointer-events:none'
                  cue.textContent = 'Click “Record wake phrase” below. Wait for green.'
                  document.body.append(cue)
                  const timer = setInterval(() => {
                    const track = window.__activity.tracks[0]
                    if (!track) return
                    if (track.readyState === 'ended') {
                      cue.textContent = 'Microphone off. Checking the phrase locally…'
                      cue.style.background = '#142636'
                      clearInterval(timer)
                    } else if (window.__activity.frames > 1) {
                      cue.textContent = 'Say now — ' + question
                      cue.style.background = '#006641'
                    }
                  }, 50)
                }""",
                    question,
                )
                page.bring_to_front()
                page.wait_for_function("window.__activity.tracks.length === 1", timeout=90000)
            else:
                record.click()
            page.locator("[data-core-mode=voice][data-core-state=listening]").wait_for(timeout=6000)
            page.wait_for_function("window.__activity.frames > 1", timeout=3000)
            if not fixture:
                assert (
                    page.evaluate("window.__activity.tracks[0].getSettings().deviceId") == routes[0]
                )
            assert page.get_by_role("button", name="Cancel wake recording").count() == 1
            if not spoken and not fixture:
                assert index is not None
                with wave.open(io.BytesIO(sample), "rb") as wav:
                    assert wav.getsampwidth() == 2 and wav.getnchannels() == 1
                    with sd.RawOutputStream(
                        device=index,
                        samplerate=wav.getframerate(),
                        channels=1,
                        dtype="int16",
                        extra_settings=sd.WasapiSettings(auto_convert=True),
                    ) as out:
                        assert not out.write(wav.readframes(wav.getnframes()))
            try:
                page.wait_for_function(
                    "window.__activity.tracks.length===1 && "
                    "window.__activity.tracks[0].readyState==='ended'",
                    polling=100,
                    timeout=9500,
                )
            finally:
                print(
                    "Capture tracks",
                    page.evaluate("window.__activity.tracks.map(t=>t.readyState)"),
                    "wake requests",
                    posts.count("/api/voice/wake"),
                    flush=True,
                )
            stopped_at = time.monotonic()
            elapsed = page.evaluate("performance.now()-window.__activity.start")
            print("Capture observation ms", round(elapsed), flush=True)
            print("Absolute mic peak /128", page.evaluate("window.__activity.peak"), flush=True)
            frames = page.evaluate("window.__activity.audible")
            print(
                "Capture ended, nonzero analyser frames",
                frames,
                "WebGL writes",
                page.evaluate("window.__mesh"),
                flush=True,
            )
            assert frames > 0
            assert "/api/voice/stream" not in sockets and "/api/voice/transcribe" not in posts
            draft = page.get_by_label("Review voice command")
            page.wait_for_function(
                """() =>
              document.querySelector('[aria-label="Review voice command"]') ||
              document.querySelector('[role="alert"]')""",
                timeout=35000,
            )
            if not draft.count():
                if spoken:
                    page.evaluate("""() => {
                      document.getElementById('audit-cue').textContent =
                        'Mic off. Wake phrase missed. No command sent.'
                    }""")
                    page.wait_for_timeout(1600)
                raise RuntimeError(
                    f"No wake draft. Local wake requests {posts.count('/api/voice/wake')}, "
                    f"miss {page.get_by_text('No wake phrase detected.', exact=False).count()}"
                )
            assert posts.count("/api/voice/wake") == 1 and "/api/chat" not in posts
            assert page.evaluate("window.__activity.released") is True
            # Never send ambient speech or an unexpected recognition result.
            valid = page.evaluate("""() => {
              const draft = document.querySelector('[aria-label="Review voice command"]')
              const text = draft.value.toLowerCase().replace(/[^a-z ]/g, '').trim()
              return text==='what is the capital of france'
                && /^[a-z ,.?!]+$/i.test(draft.value)
            }""")
            if not valid:
                raise RuntimeError("Fixed challenge did not match. No command sent.")
            page.evaluate("window.__activity.audible=0; window.__activity.sinks.clear()")
            with page.expect_response(
                lambda r: urlsplit(r.url).path == "/api/chat", timeout=60000
            ) as response:
                page.get_by_role("button", name="Send command").click()
            reply = response.value.json()
            assert reply["provider"] == "openvino_local" and "paris" in reply["content"].lower()
            page.locator("[data-core-mode=voice][data-core-state=speaking]").wait_for()
            page.wait_for_function("window.__activity.audible>0")
            assert page.evaluate("Array.from(window.__activity.sinks)") == [routes[1]]
            page.wait_for_function("window.__mesh.speaking > 0", timeout=4000)
            print(
                "Mic release to playback ms",
                round((time.monotonic() - stopped_at) * 1000),
                flush=True,
            )
            page.wait_for_timeout(500)
            page.get_by_role("button", name="Barge-In / Stop").click()
            page.locator("[data-core-mode=voice][data-core-state=idle]").wait_for()
            mesh = page.evaluate("window.__mesh")
            print("Nonzero WebGL amplitude writes", mesh, flush=True)
            assert mesh["listening"] > 0
            count = page.evaluate("window.__activity.frames")
            page.wait_for_timeout(500)
            assert count == page.evaluate("window.__activity.frames")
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
