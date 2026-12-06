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
