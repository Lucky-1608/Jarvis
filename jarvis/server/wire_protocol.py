"""
Jarvis OS — Split Wire Protocol, Monotonic Stale-Action Fencing & Hard-Deny Gate.

Implements the Azure-backend <-> thin-client contract:
1. Compact 13-byte ``>BdI`` binary frames (JPEG screen, ROI diff, PCM16 audio in/out).
2. Monotonic ``ExecutionEpoch`` & ``StaleActionFence`` (``session_id``, ``generation_id``,
   ``seq``, ``observation_id``, ``scene_revision``) so delayed cloud actions are dropped
   cleanly if the user switched windows, moved focus, or nudged the mouse.
3. ``ClientSafetyGate`` hard-deny filter and password-field blackout enforcement
   (defense-in-depth mirror of the local Rust ``gate.rs`` boundary).
"""

from __future__ import annotations

import re
import struct
import time
import uuid
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any

PROTOCOL_VERSION = "jarvis-protocol.v1"
BINARY_HEADER_FORMAT = ">BdI"
BINARY_HEADER_SIZE = struct.calcsize(BINARY_HEADER_FORMAT)  # 13 bytes
MAX_BINARY_FRAME_BYTES = 8 * 1024 * 1024  # 8 MiB ceiling per frame


class FrameKind(IntEnum):
    """Binary WebSocket frame type tag (first byte of ``>BdI`` header)."""

    JPEG_SCREEN = 1
    PCM16_AUDIO_IN = 2
    PCM16_AUDIO_OUT = 3
    ROI_JPEG_DIFF = 4


@dataclass(frozen=True)
class BinaryFrame:
    """Decoded compact ``>BdI`` binary frame."""

    kind: FrameKind
    timestamp_s: float
    seq: int
    payload: bytes


def encode_binary_frame(
    kind: FrameKind | int,
    payload: bytes,
    *,
    seq: int = 0,
    timestamp_s: float | None = None,
) -> bytes:
    """Pack a 13-byte big-endian ``>BdI`` header followed by raw payload bytes."""
    frame_kind = FrameKind(int(kind))
    if not isinstance(payload, (bytes, bytearray, memoryview)):
        raise TypeError("Binary frame payload must be bytes-like")
    raw_payload = bytes(payload)
    if len(raw_payload) > MAX_BINARY_FRAME_BYTES:
        raise ValueError(
            f"Binary frame payload ({len(raw_payload)} bytes) exceeds "
            f"{MAX_BINARY_FRAME_BYTES} byte limit"
        )
    if seq < 0 or seq > 0xFFFFFFFF:
        raise ValueError("Frame sequence number must fit in unsigned 32-bit int")
    ts = time.time() if timestamp_s is None else float(timestamp_s)
    header = struct.pack(BINARY_HEADER_FORMAT, int(frame_kind), ts, int(seq))
    return header + raw_payload


def decode_binary_frame(raw: bytes) -> BinaryFrame:
    """Unpack and validate a ``>BdI`` binary WebSocket frame."""
    if not isinstance(raw, (bytes, bytearray, memoryview)):
        raise TypeError("Expected bytes-like binary frame")
    buf = bytes(raw)
    if len(buf) < BINARY_HEADER_SIZE:
        raise ValueError(f"Binary frame too short ({len(buf)} < {BINARY_HEADER_SIZE} bytes)")
    if len(buf) - BINARY_HEADER_SIZE > MAX_BINARY_FRAME_BYTES:
        raise ValueError("Binary frame payload exceeds maximum allowed size")
    kind_val, ts, seq = struct.unpack(BINARY_HEADER_FORMAT, buf[:BINARY_HEADER_SIZE])
    try:
        kind = FrameKind(kind_val)
    except ValueError as exc:
        raise ValueError(f"Unknown binary frame kind: {kind_val}") from exc
    return BinaryFrame(
        kind=kind,
        timestamp_s=ts,
        seq=seq,
        payload=buf[BINARY_HEADER_SIZE:],
    )


class StaleActionError(RuntimeError):
    """Raised when a delayed cloud action fails monotonic scene/epoch validation."""

    def __init__(self, reason: str, *, expected: dict[str, Any], actual: dict[str, Any]) -> None:
        super().__init__(reason)
        self.reason = reason
        self.expected = expected
        self.actual = actual


