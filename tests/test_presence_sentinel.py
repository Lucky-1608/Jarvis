"""Tests for Phase 7: Sentinel 3D Hologram Mode & Live Presence Sync."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from jarvis.events.bus import Event, get_event_bus
from jarvis.server.auth import get_current_principal, local_owner_principal
from jarvis.server.routes import hud, presence


def test_presence_look_persistence_and_staleness(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    look_file = tmp_path / "look.json"
    monkeypatch.setenv("JARVIS_PRESENCE_FILE", str(look_file))

    assert presence.get_look() == "orb"
    assert presence.set_look("humanoid") == "humanoid"
    assert look_file.is_file()
    assert presence.get_look() == "humanoid"

    with pytest.raises(ValueError):
        presence.set_look("invalid_look")

    snap = presence.set_presence(state="hearing", effort="hard", source="tray_orb")
    assert snap["state"] == "listening"
    assert snap["effort"] == "hard"
    assert snap["look"] == "humanoid"

    # After 120s without heartbeat, presence falls back to idle/easy while keeping persisted look
    stale = presence.get_presence(now=snap["updated_at"] + presence.PRESENCE_STALE_SECONDS + 5.0)
    assert stale["state"] == "idle"
    assert stale["effort"] == "easy"
    assert stale["look"] == "humanoid"


@pytest.mark.asyncio
async def test_sentinel_mode_tool_publishes_presence_event(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("JARVIS_PRESENCE_FILE", str(tmp_path / "look.json"))
    bus = get_event_bus()
    received: list[Event] = []

    async def on_event(ev: Event) -> None:
        received.append(ev)

    bus.subscribe("presence.updated", on_event)
    try:
        tool = presence.SentinelModeTool()
        res_on = await tool.execute(on=True)
        assert res_on.success is True
        assert res_on.output["look"] == "humanoid"

        res_off = await tool.execute(on=False)
        assert res_off.success is True
        assert res_off.output["look"] == "orb"
    finally:
        bus.unsubscribe("presence.updated", on_event)

    assert len(received) == 2
    assert received[0].data["look"] == "humanoid"
    assert received[1].data["look"] == "orb"
    assert hud.event_visible(received[0], local_owner_principal()) is True


def test_presence_api_routes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JARVIS_PRESENCE_FILE", str(tmp_path / "look.json"))

    app = FastAPI()
    app.include_router(presence.router, prefix="/api")
    app.dependency_overrides[get_current_principal] = local_owner_principal

    client = TestClient(app)

    r1 = client.get("/api/presence")
    assert r1.status_code == 200
    assert r1.json()["look"] == "orb"

    r2 = client.post("/api/presence/sentinel", json={"on": True})
    assert r2.status_code == 200
    assert r2.json()["look"] == "humanoid"

    r3 = client.post(
        "/api/presence",
        json={"state": "thinking", "effort": "normal", "source": "tray_orb"},
    )
    assert r3.status_code == 200
    body = r3.json()
    assert body["look"] == "humanoid"
    assert body["state"] == "thinking"
    assert body["effort"] == "normal"
