"""In-process API and cross-process reminder fixtures with a fake HTTP bridge."""

import asyncio
import importlib
import json
import sqlite3
import subprocess
import sys
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from jarvis.automation.reminders import LEASE_SECONDS, ReminderStore, ReminderWorker
from jarvis.config.settings import get_settings

OWNER = "42"
BRIDGE_TOKEN = "fixture-telegram-reminder-credential"
OWNER_KEY = "fixture-owner-credential"
NOW = datetime.fromisoformat("2030-01-01T08:59:00+05:30").timestamp()
DUE = NOW + 60
MESSAGE = "/remind 2030-01-01T09:00:00+05:30 Read the fixture receipt"
BRIDGE_HEADERS = {"X-Telegram-Reminder-Token": BRIDGE_TOKEN}
OWNER_HEADERS = {"X-API-Key": OWNER_KEY}


class FakeBridge:
    def __init__(self, outbox: Path, mode: str) -> None:
        self.outbox = outbox
        self.mode = mode

    def post(self, request: httpx.Request) -> httpx.Response:
        assert request.url.host == "fixture"
        assert request.url.path == "/reminders/deliver"
        assert request.headers["X-Telegram-Reminder-Token"] == BRIDGE_TOKEN
        if self.mode == "reject":
            return httpx.Response(422, json={"status": "rejected"})
        body = json.loads(request.content)
        with self.outbox.open("a", encoding="utf-8") as output:
            output.write(json.dumps({"message_id": "501", **body}) + "\n")
        if self.mode == "lost-reply":
            raise httpx.ReadTimeout("fake bridge lost its reply", request=request)
        return httpx.Response(200, json={"recipient": body["to"], "message_id": "501"})

    async def readback(self, reminder_id: str, recipient: str, message_id: str) -> bool:
        if self.mode == "readback-error":
            raise OSError("fake readback unavailable")
        records = (
            json.loads(line) for line in self.outbox.read_text(encoding="utf-8").splitlines()
        )
        return any(
            (record["id"], record["to"], record["message_id"])
            == (reminder_id, recipient, message_id)
            for record in records
        )


async def run_fake_worker(database: Path, outbox: Path, mode: str) -> None:
    store = ReminderStore(database, clock=lambda: DUE)
    store.migrate()
    fake = FakeBridge(outbox, mode)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(fake.post),
        base_url="http://fixture",
        headers=BRIDGE_HEADERS,
    ) as client:
        verify = None if mode == "provider-ack" else fake.readback
        workers = [ReminderWorker(store, OWNER, client, verify) for _ in range(2)]
        results = await asyncio.gather(*(worker.run_once() for worker in workers))
        assert sum(result is not None for result in results) <= 1
        assert await workers[0].run_once() is None


@pytest.fixture
def api(tmp_path, monkeypatch):
    # Suppress dotenv before importing the full app. The working directory has no .env.
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED", "1")
    monkeypatch.setenv("JARVIS_DATABASE_URL", "sqlite+aiosqlite:///:memory:")
    monkeypatch.setenv("JARVIS_AUTO_MIGRATE", "true")
    monkeypatch.setenv("JARVIS_BIND_HOST", "0.0.0.0")
    monkeypatch.setenv("JARVIS_REQUIRE_AUTH", "false")
    monkeypatch.setenv("JARVIS_SECRET_KEY", OWNER_KEY)
    monkeypatch.setenv("JARVIS_TELEGRAM_REMINDERS", "true")
    monkeypatch.setenv("TELEGRAM_REMINDER_BRIDGE_TOKEN", BRIDGE_TOKEN)
    monkeypatch.setenv("TELEGRAM_OWNER_ID", OWNER)
    monkeypatch.setenv("TELEGRAM_BRIDGE_HOST", "127.0.0.1")
    monkeypatch.setenv("TELEGRAM_BRIDGE_PORT", "3003")
    monkeypatch.setenv("JARVIS_REMINDER_DB", str(tmp_path / "reminders.db"))

    app_module = importlib.import_module("jarvis.server.app")
    from jarvis.brain.jarvis_brain import JarvisBrain
    from jarvis.database import core

    monkeypatch.setattr(app_module, "FRONTEND_DIST", tmp_path / "no-client")

    @asynccontextmanager
    async def fake_runtime():
        engine = core.configure_database(
            f"sqlite+aiosqlite:///{(tmp_path / 'workflow.db').as_posix()}"
        )
        brain = JarvisBrain()
        await brain.initialize()
        app_module.set_brain(brain)
        try:
            yield
        finally:
            await brain.shutdown()
            await engine.dispose()

    @asynccontextmanager
    async def no_network_worker(worker):
        if worker:
            worker.store.clock = lambda: NOW
        yield

    monkeypatch.setattr(app_module, "runtime_lifespan", fake_runtime)
    monkeypatch.setattr(app_module, "run_worker", no_network_worker)
    get_settings.cache_clear()
    yield app_module.create_app()
    get_settings.cache_clear()