@dataclass
class ExecutionEpoch:
    """Monotonic authority state for a single remote desktop session."""

    session_id: str = field(default_factory=lambda: f"sess_{uuid.uuid4().hex[:12]}")
    generation_id: int = 1
    seq: int = 0
    observation_id: int = 0
    scene_revision: int = 0
    foreground_hwnd: int = 0
    focus_id: str = ""
    updated_at: float = field(default_factory=time.time)

    def next_seq(self) -> int:
        self.seq += 1
        self.updated_at = time.time()
        return self.seq

    def bump_generation(self) -> int:
        """Invalidate all in-flight actions (e.g. Escx2, mouse takeover, reconnect)."""
        self.generation_id += 1
        self.scene_revision += 1
        self.updated_at = time.time()
        return self.generation_id

    def record_observation(
        self,
        *,
        foreground_hwnd: int | None = None,
        focus_id: str | None = None,
        scene_revision: int | None = None,
        observation_id: int | None = None,
    ) -> dict[str, Any]:
        """Advance observation and scene revision when the client reports a new screen."""
        changed = False
        if foreground_hwnd is not None and foreground_hwnd != self.foreground_hwnd:
            self.foreground_hwnd = int(foreground_hwnd)
            changed = True
        if focus_id is not None and focus_id != self.focus_id:
            self.focus_id = str(focus_id)
            changed = True
        if observation_id is not None and int(observation_id) > self.observation_id:
            self.observation_id = int(observation_id)
        else:
            self.observation_id += 1
        if scene_revision is not None and int(scene_revision) > self.scene_revision:
            self.scene_revision = int(scene_revision)
        elif changed:
            self.scene_revision += 1
        self.updated_at = time.time()
        return self.to_dict()

    def to_dict(self) -> dict[str, Any]:
        return {
            "protocol": PROTOCOL_VERSION,
            "session_id": self.session_id,
            "generation_id": self.generation_id,
            "seq": self.seq,
            "observation_id": self.observation_id,
            "scene_revision": self.scene_revision,
            "foreground_hwnd": self.foreground_hwnd,
            "focus_id": self.focus_id,
        }


def stamp_command_epoch(
    params: dict[str, Any],
    epoch: ExecutionEpoch,
) -> dict[str, Any]:
    """Attach monotonic fence metadata to an outgoing companion command payload."""
    seq = epoch.next_seq()
    stamped = dict(params)
    stamped.setdefault(
        "epoch",
        {
            "protocol": PROTOCOL_VERSION,
            "session_id": epoch.session_id,
            "generation_id": epoch.generation_id,
            "seq": seq,
            "observation_id": epoch.observation_id,
            "scene_revision": epoch.scene_revision,
        },
    )
    return stamped


def validate_epoch_fence(
    command_epoch: dict[str, Any] | None,
    current: ExecutionEpoch,
) -> None:
    """Validate that a cloud command's epoch still matches the live client scene."""
    if not command_epoch:
        return
    cmd_session = str(command_epoch.get("session_id") or "")
    if cmd_session and cmd_session != current.session_id:
        raise StaleActionError(
            f"Stale action dropped: session mismatch ({cmd_session} != {current.session_id})",
            expected=command_epoch,
            actual=current.to_dict(),
        )
    cmd_gen = command_epoch.get("generation_id")
    if cmd_gen is not None and int(cmd_gen) != current.generation_id:
        raise StaleActionError(
            f"Stale action dropped: generation_id mismatch ({cmd_gen} != {current.generation_id})",
            expected=command_epoch,
            actual=current.to_dict(),
        )
    cmd_rev = command_epoch.get("scene_revision")
    if cmd_rev is not None and int(cmd_rev) != current.scene_revision:
        raise StaleActionError(
            f"Stale action dropped: scene_revision changed ({cmd_rev} != {current.scene_revision})",
            expected=command_epoch,
            actual=current.to_dict(),
        )
    cmd_obs = command_epoch.get("observation_id")
    if cmd_obs is not None and current.observation_id > 0 and int(cmd_obs) < current.observation_id:
        raise StaleActionError(
            f"Stale action dropped: observation_id superseded "
            f"({cmd_obs} < {current.observation_id})",
            expected=command_epoch,
            actual=current.to_dict(),
        )


