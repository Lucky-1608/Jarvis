"""Safe `.env` file updater with injection protection and security key guards."""

from __future__ import annotations

import os
import re

_VALID_KEY_RE = re.compile(r"^[A-Z][A-Z0-9_]{0,127}$")
_FORBIDDEN_RUNTIME_KEYS = {
    "JARVIS_REQUIRE_AUTH",
    "JARVIS_SECRET_KEY",
    "JARVIS_JWT_SECRET",
    "JARVIS_ENCRYPTION_KEY",
    "JARVIS_FILE_ROOT",
    "JARVIS_DEPLOYMENT_PROFILE",
    "JARVIS_BIND_HOST",
    "JARVIS_ALLOW_SELF_REGISTRATION",
    "BRIDGE_ALLOW_EXTERNAL_RECIPIENTS",
    "TELEGRAM_REMINDER_BRIDGE_TOKEN",
}


def sanitize_env_pair(
    key: str, value: str, *, allow_security_keys: bool = False
) -> tuple[str, str]:
    """Validate and sanitize an environment key/value pair against newline injection."""
    clean_key = str(key).strip()
    if not _VALID_KEY_RE.match(clean_key):
        raise ValueError(f"Invalid environment variable name: {clean_key!r}")
    if not allow_security_keys and clean_key in _FORBIDDEN_RUNTIME_KEYS:
        raise ValueError(f"Runtime mutation of security variable {clean_key} is prohibited")

    clean_value = str(value)
    if any(ch in clean_value for ch in ("\r", "\n", "\x00")):
        raise ValueError(f"Invalid control or newline characters in value for {clean_key}")
    return clean_key, clean_value


def update_env_file(
    env_path: str,
    updates: dict[str, str],
    *,
    allow_security_keys: bool = False,
) -> None:
    """Update or add validated variables in `.env` while preserving comments and order."""
    sanitized: dict[str, str] = {}
    for raw_key, raw_value in updates.items():
        clean_key, clean_value = sanitize_env_pair(
            raw_key, raw_value, allow_security_keys=allow_security_keys
        )
        sanitized[clean_key] = clean_value

    if not os.path.exists(env_path):
        lines: list[str] = []
    else:
        with open(env_path, encoding="utf-8") as f:
            lines = f.readlines()

    updated_keys: set[str] = set()
    new_lines: list[str] = []

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            new_lines.append(line)
            continue

        if "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in sanitized:
                new_lines.append(f"{key}={sanitized[key]}\n")
                updated_keys.add(key)
                os.environ[key] = sanitized[key]
            else:
                new_lines.append(line)
        else:
            new_lines.append(line)

    for key, value in sanitized.items():
        if key not in updated_keys:
            new_lines.append(f"{key}={value}\n")
            os.environ[key] = value

    with open(env_path, "w", encoding="utf-8") as f:
        f.writelines(new_lines)
