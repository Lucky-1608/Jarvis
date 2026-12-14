import asyncio

import pytest

from jarvis.server.companion_manager import CompanionManager


class FakeDevice:
    def __init__(self):
        self.messages = asyncio.Queue()

    async def accept(self):
        pass

    async def send_json(self, payload):
        await self.messages.put(payload)


@pytest.mark.asyncio
async def test_task_reply_is_bound_to_selected_device():
    manager = CompanionManager()
    intended, other = FakeDevice(), FakeDevice()
    intended_id = await manager.connect(intended)
    other_id = await manager.connect(other)
    manager.register_device(intended_id, "pc")
    manager.register_device(other_id, "mobile")
    pending = asyncio.create_task(manager.send_command_and_wait("fixture", {}, timeout=2))
    payload = await asyncio.wait_for(intended.messages.get(), timeout=2)
    task_id = payload["task_id"]
    await manager.handle_response(other_id, task_id, {"output": "wrong device"})
    assert not manager.pending_tasks[task_id][1].done()
    assert other.messages.empty()
    response = {"output": "correct device"}
    await manager.handle_response(intended_id, task_id, response)
    assert await pending == response
    assert not manager.pending_tasks

    manager.disconnect(intended_id)
    with pytest.raises(ConnectionError, match="No pc companion"):
        await manager.send_command_and_wait("fixture", {})
    assert other.messages.empty()


async def test_disconnect_releases_only_the_departed_connection():
    manager = CompanionManager()
    first, second = FakeDevice(), FakeDevice()
    pc = await manager.connect(first)
    phone = await manager.connect(second)
    manager.register_device(pc, "pc")
    manager.register_device(phone, "mobile")
    pending = asyncio.create_task(manager.send_command_and_wait("check", {}, timeout=5))
    await asyncio.wait_for(first.messages.get(), timeout=1)
    manager.disconnect(pc)
    with pytest.raises(ConnectionError):
        await asyncio.wait_for(pending, timeout=0.5)
    assert not manager.pending_tasks
    assert phone in manager.active_connections and second.messages.empty()


async def test_timeout_covers_delivery_before_a_reply():
    class Stalled(FakeDevice):
        async def send_json(self, payload):
            await asyncio.Event().wait()

    manager = CompanionManager()
    cid = await manager.connect(Stalled())
    manager.register_device(cid, "pc")
    job = asyncio.create_task(manager.send_command_and_wait("check", {}, timeout=0.05))
    try:
        done, _ = await asyncio.wait({job}, timeout=0.6)
        assert job in done
        with pytest.raises(TimeoutError):
            await job
        assert not manager.pending_tasks
    finally:
        job.cancel()
        await asyncio.gather(job, return_exceptions=True)


async def test_broadcast_rechecks_credential_after_registration(monkeypatch):
    from jarvis.server import auth
    from jarvis.server.auth import AuthPrincipal

    manager = CompanionManager()
    listener = FakeDevice()
    paired = AuthPrincipal(
        1,
        "fixture",
        "admin",
        1,
        device_id="paired",
        device_type="mobile",
        scopes=("companion:read", "notifications:receive"),
    )
    cid = await manager.connect(listener, paired)
    manager.register_device(cid, "mobile")

    async def revoked(actor, path):
        return False

    monkeypatch.setattr(auth, "credential_active", revoked)
    await manager.broadcast_command("show_notification", {}, target_device="mobile")
    assert listener.messages.empty()
    assert not manager.has_companions()