# ---------------------------------------------------------------------------
# Hard-Deny Safety Gate (defense-in-depth mirror of Rust src-tauri/src/gate.rs)
# ---------------------------------------------------------------------------

_HARD_DENY_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("destructive_rm_root", re.compile(r"\brm\s+-[a-z]*r[a-z]*f?\s+(/|~|\*)(?:\s|$)", re.I)),
    (
        "destructive_win_del",
        re.compile(r"\b(del|erase|rd|rmdir)\s+/[sqf]+.*([a-z]:\\|\*)", re.I),
    ),
    ("disk_format_wipe", re.compile(r"\b(format\s+[a-z]:|diskpart|bcdedit|cipher\s+/w)\b", re.I)),
    ("registry_hklm_delete", re.compile(r"\breg(\.exe)?\s+delete\s+hklm\\", re.I)),
    (
        "system_shutdown",
        re.compile(r"\b(shutdown\s+/[srf]|stop-computer|restart-computer)\b", re.I),
    ),
    (
        "encoded_powershell",
        re.compile(r"\b(powershell|pwsh)(\.exe)?\s+.*-(e|enc|encodedcommand)\b", re.I),
    ),
    (
        "pipe_to_shell",
        re.compile(r"\b(curl|wget|iwr|irm)\b.+\|\s*(sh|bash|zsh|iex|powershell)\b", re.I),
    ),
    (
        "credential_dumper",
        re.compile(r"\b(mimikatz|sekurlsa|lsass\.dmp|procdump\s+.*lsass)\b", re.I),
    ),
    (
        "account_escalation",
        re.compile(r"\bnet(\.exe)?\s+(user|localgroup\s+administrators)\b.*/add", re.I),
    ),
)

_DANGEROUS_HOTKEY_COMBOS: frozenset[frozenset[str]] = frozenset(
    {
        frozenset({"ctrl", "alt", "del"}),
        frozenset({"ctrl", "alt", "delete"}),
        frozenset({"ctrl", "shift", "esc"}),
    }
)


@dataclass(frozen=True)
class GateDecision:
    allowed: bool
    reason: str = ""
    rule: str = ""


class ClientSafetyGate:
    """Hard-deny command/input safety gate shared across backend and client tests."""

    @staticmethod
    def check_command_text(text: str) -> GateDecision:
        cleaned = str(text or "")
        for rule_name, pattern in _HARD_DENY_PATTERNS:
            if pattern.search(cleaned):
                return GateDecision(
                    allowed=False,
                    reason=f"Blocked by hard-deny rule '{rule_name}'",
                    rule=rule_name,
                )
        return GateDecision(allowed=True)

    @staticmethod
    def check_hotkey(keys: list[str]) -> GateDecision:
        normalized = frozenset(k.strip().lower() for k in keys if str(k).strip())
        if normalized in _DANGEROUS_HOTKEY_COMBOS:
            return GateDecision(
                allowed=False,
                reason=f"Blocked restricted system hotkey: {'+'.join(sorted(normalized))}",
                rule="restricted_hotkey",
            )
        return GateDecision(allowed=True)

    @staticmethod
    def check_password_blackout(*, is_password: bool, action: str) -> GateDecision:
        if is_password and action in {
            "desktop_type",
            "desktop_screenshot",
            "capture_screen",
            "desktop_clipboard",
            "desktop_hotkey",
        }:
            return GateDecision(
                allowed=False,
                reason=f"Password-field blackout active: '{action}' is blocked",
                rule="password_blackout",
            )
        return GateDecision(allowed=True)

    @classmethod
    def evaluate_action(
        cls,
        action: str,
        params: dict[str, Any] | None = None,
        *,
        is_password: bool = False,
    ) -> GateDecision:
        p = params or {}
        pw_check = cls.check_password_blackout(is_password=is_password, action=action)
        if not pw_check.allowed:
            return pw_check
        if action == "run_command":
            return cls.check_command_text(str(p.get("command") or ""))
        if action == "desktop_type":
            return cls.check_command_text(str(p.get("text") or ""))
        if action == "desktop_hotkey":
            raw_keys = p.get("keys")
            if isinstance(raw_keys, list):
                return cls.check_hotkey([str(k) for k in raw_keys])
        return GateDecision(allowed=True)