def schedule(client, **overrides):
    update = {
        "sender_id": OWNER,
        "chat_id": OWNER,
        "message_id": "100",
        "chat_type": "private",
        "text": MESSAGE,
        **overrides,
    }
    return client.post("/api/telegram/reminders", headers=BRIDGE_HEADERS, json=update)


def test_demo_telegram_reminder_survives_restart(api, tmp_path):
    with TestClient(api, client=("127.0.0.1", 3456)) as client:
        response = schedule(client)
        assert response.status_code == 200, response.text
        saved = response.json()
        assert saved["state"] == "scheduled"
        assert saved["offset_time"] == "2030-01-01T09:00:00+05:30"
        assert saved["saved_verified_at"] == NOW
        assert schedule(client).json() == saved
        assert schedule(client, text=MESSAGE + " changed").status_code == 400
        assert client.get(f"/api/reminders/{saved['id']}", headers=OWNER_HEADERS).json() == saved

    db_path = tmp_path / "reminders.db"
    outbox = tmp_path / "fake-outbox.jsonl"
    test_script = Path(__file__).resolve()
    for _ in range(2):
        subprocess.run(
            [
                sys.executable,
                "-c",
                "import runpy, sys; runpy.run_path(sys.argv.pop(1), run_name='__main__')",
                str(test_script),
                str(db_path),
                str(outbox),
                "verify",
            ],
            cwd=test_script.parent.parent,
            check=True,
            timeout=30,
        )
    assert [json.loads(line)["id"] for line in outbox.read_text().splitlines()] == [saved["id"]]

    with TestClient(api) as client:
        response = client.get(f"/api/reminders/{saved['id']}", headers=OWNER_HEADERS)
        receipt = response.json()
        assert receipt["state"] == "verified"
        assert receipt["attempt"] == 1
        assert receipt["evidence"] == "independent_delivery_readback"
        assert receipt["downstream_ref"] == "501"
        assert api.state.telegram_reminders.store.receipt("43", saved["id"]) is None
        print(f"Saved and read back {saved['id']} at {saved['offset_time']}")
        print(json.dumps(receipt, indent=2))
        command = f"/reminder {saved['id']}"
        assert client.post("/api/chat", json={"message": command}).status_code == 403
        reply = client.post("/api/chat", headers=OWNER_HEADERS, json={"message": command}).json()
        assert reply["provider"] == "deterministic"
        assert "Delivery independently verified" in reply["content"]
        ticket = client.post(
            "/api/auth/ws-ticket", headers=OWNER_HEADERS, json={"audience": "/api/chat/stream"}
        ).json()["ticket"]
        path = f"/api/chat/stream?ticket={ticket}"
        with (
            pytest.raises(WebSocketDisconnect),
            client.websocket_connect(f"/api/ws/companion?ticket={ticket}"),
        ):
            pass
        with client.websocket_connect(path) as socket:
            socket.send_json({"message": command})
            assert socket.receive_json() == {
                "chunk": reply["content"],
                "provider": "deterministic",
                "done": True,
            }
        with pytest.raises(WebSocketDisconnect), client.websocket_connect(path):
            pass


def test_identity_and_ingress_scope(api):
    with TestClient(api, client=("127.0.0.1", 3456)) as client:
        assert client.get("/api/health").json() == {"status": "ready"}
        assert client.get("/api/health/details").status_code == 403
        dev = client.get("/api/health/details", headers={"X-API-Key": "JARVIS_DEV_KEY"})
        assert dev.status_code == 403
        untrusted = client.get(
            "/api/health/details", headers={"Origin": "https://untrusted.invalid", **OWNER_HEADERS}
        )
        assert untrusted.status_code == 403
        assert (
            client.post(
                "/api/telegram/reminders",
                headers=OWNER_HEADERS,
                json={
                    "sender_id": OWNER,
                    "chat_id": OWNER,
                    "message_id": "100",
                    "chat_type": "private",
                    "text": MESSAGE,
                },
            ).status_code
            == 401
        )
        assert client.get("/api/tools", headers={"X-API-Key": BRIDGE_TOKEN}).status_code == 403
        assert schedule(client, sender_id="43").status_code == 403
        assert schedule(client, chat_id="-123", chat_type="group").status_code == 403
        no_offset = schedule(client, text="/remind 2030-01-01T09:00:00 missing offset")
        assert no_offset.status_code == 400
        assert schedule(client, text="/remind 2030-01-01T08:00:00+05:30 past").status_code == 400


