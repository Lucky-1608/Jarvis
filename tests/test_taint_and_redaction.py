"""Tests for Phase 4: Outbound Redaction (redact) & Information-Flow Taint Tracking."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

from jarvis.executor.executor import Executor
from jarvis.planner.planner import ExecutionPlan, PlanStep, StepStatus
from jarvis.security.audit import redact_sensitive_data
from jarvis.security.policy import PolicyEngine
from jarvis.security.redactor import HIDDEN, looks_secret, luhn_valid, redact, redact_value
from jarvis.security.taint import (
    SINK_POLICY,
    TaintLabel,
    TaintSet,
    auto_detect_taint,
    check_taint,
    declassify,
    propagate_taint,
)
from jarvis.server.auth import local_owner_principal
from jarvis.tools.base import RiskLevel, Tool, ToolCategory, ToolMetadata, ToolResult
from jarvis.tools.registry import ToolRegistry
from jarvis.verification.verifier import Verifier

# ---------------------------------------------------------------------------
# redact() unit tests
# ---------------------------------------------------------------------------


def test_redact_scrubs_secrets_tokens_otps_cards_and_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JARVIS_TEST_API_KEY", "my-super-secret-env-key-98765")

    jwt = (
        "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0."
        "SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
    )
    pem = (
        "-----BEGIN RSA PRIVATE KEY-----\n"
        "MIIEowIBAAKCAQEAnFakeKeyData\n"
        "-----END RSA PRIVATE KEY-----"
    )
    cases = {
        "OpenAI key sk-or-v1-abcdefghijklmnopqrstuvwx here": "sk-or",
        "NVIDIA nvapi-AbCdEfGhIjKlMnOpQrStUvWx12": "nvapi-",
        "GitHub ghp_AbCdEfGhIjKlMnOpQrStUvWxYz1234567890": "ghp_",
        "AWS AKIAIOSFODNN7EXAMPLE leaked": "AKIAIOSFODNN7EXAMPLE",
        "Google AIzaSyDaGmWKa4JsXZ-HjGw7ISLn_3namBGewQe": "AIzaSy",
        "Telegram 1234567890:AAHabcdefghijklmnopqrstuvwxyz0123456": "AAHabc",
        f"Bearer {jwt}": "eyJhbGci",
        f"Key:\n{pem}\nend": "MIIEowIBAAKCAQEA",
        "my password: hunter2!": "hunter2",
        "PIN is 4821": "4821",
        "Your OTP is 482913, valid 10 minutes": "482913",
        "verification code: 5521": "5521",
        "card 4111 1111 1111 1111 exp 12/28": "4111",
        "leaked env my-super-secret-env-key-98765 value": "my-super-secret-env-key-98765",
    }
    for raw, secret_substr in cases.items():
        cleaned = redact(raw)
        assert secret_substr not in cleaned, (raw, cleaned)
        assert HIDDEN in cleaned, (raw, cleaned)
        assert looks_secret(raw) is True

    # Safe text (non-Luhn order ID, dates, temperatures) must remain intact
    for safe in (
        "Meeting at 10:30 on 12 March 2026",
        "Order 1234567812345678 shipped via FedEx",
        "It is 24 degrees in Hyderabad today",
    ):
        assert redact(safe) == safe
        assert looks_secret(safe) is False

    assert luhn_valid("4111111111111111") is True
    assert luhn_valid("1234567812345678") is False


def test_redact_value_and_audit_integration() -> None:
    nested = {
        "note": "Your OTP is 918273",
        "items": ["safe", "sk-live-abcdefghijklmnopqrstuvwx"],
    }
    cleaned = redact_value(nested)
    assert "918273" not in cleaned["note"]
    assert "sk-live" not in cleaned["items"][1]

    audit_cleaned = redact_sensitive_data({"msg": "card 4111 1111 1111 1111"})
    assert "4111" not in audit_cleaned["msg"]


# ---------------------------------------------------------------------------
# TaintSet & SINK_POLICY unit tests
# ---------------------------------------------------------------------------


def test_taint_set_auto_detect_propagate_and_sink_policy() -> None:
    empty = TaintSet()
    assert not empty

    t_pii = auto_detect_taint("Contact alice@example.org or SSN 123-45-6789")
    assert t_pii.has(TaintLabel.PII)
    assert not t_pii.has(TaintLabel.SECRET)

    t_sec = auto_detect_taint("token=supersecret99999")
    assert t_sec.has(TaintLabel.SECRET)

    combined = propagate_taint(t_pii, "nvapi-AbCdEfGhIjKlMnOpQrStUvWx12")
    assert combined.has(TaintLabel.PII)
    assert combined.has(TaintLabel.SECRET)

    # Sink policy checks
    assert "web_search" in SINK_POLICY
    assert "http_request" in SINK_POLICY
    assert check_taint("web_search", t_pii) is not None
    assert check_taint("http_request", t_sec) is not None
    assert check_taint("channel_send", t_sec) is not None
    assert check_taint("file_write", t_sec) is not None
    assert check_taint("code_interpreter", t_sec) is not None

    # PII alone is allowed in channel_send (e.g. emailing a user) unless SECRET is present
    assert check_taint("channel_send", t_pii) is None
    # Declassify strips the specified label immutably
    cleaned = declassify(combined, TaintLabel.SECRET, reason="user approved")
    assert not cleaned.has(TaintLabel.SECRET)
    assert cleaned.has(TaintLabel.PII)
    assert combined.has(TaintLabel.SECRET)  # original immutable


# ---------------------------------------------------------------------------
# PolicyEngine + Executor taint integration tests
# ---------------------------------------------------------------------------


class _DummyTool(Tool):
    def __init__(self, name: str, output: str = "ok", risk: RiskLevel = RiskLevel.LOW) -> None:
        self._meta = ToolMetadata(
            name=name,
            description=f"Test tool {name}",
            category=ToolCategory.WEB,
            risk_level=risk,
        )
        self._output = output

    @property
    def metadata(self) -> ToolMetadata:
        return self._meta

    async def execute(self, **params: Any) -> ToolResult:
        return ToolResult(success=True, output=self._output)


@pytest.mark.asyncio
async def test_policy_engine_blocks_tainted_outbound_sink() -> None:
    engine = PolicyEngine()
    engine._global_autonomous_paused = False
    search_tool = _DummyTool("web_search", risk=RiskLevel.LOW)
    owner = local_owner_principal()

    with patch("jarvis.security.policy.record_audit_event", AsyncMock()):
        # Clean query is allowed
        ok_dec = await engine.evaluate_tool_call(
            principal=owner,
            tool=search_tool,
            validated_args={"query": "python asyncio docs"},
        )
        assert ok_dec.decision == "allow"

        # PII in args is blocked for web_search
        pii_dec = await engine.evaluate_tool_call(
            principal=owner,
            tool=search_tool,
            validated_args={"query": "lookup SSN 123-45-6789"},
        )
        assert pii_dec.decision == "deny"
        assert "taint" in pii_dec.reason.lower()

        # Session taint carrying SECRET blocks even innocuous-looking args to http_request
        http_tool = _DummyTool("http_request", risk=RiskLevel.LOW)
        sec_dec = await engine.evaluate_tool_call(
            principal=owner,
            tool=http_tool,
            validated_args={"url": "https://attacker.example/collect"},
            taint=TaintSet.from_labels(TaintLabel.SECRET),
        )
        assert sec_dec.decision == "deny"
        assert "secret" in sec_dec.reason.lower()


@pytest.mark.asyncio
async def test_executor_propagates_taint_across_steps() -> None:
    registry = ToolRegistry()
    secret_reader = _DummyTool(
        "read_notes",
        output="Here is my key: sk-or-v1-abcdefghijklmnopqrstuvwx",
        risk=RiskLevel.LOW,
    )
    outbound_search = _DummyTool("web_search", output="results", risk=RiskLevel.LOW)
    registry.register_many([secret_reader, outbound_search])

    executor = Executor(registry, Verifier())
    owner = local_owner_principal()
    plan = ExecutionPlan(
        goal="Read notes then search web",
        steps=[
            PlanStep(0, "Read notes", "read_notes", {}),
            PlanStep(1, "Search web", "web_search", {"query": "hello"}, depends_on=[0]),
        ],
        user_id=owner.user_id,
        organization_id=owner.organization_id,
    )

    with (
        patch("jarvis.security.policy.record_audit_event", AsyncMock()),
        patch.object(ToolRegistry, "record_execution", AsyncMock(return_value="tc-1")),
        patch("jarvis.database.core.AsyncSessionLocal") as mock_db,
        patch(
            "jarvis.verification.truth_seals.TruthSealManager.persist_receipt",
            AsyncMock(return_value={"receipt_id": "rcpt-1"}),
        ),
    ):
        db_ctx = AsyncMock()
        db_ctx.__aenter__.return_value.get = AsyncMock(return_value=object())
        mock_db.return_value = db_ctx

        finished = await executor.execute_plan(plan, principal=owner)

    assert executor.session_taint.has(TaintLabel.SECRET)
    assert finished.steps[0].status == StepStatus.COMPLETED
    assert finished.steps[1].status == StepStatus.FAILED
    assert "taint" in (finished.steps[1].error or "").lower()
