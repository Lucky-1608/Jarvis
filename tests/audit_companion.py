"""Silent loopback handshake, ticket, pairing and disconnect acceptance."""

from __future__ import annotations

import json
import secrets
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