def test_startup_requires_hosted_and_bridge_credentials(api, monkeypatch):
    monkeypatch.setenv("JARVIS_SECRET_KEY", "")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="JARVIS_SECRET_KEY"), TestClient(api):
        pass
    monkeypatch.setenv("JARVIS_SECRET_KEY", OWNER_KEY)
    get_settings.cache_clear()
    monkeypatch.setenv("TELEGRAM_REMINDER_BRIDGE_TOKEN", "")
    with pytest.raises(RuntimeError, match="TELEGRAM_REMINDER_BRIDGE_TOKEN"), TestClient(api):
        pass


def test_expired_ticket_and_local_peer_boundary(api, monkeypatch):
    auth = importlib.import_module("jarvis.server.auth")
    clock = 10.0
    monkeypatch.setattr(auth, "time", type("Clock", (), {"monotonic": lambda: clock}))
    ticket = auth.issue_websocket_ticket("/api/chat/stream")["ticket"]
    clock += auth._WS_TICKET_TTL_SECONDS
    assert not auth.consume_websocket_ticket(ticket, "/api/chat/stream")

    monkeypatch.setenv("JARVIS_BIND_HOST", "127.0.0.1")
    assert auth.owner_authenticated("127.0.0.1", "")
    assert not auth.owner_authenticated("192.0.2.4", OWNER_KEY)
    with TestClient(api, base_url="http://127.0.0.1", client=("192.0.2.4", 3456)) as client:
        assert client.post("/api/chat", json={"message": "/reminder"}).status_code == 403
    with TestClient(api, base_url="http://127.0.0.1", client=("127.0.0.1", 3456)) as client:
        assert client.post("/api/chat", json={"message": "/reminder"}).status_code == 200
        assert (
            client.post(
                "/api/chat", headers={"Host": "unknown.invalid"}, json={"message": "/reminder"}
            ).status_code
            == 403
        )


@pytest.mark.parametrize(
    ("mode", "state", "evidence", "sent"),
    [
        ("reject", "failed", "bridge_rejected_before_send", False),
        ("lost-reply", "unknown", "delivery_transport_error", True),
        ("readback-error", "unknown", "delivery_readback_error", True),
        ("provider-ack", "unknown", "provider_accepted", True),
    ],
)
@pytest.mark.asyncio
async def test_delivery_outcome(tmp_path, mode, state, evidence, sent):
    store = ReminderStore(tmp_path / "reminders.db", clock=lambda: NOW)
    store.migrate()
    saved = store.schedule(OWNER, "100", MESSAGE)
    outbox = tmp_path / "outbox.jsonl"
    await run_fake_worker(store.path, outbox, mode)
    await run_fake_worker(store.path, outbox, mode)
    receipt = store.receipt(OWNER, saved["id"])
    assert receipt is not None
    assert (receipt["state"], receipt["evidence"], receipt["attempt"]) == (state, evidence, 1)
    if sent:
        assert len(outbox.read_text().splitlines()) == 1
    else:
        assert not outbox.exists()


def test_expired_claim_is_never_replayed(tmp_path):
    now = NOW
    store = ReminderStore(tmp_path / "reminders.db", clock=lambda: now)
    store.migrate()
    saved = store.schedule(OWNER, "100", MESSAGE)
    now = DUE
    claim = store.claim(OWNER)
    assert claim is not None
    assert claim["id"] == saved["id"]
    now = DUE + LEASE_SECONDS
    restarted = ReminderStore(store.path, clock=lambda: now)
    assert restarted.claim(OWNER, bridge_ready=False) is None
    receipt = restarted.receipt(OWNER, saved["id"])
    assert receipt is not None
    assert receipt["state"] == "unknown"
    assert receipt["evidence"] == "delivery_lease_expired"


def test_recover_save_readback_before_claim(tmp_path):
    store = ReminderStore(tmp_path / "reminders.db", clock=lambda: NOW)
    store.migrate()
    saved = store.schedule(OWNER, "100", MESSAGE)
    db = sqlite3.connect(store.path)
    try:
        with db:
            db.execute("UPDATE reminders SET saved_verified_at = NULL WHERE id = ?", (saved["id"],))
    finally:
        db.close()
    restarted = ReminderStore(store.path, clock=lambda: DUE)
    assert restarted.claim(OWNER, bridge_ready=False) is None
    receipt = restarted.receipt(OWNER, saved["id"])
    assert receipt is not None
    assert receipt["saved_verified_at"] == DUE
    claim = restarted.claim(OWNER)
    assert claim is not None
    assert claim["id"] == saved["id"]


if __name__ == "__main__":
    asyncio.run(run_fake_worker(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]))
