"""
Jarvis OS — Durable Execution Receipts & Improved Truth Seals.

Creates durable execution receipts containing redacted evidence, action identifiers,
timestamps, verification state (`verified`, `failed_verification`, `unverified`,
`partially_verified`), and integrity hash metadata.

IMPORTANT: An integrity hash records what Jarvis observed and persisted — it is
NOT represented as proof that an external side effect succeeded unless
`independent_check=True` (i.e. independent readback verified the downstream state).
"""

from __future__ import annotations

import hashlib
import json
import secrets
import time
from typing import Any

import structlog

from jarvis.security.audit import redact_sensitive_data

logger = structlog.get_logger(__name__)

VALID_VERIFICATION_STATES = {
    "verified",
    "failed_verification",
    "unverified",
    "partially_verified",
}


class TruthSealManager:
    """Manages durable verification receipts and backward-compatible Truth Seals."""

    _seals: dict[str, dict[str, Any]] = {}

    @classmethod
    def _compute_integrity_hash(cls, payload: dict[str, Any]) -> str:
        serialized = json.dumps(payload, sort_keys=True, default=str, separators=(",", ":"))
        return hashlib.sha256(serialized.encode("utf-8")).hexdigest()

    @classmethod
    def issue_seal(
        cls,
        tool_name: str,
        parameters: dict[str, Any],
        result: Any,
        *,
        verification_status: str = "unverified",
        independent_check: bool = False,
    ) -> str:
        """Issue a redacted execution receipt ID (sync helper for compatibility)."""
        if verification_status not in VALID_VERIFICATION_STATES:
            verification_status = "unverified"
        timestamp = time.time()
        redacted_params = redact_sensitive_data(parameters)
        redacted_result = redact_sensitive_data(result)
        integrity_hash = cls._compute_integrity_hash(
            {
                "tool": tool_name,
                "params": redacted_params,
                "result": str(redacted_result)[:1000],
                "status": verification_status,
                "independent_check": independent_check,
                "timestamp": timestamp,
            }
        )
        seal_id = f"rcpt_{integrity_hash[:16]}"
        # Keep bounded cache (max 500 entries)
        if len(cls._seals) >= 500:
            oldest = next(iter(cls._seals))
            cls._seals.pop(oldest, None)
        cls._seals[seal_id] = {
            "tool": tool_name,
            "timestamp": timestamp,
            "status": verification_status,
            "independent_check": independent_check,
            "integrity_hash": integrity_hash,
            "valid": verification_status == "verified" and independent_check,
        }
        return seal_id

    @classmethod
    async def persist_receipt(
        cls,
        *,
        action_type: str,
        parameters: dict[str, Any],
        result: Any,
        status: str,
        independent_check: bool = False,
        plan_id: str | None = None,
        tool_call_id: str | None = None,
        user_id: int | None = None,
        correlation_id: str | None = None,
    ) -> dict[str, Any]:
        """Persist a durable, redacted VerificationReceipt row in the database."""
        if status not in VALID_VERIFICATION_STATES or (
            status == "verified" and not independent_check
        ):
            status = "unverified"
        evidence = redact_sensitive_data(
            {
                "parameters": parameters,
                "result_preview": result,
                "independent_check": independent_check,
                "note": (
                    "Independently verified against downstream state."
                    if independent_check
                    else (
                        "Tool reported completion; no independent downstream verification "
                        "performed."
                    )
                ),
            }
        )
        integrity_hash = cls._compute_integrity_hash(
            {
                "action_type": action_type,
                "status": status,
                "independent_check": independent_check,
                "evidence": evidence,
            }
        )
        receipt_id = f"rcpt_{secrets.token_hex(8)}"
        seal = {
            "tool": action_type,
            "timestamp": time.time(),
            "status": status,
            "independent_check": independent_check,
            "integrity_hash": integrity_hash,
            "valid": status == "verified",
        }
        try:
            from jarvis.database.core import AsyncSessionLocal
            from jarvis.database.models import VerificationReceipt

            async with AsyncSessionLocal() as db:
                db.add(
                    VerificationReceipt(
                        id=receipt_id,
                        plan_id=plan_id,
                        tool_call_id=tool_call_id,
                        user_id=user_id,
                        correlation_id=correlation_id,
                        action_type=action_type,
                        status=status,
                        independent_check=independent_check,
                        evidence=evidence,
                        integrity_hash=integrity_hash,
                    )
                )
                await db.commit()
        except Exception as exc:
            logger.error(
                "receipt.persistence_failed", action=action_type, error_type=type(exc).__name__
            )
            return {"receipt_id": None, "status": "unverified", "independent_check": False}

        if len(cls._seals) >= 1024:
            cls._seals.pop(next(iter(cls._seals)))
        cls._seals[receipt_id] = seal

        return {
            "receipt_id": receipt_id,
            "status": status,
            "independent_check": independent_check,
            "integrity_hash": integrity_hash,
        }

    @classmethod
    def verify_seal(cls, seal_id: str) -> bool:
        return bool(cls._seals.get(seal_id, {}).get("valid", False))

    @classmethod
    def get_seal(cls, seal_id: str) -> dict[str, Any] | None:
        return cls._seals.get(seal_id)
