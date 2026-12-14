"""Silent loopback handshake, ticket, pairing and disconnect acceptance."""

from __future__ import annotations

import json
import secrets
import sys
from urllib.parse import urlsplit

import httpx
from audit_acceptance import ROOT, running
from websockets.exceptions import ConnectionClosed, InvalidStatus
from websockets.sync.client import ClientConnection, connect


def register(socket: ClientConnection, device: str) -> None:
    socket.send(json.dumps({"type": "register", "device": device}))
    socket.send(json.dumps({"type": "ping"}))
    assert json.loads(socket.recv(timeout=4)) == {"type": "pong"}


def expect_denied(url: str, headers: dict[str, str]) -> None:
    try:
        with connect(url, additional_headers=headers, proxy=None, open_timeout=4):
            raise AssertionError("Unexpected authenticated connection")
    except InvalidStatus as exc:
        assert exc.response.status_code == 403


def stopped(socket: ClientConnection) -> None:
    try:
        socket.recv(timeout=4)
    except ConnectionClosed as exc:
        assert exc.rcvd and exc.rcvd.code == 1008
        return
    raise AssertionError("Expected policy close")


def check_browser(base: str, key: str) -> None:
    """Close a live browser connection once, observing only registration frames."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as play:
        browser = play.chromium.launch(
            channel="chrome", headless=True, args=["--mute-audio", "--deny-permission-prompts"]
        )
        try:
            page = browser.new_page()
            page.set_default_timeout(20000)
            page.add_init_script(f"localStorage.setItem('JARVIS_BACKEND_URL', {json.dumps(base)})")
            # Keep the actual socket and send method. No ticket or message data is logged.
            page.add_init_script("""(() => {
                const send = WebSocket.prototype.send
                window.registeredSockets = []
                WebSocket.prototype.send = function(frame) {
                  const result = send.call(this, frame)
                  if (new URL(this.url).pathname === '/api/ws/companion' &&
                      typeof frame === 'string' && JSON.parse(frame).type === 'register') {
                    window.registeredSockets.push(this)
                  }
                  return result
                }
            })()""")
            page.goto(base, wait_until="domcontentloaded")
            page.get_by_role("tab", name="API key").click()
            page.locator("#jarvis-apikey").fill(key)
            page.get_by_role("button", name="Connect with API key").click()
            page.wait_for_function("window.registeredSockets.length === 1")
            page.evaluate("window.registeredSockets[0].close(1000)")
            page.wait_for_function("window.registeredSockets.length === 2")
            assert page.evaluate("""() => {
                const [first,next] = window.registeredSockets
                const ticket = ws => new URL(ws.url).searchParams.get('ticket')
                return first.readyState === WebSocket.CLOSED &&
                  next.readyState === WebSocket.OPEN && !!ticket(next) &&
                  ticket(first) !== ticket(next)
            }""")
            page.wait_for_timeout(1800)
            assert page.evaluate("window.registeredSockets.length === 2")
            print("Chrome companion registered again once with a fresh ticket", flush=True)
        finally:
            browser.close()


def main() -> None:
    if (ROOT / ".env").exists():
        raise SystemExit("Requires an isolated checkout without .env")
    key = secrets.token_urlsafe(32)
    area = ROOT / "build" / ("companion-" + secrets.token_hex(4))
    (area / "files").mkdir(parents=True)
    print(area.name, flush=True)
    with running(area, key) as (api, _):
        path = "/api/ws/companion"
        base = str(api.base_url).rstrip("/")
        url = "ws://" + urlsplit(base).netloc + path
        if "--browser" in sys.argv:
            check_browser(base, key)
        expect_denied(url, {})
        for kind in ("pc", "mobile", "web"):
            with connect(url, additional_headers={"X-API-Key": key}, proxy=None) as client:
                register(client, kind)
        print("owner registration and heartbeats across three clients passed", flush=True)
        ticket = (
            api.post("/api/auth/ws-ticket", json={"audience": path})
            .raise_for_status()
            .json()["ticket"]
        )
        with connect(url + "?ticket=" + ticket, proxy=None) as client:
            register(client, "web")
            client.send(json.dumps({"type": "register", "device": "mobile"}))
            stopped(client)
        expect_denied(url + "?ticket=" + ticket, {})
        print("changed registration and ticket replay denied", flush=True)
        credentials = {"username": "fixture", "password": secrets.token_urlsafe(24)}
        api.post("/api/auth/register", json=credentials).raise_for_status()
        pair = (
            api.post(
                "/api/auth/devices/pair",
                json={
                    "name": "temporary fixture",
                    "device_type": "mobile",
                    "scopes": ["companion:read"],
                },
            )
            .raise_for_status()
            .json()
        )
        auth = {"X-Device-Token": pair["device_token"]}
        with httpx.Client(base_url=base, headers=auth, trust_env=False) as account:
            assert account.get("/api/desktop/status").status_code == 403
        with connect(url, additional_headers=auth, proxy=None) as client:
            client.send(json.dumps({"type": "register", "device": "pc"}))
            stopped(client)
        with connect(url, additional_headers=auth, proxy=None) as client:
            register(client, "mobile")
            api.post("/api/auth/devices/" + pair["device_id"] + "/revoke").raise_for_status()
            client.send(json.dumps({"type": "ping"}))
            stopped(client)
        expect_denied(url, auth)
        print(
            "read-only device, denied host access, revocation and reconnect refusal passed",
            flush=True,
        )


if __name__ == "__main__":
    main()
