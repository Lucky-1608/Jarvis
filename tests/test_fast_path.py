"""Tests for Phase 3: Zero-LLM _instant Bypass, Voice Confirmation Slot & Smart Context Prefetch."""

from __future__ import annotations

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from jarvis.brain.fast_path import (
    PendingVoiceAction,
    VoiceConfirmationSlot,
    _instant,
    _prefetch,
    _restates_pending,
    match_instant_command,
)
from jarvis.server.auth import AuthPrincipal, local_owner_principal

# ---------------------------------------------------------------------------
# _instant fast-path tests
# ---------------------------------------------------------------------------


def test_instant_matches_deterministic_commands_and_rejects_compound() -> None:
    fixed_now = datetime(2026, 12, 19, 15, 5, 0)
    calls: list[tuple[str, dict]] = []

    def stub_exec(name: str, args: dict) -> str:
        calls.append((name, args))
        return f"OK:{name}:{args}"

    shortcuts = {"obs studio": r"C:\ProgramData\...\OBS Studio.lnk"}

    assert _instant("Hey Jarvis, what's the time?", now_dt=fixed_now) == "It's 3:05 PM."
    assert (
        _instant("What's today's date?", now_dt=fixed_now)
        == "Today is Saturday, 19 December 2026."
    )
    assert _instant("set volume to 40%", executor=stub_exec) == (
        "OK:media_control:{'action': 'set_volume', 'level': 40}"
    )
    assert _instant("volume down please", executor=stub_exec) == (
        "OK:media_control:{'action': 'volume_down'}"
    )
    assert _instant("turn volume up", executor=stub_exec) == (
        "OK:media_control:{'action': 'volume_up'}"
    )
    assert _instant("mute audio", executor=stub_exec) == (
        "OK:media_control:{'action': 'mute'}"
    )
    assert _instant("pause the music", executor=stub_exec) == (
        "OK:media_control:{'action': 'play_pause'}"
    )
    assert _instant("next song", executor=stub_exec) == (
        "OK:media_control:{'action': 'next'}"
    )
    assert _instant("brightness 70%", executor=stub_exec) == (
        "OK:set_brightness:{'level': 70}"
    )
    assert _instant("lock my pc", executor=stub_exec) == "OK:lock_pc:{}"
    assert _instant("open notepad", executor=stub_exec) == (
        "OK:open_app:{'name': 'notepad', 'target': 'notepad.exe'}"
    )
    assert _instant("launch obs studio", executor=stub_exec, shortcuts=shortcuts) == (
        r"OK:open_app:{'name': 'obs studio', 'target': 'C:\\ProgramData\\...\\OBS Studio.lnk'}"
    )

    # Compound / complex requests MUST fall through to LLM (None)
    for llm_only in (
        "what's the time in Tokyo",
        "set volume to 40 and open chrome",
        "open wikipedia and summarize quantum computing",
        "play despacito on youtube",
        "open my mystery unknown app",
        "explain how volume mixers work",
    ):
        assert match_instant_command(llm_only, shortcuts=shortcuts) is None, llm_only


def test_instant_enforces_owner_and_public_demo_guardrails() -> None:
    stub = MagicMock(return_value="should not run")
    non_owner = AuthPrincipal(user_id=2, username="guest", role="user", organization_id=1)

    res = _instant("lock my pc", principal=non_owner, executor=stub)
    assert res is not None and "owner" in res.lower()
    stub.assert_not_called()

    with patch("jarvis.brain.fast_path.get_settings") as mock_settings:
        mock_settings.return_value.server.deployment_profile = "public_demo"
        res2 = _instant("open notepad", principal=local_owner_principal(), executor=stub)
        assert res2 is not None and "public_demo" in res2
        stub.assert_not_called()


# ---------------------------------------------------------------------------
# Voice Confirmation Slot (120s TTL + durable audit)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_voice_confirmation_slot_approve_cancel_expire_and_audit() -> None:
    store: dict[str, PendingVoiceAction] = {}
    slot = VoiceConfirmationSlot(store)
    executed: list[dict] = []

    async def do_send(args: dict) -> str:
        executed.append(args)
        return f"Sent email to {args['to']}."

    audit_mock = AsyncMock()
    with patch("jarvis.brain.fast_path.record_audit_event", audit_mock):
        # 1. Approve by voice ("send it")
        slot.put(
            "conv-1",
            PendingVoiceAction(
                kind="email",
                summary="Send email to alice@example.org?",
                action="gmail_send_message",
                args={"to": "alice@example.org", "subject": "Hi"},
                execute_fn=do_send,
            ),
        )
        reply = await slot.handle_reply("conv-1", "send it", principal=local_owner_principal())
        assert reply == "Sent email to alice@example.org."
        assert len(executed) == 1
        audit_mock.assert_awaited()
        assert audit_mock.call_args.kwargs["outcome"] == "approved"

        # 2. Cancel by voice ("cancel")
        slot.put(
            "conv-1",
            PendingVoiceAction(
                kind="pilot",
                summary="Click Delete button?",
                action="desktop_uia_click",
                args={"element": "Delete"},
                execute_fn=do_send,
            ),
        )
        reply2 = await slot.handle_reply("conv-1", "cancel", principal=local_owner_principal())
        assert reply2 == "Okay, cancelled."
        assert len(executed) == 1

        # 3. Expire after 120s TTL
        slot.put(
            "conv-2",
            PendingVoiceAction(
                kind="email",
                summary="Send email?",
                action="gmail_send_message",
                created_at=1000.0,
                ttl_seconds=120.0,
                execute_fn=do_send,
            ),
        )
        assert await slot.handle_reply("conv-2", "yes", now=1125.0) is None
        assert len(executed) == 1

    # Restatement matching helper
    assert _restates_pending("yes, close calculator", "Should I close Calculator?") is True
    assert _restates_pending("yes but keep it open", "Should I close Calculator?") is False


# ---------------------------------------------------------------------------
# Smart Context Prefetch (_prefetch)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_prefetch_parallel_fetches_and_redacts() -> None:
    async def fake_weather(loc: str):
        return {"place": loc.strip(), "temp_c": 29}

    async def fake_mail(_principal):
        return [{"from": "bank@example.com", "preview": "password=supersecretvalue"}]

    result = await _prefetch(
        "What's the weather in Hyderabad and check my unread emails?",
        principal=local_owner_principal(),
        weather_fn=fake_weather,
        mail_fn=fake_mail,
    )
    assert result is not None
    assert "<UNTRUSTED_DATA" in result
    assert "Hyderabad" in result
    assert "supersecretvalue" not in result

    # Unrelated query yields None without calling providers
    assert await _prefetch("Explain Python decorators") is None
