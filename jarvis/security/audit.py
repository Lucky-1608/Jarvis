"""
Jarvis OS — Security Audit & Compliance Service.

Persists redacted security, authentication, policy, approval, tool execution,
and configuration audit events to the relational database.
"""

from __future__ import annotations

import re
from typing import Any

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from jarvis.database.models import AuditLog

logger = structlog.get_logger(__name__)

_SENSITIVE_KEY_PATTERNS = re.compile(
    r"(password|secret|token|api[_-]?key|authorization|cookie|credential|private[_-]?key)",
    re.IGNORECASE,
)


def redact_sensitive_data(obj: Any, _depth: int = 0) -> Any:
    """Recursively redact secrets, tokens, and passwords before logging or persisting."""
    if _depth > 8:
        return "[TRUNCATED]"
    if isinstance(obj, dict):
        cleaned: dict[str, Any] = {}
        for k, v in obj.items():
            key_str = str(k)
            if (
                _SENSITIVE_KEY_PATTERNS.search(key_str)
                or key_str in {"image_b64", "stream_prompt"}
                or (key_str == "text" and ("_binding" in obj or "focus_id" in obj))
            ):
                cleaned[key_str] = "[REDACTED]"
            else:
                cleaned[key_str] = redact_sensitive_data(v, _depth + 1)
        return cleaned
    if isinstance(obj, (list, tuple)):
        return [redact_sensitive_data(item, _depth + 1) for item in obj[:100]]
    if isinstance(obj, str):
        from jarvis.security.redactor import redact

        obj = redact(obj)
        obj = re.sub(
            r"(?i)(bearer\s+|(?:api[_-]?key|password|token|secret)\s*[=:]\s*)[^\s&,;]+",
            r"\1[REDACTED]",
            obj,
        )
    if isinstance(obj, str) and len(obj) > 2000:
        return obj[:2000] + "...[TRUNCATED]"
    return obj


async def log_action(
    session: AsyncSession,
    action: str,
    user_id: int | None = None,
    details: dict[str, Any] | None = None,
    *,
    organization_id: int | None = None,
    actor_role: str | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    correlation_id: str | None = None,
    outcome: str = "success",
) -> AuditLog | None:
    """Persist a redacted audit event using an existing AsyncSession."""
    redacted = redact_sensitive_data(details or {})
    try:
        audit_entry = AuditLog(
            user_id=user_id,
            organization_id=organization_id,
            actor_role=actor_role,
            action=action,
            resource_type=resource_type,
            resource_id=str(resource_id) if resource_id is not None else None,
            correlation_id=correlation_id,
            outcome=outcome,
            details=redacted,
        )
        session.add(audit_entry)
        await session.commit()
        logger.info(
            "audit.logged",
            action=action,
            user_id=user_id,
            role=actor_role,
            outcome=outcome,
            correlation_id=correlation_id,
        )
        return audit_entry
    except Exception as exc:
        await session.rollback()
        logger.error("audit.failed", action=action, error_type=type(exc).__name__)
        return None


async def record_audit_event(
    action: str,
    *,
    user_id: int | None = None,
    organization_id: int | None = None,
    actor_role: str | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    correlation_id: str | None = None,
    outcome: str = "success",
    details: dict[str, Any] | None = None,
) -> None:
    """Convenience helper that opens a fresh session to persist an audit event."""
    from jarvis.database.core import AsyncSessionLocal

    async with AsyncSessionLocal() as session:
        await log_action(
            session,
            action=action,
            user_id=user_id,
            organization_id=organization_id,
            actor_role=actor_role,
            resource_type=resource_type,
            resource_id=resource_id,
            correlation_id=correlation_id,
            outcome=outcome,
            details=details,
        )
