"""Workspace and sensitive-file policy for local file tools."""

from __future__ import annotations

import os
from pathlib import Path

from jarvis.config.settings import PROJECT_ROOT

MAX_READ_BYTES = 1_048_576
_SENSITIVE_NAMES = {
    ".env",
    ".env.local",
    ".env.production",
    ".env.development",
    ".env.staging",
    ".env.test",
    "id_rsa",
    "id_ed25519",
    "credentials.json",
    "token.json",
    "creds.json",
    "creds.json.bak",
}
_SENSITIVE_SUFFIXES = {
    ".pem",
    ".key",
    ".p12",
    ".pfx",
    ".db",
    ".sqlite",
    ".sqlite3",
    ".bak",
    ".approved",
}
_SENSITIVE_DIRS = {
    ".git",
    ".ssh",
    "auth_info_baileys",
}


def allowed_file_path(raw_path: str, *, root_override: str | Path | None = None) -> Path:
    """Resolve a path below the configured workspace and reject secrets/traversal."""
    root = (
        Path(root_override).expanduser().resolve()
        if root_override is not None
        else Path(os.getenv("JARVIS_FILE_ROOT", str(PROJECT_ROOT))).expanduser().resolve()
    )
    candidate = Path(raw_path).expanduser()
    if not candidate.is_absolute():
        candidate = root / candidate
    path = candidate.resolve(strict=False)
    try:
        rel = path.relative_to(root)
    except ValueError as exc:
        raise ValueError("File access is restricted to the authorized workspace") from exc

    parts = {part.lower() for part in rel.parts}
    name = path.name.lower()
    if (
        bool(parts & _SENSITIVE_DIRS)
        or name in _SENSITIVE_NAMES
        or name.startswith(".env.")
        or path.suffix.lower() in _SENSITIVE_SUFFIXES
    ):
        raise ValueError("Access to sensitive files is not allowed")
    return path


def allowed_vault_path(vault_root: str | Path, raw_subpath: str) -> Path:
    """Resolve a relative note path strictly inside an Obsidian vault directory."""
    if not raw_subpath or "\x00" in raw_subpath:
        raise ValueError("Invalid note path")
    root = Path(vault_root).expanduser().resolve()
    candidate = (root / raw_subpath).resolve(strict=False)
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise ValueError("Note path escapes the configured vault directory") from exc
    return candidate
