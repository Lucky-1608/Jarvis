"""Exercise the actual typing scheduler without sending input to a user window."""

import asyncio
from collections.abc import AsyncIterator
from typing import cast

import pytest
from test_native_desktop_engine import _FakeDesktopEngine

from jarvis.automation.desktop.native_engine import NativeDesktopEngine
from jarvis.automation.desktop.typing_scheduler import TypingConfig, TypingScheduler


def scheduler(engine: _FakeDesktopEngine) -> TypingScheduler:
    return TypingScheduler(cast(NativeDesktopEngine, engine))


async def test_long_queue_focus_loss_releases_writer() -> None:
    engine = _FakeDesktopEngine(fail_focus_after=1)
    task = scheduler(engine)
    config = TypingConfig(profile="turbo", wpm=600, max_queue_size=64)
    result = await asyncio.wait_for(task.type_text("x" * 256, config=config), 2)
    assert result["state"] == "error"
    assert engine.typed_chars == ["x"]
    engine.fail_focus_after = None
    assert (await task.type_text("z", config=config))["state"] == "completed"
    assert engine.typed_chars == ["x", "z"]


async def test_live_unicode_chunks_and_non_reentrant_session() -> None:
    engine = _FakeDesktopEngine()
    task = scheduler(engine)
    ready, resume = asyncio.Event(), asyncio.Event()

    async def source() -> AsyncIterator[str]:
        yield "a\ud83d"
        yield "\ude80\r"
        ready.set()
        await resume.wait()
        yield "\n\t  bb\n\n"

    pending = asyncio.create_task(
        task.type_stream(source(), config=TypingConfig(profile="custom", wpm=600, max_queue_size=2))
    )
    await asyncio.wait_for(ready.wait(), 2)
    async with asyncio.timeout(2):
        while not engine.typed_chars:
            await asyncio.sleep(0.01)
    assert not pending.done()
    with pytest.raises(RuntimeError):
        await task.type_text("concurrent")
    resume.set()
    result = await asyncio.wait_for(pending, 3)
    assert result["state"] == "completed"
    assert "".join(engine.typed_chars) == "a\U0001f680\n\t  bb\n\n"


@pytest.mark.parametrize("stop", ["cancel", "emergency", "interrupt"])
async def test_stalled_stream_cleanup_and_no_replay(stop: str) -> None:
    engine = _FakeDesktopEngine()
    task = scheduler(engine)
    end = asyncio.Event()

    async def source() -> AsyncIterator[str]:
        try:
            yield "one"
            while len(engine.typed_chars) < 3:
                await asyncio.sleep(0.01)
            if stop == "interrupt":
                raise ConnectionError("fixture only")
            await asyncio.Event().wait()
        finally:
            end.set()

    pending = asyncio.create_task(task.type_stream(source(), config=TypingConfig(wpm=600)))
    async with asyncio.timeout(3):
        while len(engine.typed_chars) < 3:
            await asyncio.sleep(0.01)
        if stop == "cancel":
            task.pause()
            task.cancel()
        if stop == "emergency":
            task.emergency_stop()
        result = await pending
        await end.wait()
    assert (
        result["state"]
        == {"cancel": "cancelled", "emergency": "emergency_stopped", "interrupt": "error"}[stop]
    )
    assert "".join(engine.typed_chars) == "one"
    assert not any(t.get_name().startswith("desktop.") for t in asyncio.all_tasks())


def test_profile_rejects_unsafe_options() -> None:
    for config in (
        TypingConfig(wpm=float("nan")),
        TypingConfig(profile="missing"),
        TypingConfig(max_queue_size=0),
        TypingConfig(allow_password_field=True),
    ):
        with pytest.raises(ValueError):
            config.resolved_delays()
