"""
Jarvis OS — Configurable Automation Watchers (File, Repository, Website, API, SSL Cert).

Resource-aware watcher registry supporting on-demand evaluation and scheduled sweeps,
emitting real events via the Jarvis EventBus without busy loops.
"""

from __future__ import annotations

import hashlib
import secrets
import socket
import ssl
import subprocess
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

import structlog

from jarvis.config.settings import PROJECT_ROOT
from jarvis.events.bus import Event, get_event_bus
from jarvis.security.files import allowed_file_path
from jarvis.security.network import fetch_public_url, validate_public_url

logger = structlog.get_logger(__name__)


@dataclass
class WatcherConfig:
    id: str
    kind: str  # file | repo | website | api | cert
    target: str
    label: str
    interval_seconds: int = 300
    enabled: bool = True
    last_checked_at: str | None = None
    last_status: str = "pending"
    last_state_hash: str = ""
    last_details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "target": self.target,
            "label": self.label,
            "interval_seconds": self.interval_seconds,
            "enabled": self.enabled,
            "last_checked_at": self.last_checked_at,
            "last_status": self.last_status,
            "last_details": self.last_details,
        }


class WatchersService:
    """Manages configurable file, git repo, HTTP/API, and TLS certificate watchers."""

    def __init__(self) -> None:
        self._watchers: dict[str, WatcherConfig] = {}
        self._bus = get_event_bus()

    def register(
        self,
        *,
        kind: str,
        target: str,
        label: str = "",
        interval_seconds: int = 300,
    ) -> dict[str, Any]:
        if kind not in {"file", "repo", "website", "api", "cert"}:
            raise ValueError(f"Unsupported watcher kind: {kind}")
        if kind in {"file", "repo"}:
            allowed_file_path(target, root_override=PROJECT_ROOT)
        elif kind in {"website", "api"}:
            validate_public_url(target)

        wid = f"watch_{secrets.token_hex(6)}"
        cfg = WatcherConfig(
            id=wid,
            kind=kind,
            target=target,
            label=label or f"{kind}:{target[:60]}",
            interval_seconds=max(15, min(86400, int(interval_seconds))),
        )
        self._watchers[wid] = cfg
        return cfg.to_dict()

    def list_watchers(self) -> list[dict[str, Any]]:
        return [w.to_dict() for w in self._watchers.values()]

    def delete_watcher(self, watcher_id: str) -> bool:
        return self._watchers.pop(watcher_id, None) is not None

    async def check_watcher(self, watcher_id: str) -> dict[str, Any]:
        w = self._watchers.get(watcher_id)
        if w is None:
            raise KeyError(f"Watcher '{watcher_id}' not found")

        changed = False
        details: dict[str, Any] = {}
        status = "ok"
        new_hash = ""

        if w.kind == "file":
            path = allowed_file_path(w.target, root_override=PROJECT_ROOT)
            if not path.exists():
                status = "missing"
                details = {"exists": False}
            else:
                digest = hashlib.sha256(path.read_bytes()).hexdigest()[:16]
                new_hash = digest
                changed = bool(w.last_state_hash and w.last_state_hash != new_hash)
                details = {
                    "exists": True,
                    "size_bytes": path.stat().st_size,
                    "sha256_prefix": digest,
                }

        elif w.kind == "repo":
            repo_dir = allowed_file_path(w.target, root_override=PROJECT_ROOT)
            proc = subprocess.run(
                ["git", "status", "--porcelain"],
                cwd=str(repo_dir),
                capture_output=True,
                text=True,
                timeout=10,
            )
            head = subprocess.run(
                ["git", "rev-parse", "--short", "HEAD"],
                cwd=str(repo_dir),
                capture_output=True,
                text=True,
                timeout=10,
            )
            dirty_lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
            commit = head.stdout.strip()
            new_hash = hashlib.sha256(f"{commit}:{len(dirty_lines)}".encode()).hexdigest()[:16]
            changed = bool(w.last_state_hash and w.last_state_hash != new_hash)
            details = {"head": commit, "dirty_files": len(dirty_lines)}

        elif w.kind in {"website", "api"}:
            resp = await fetch_public_url(w.target, timeout=8.0)
            status = "ok" if resp.status_code < 400 else "degraded"
            new_hash = str(resp.status_code)
            changed = bool(w.last_state_hash and w.last_state_hash != new_hash)
            elapsed_ms = round(resp.elapsed.total_seconds() * 1000, 1) if resp.elapsed else 0.0
            details = {"status_code": resp.status_code, "elapsed_ms": elapsed_ms}

        elif w.kind == "cert":
            parsed = urlparse(w.target if "://" in w.target else f"https://{w.target}")
            host = parsed.hostname or w.target
            port = parsed.port or 443
            ctx = ssl.create_default_context()
            with socket.create_connection((host, port), timeout=5.0) as sock:
                with ctx.wrap_socket(sock, server_hostname=host) as ssock:
                    cert = ssock.getpeercert()
            not_after = cert.get("notAfter", "")
            details = {"host": host, "not_after": not_after}
            if not_after:
                exp = datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=UTC)
                days_left = (exp - datetime.now(UTC)).days
                details["days_remaining"] = days_left
                status = "warning" if days_left < 21 else "ok"
            new_hash = not_after

        w.last_checked_at = datetime.now(UTC).isoformat()
        w.last_status = status
        w.last_state_hash = new_hash
        w.last_details = {**details, "changed": changed}

        if changed or status in ("degraded", "warning", "missing"):
            await self._bus.publish(
                Event(
                    type="watcher.triggered",
                    data={"watcher": w.to_dict(), "changed": changed},
                    source="watchers_service",
                )
            )
        return w.to_dict()


watchers_service = WatchersService()
