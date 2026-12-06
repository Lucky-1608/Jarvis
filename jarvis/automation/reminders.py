"""Durable, single-owner Telegram reminders and delivery receipts."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import sqlite3
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import httpx
import structlog

logger = structlog.get_logger(__name__)
LEASE_SECONDS = 60
DELIVERY_TIMEOUT = 15
MAX_TEXT = 1000
USAGE = "Use /remind YYYY-MM-DDTHH:MM:SS+HH:MM reminder text."


class ScheduleError(ValueError):
    """An invalid command or a conflicting idempotency key."""


def parse_reminder(command: str) -> tuple[datetime, str]:
    parts = command.strip().split(maxsplit=2)
    if len(parts) != 3 or parts[0] != "/remind":
        raise ScheduleError(USAGE)
    _, timestamp, message = parts
    if len(message) > MAX_TEXT or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
        r"(?:Z|[+-][0-9]{2}:[0-5][0-9])",
        timestamp,
    ):
        raise ScheduleError(USAGE)
    try:
        due = datetime.fromisoformat(timestamp)
    except ValueError:
        raise ScheduleError(USAGE) from None
    return due, message


def arguments_digest(due_at: int, offset_time: str, text: str) -> str:
    encoded = json.dumps([due_at, offset_time, text], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()


class ReminderStore:
    """A versioned SQLite store on a local persistent filesystem."""

    def __init__(self, path: Path, clock: Callable[[], float] = time.time) -> None:
        self.path = path
        self.clock = clock

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def migrate(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 1:
                return
            if version != 0:
                raise RuntimeError(f"Unsupported reminder database version {version}")
            db.execute("""
                CREATE TABLE reminders (
                    id TEXT PRIMARY KEY,
                    owner TEXT NOT NULL,
                    event_id TEXT NOT NULL,
                    text TEXT NOT NULL,
                    due_at INTEGER NOT NULL,
                    offset_time TEXT NOT NULL,
                    arguments_digest TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    saved_verified_at REAL,
                    state TEXT NOT NULL DEFAULT 'scheduled'
                        CHECK (state IN ('scheduled', 'running', 'verified', 'failed', 'unknown')),
                    attempt INTEGER NOT NULL DEFAULT 0,
                    started_at REAL,
                    lease_until REAL,
                    finished_at REAL,
                    evidence TEXT,
                    downstream_ref TEXT,
                    UNIQUE (owner, event_id)
                )
            """)
            db.execute("CREATE INDEX reminders_due ON reminders (owner, state, due_at)")
            db.execute("PRAGMA user_version = 1")

    def schedule(self, owner: str, event_id: str, command: str) -> dict:
        due, message = parse_reminder(command)
        now = self.clock()
        due_at, offset_time = int(due.timestamp()), due.isoformat()
        digest = arguments_digest(due_at, offset_time, message)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT * FROM reminders WHERE owner = ? AND event_id = ?", (owner, event_id)
            ).fetchone()
            if row is None:
                if due_at <= now:
                    raise ScheduleError("Choose a reminder time in the future.")
                reminder_id = str(uuid4())
                db.execute(
                    """
                    INSERT INTO reminders
                    (id, owner, event_id, text, due_at, offset_time, arguments_digest, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (reminder_id, owner, event_id, message, due_at, offset_time, digest, now),
                )
            else:
                if row["arguments_digest"] != digest:
                    raise ScheduleError("This message ID already belongs to a different reminder.")
                reminder_id = row["id"]

        # Read committed fields on a fresh connection before offering a delivery claim.
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM reminders WHERE owner = ? AND id = ?", (owner, reminder_id)
            ).fetchone()
            if row is None or arguments_digest(
                row["due_at"], row["offset_time"], row["text"]
            ) != digest:
                raise RuntimeError("Committed reminder could not be verified")
            db.execute(
                """
                UPDATE reminders SET saved_verified_at = ?
                WHERE id = ? AND saved_verified_at IS NULL
                """,
                (self.clock(), reminder_id),
            )
        receipt = self.receipt(owner, reminder_id)
        if receipt is None:
            raise RuntimeError("Verified reminder receipt could not be read")
        return receipt

    def receipt(self, owner: str, reminder_id: str) -> dict | None:
        with self._connect() as db:
            row = db.execute(
                """
                SELECT id, offset_time, arguments_digest, created_at, saved_verified_at,
                    state, attempt, started_at, finished_at, evidence, downstream_ref
                FROM reminders WHERE id = ? AND owner = ?
                """,
                (reminder_id, owner),
            ).fetchone()
        if row is None:
            return None
        return {
            "action": "telegram.reminder",
            "target": "owner_private_chat",
            **dict(row),
        }

    def claim(self, owner: str, *, bridge_ready: bool = True) -> sqlite3.Row | None:
        now = self.clock()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                """
                UPDATE reminders SET state = 'unknown', finished_at = ?,
                    evidence = 'delivery_lease_expired', lease_until = NULL
                WHERE owner = ? AND state = 'running' AND lease_until <= ?
                """,
                (now, owner, now),
            )
            # Recover a commit that completed before the request could verify its readback.
            pending_saves = db.execute(
                """
                SELECT id, due_at, offset_time, text, arguments_digest FROM reminders
                WHERE owner = ? AND saved_verified_at IS NULL AND state = 'scheduled'
                """,
                (owner,),
            )
            for pending in pending_saves:
                digest = arguments_digest(
                    pending["due_at"], pending["offset_time"], pending["text"]
                )
                if digest == pending["arguments_digest"]:
                    db.execute(
                        "UPDATE reminders SET saved_verified_at = ? WHERE id = ?",
                        (now, pending["id"]),
                    )
            if not bridge_ready:
                return None
            row = db.execute(
                """
                SELECT id, owner, text FROM reminders
                WHERE owner = ? AND state = 'scheduled' AND due_at <= ?
                    AND saved_verified_at IS NOT NULL
                ORDER BY due_at, id LIMIT 1
                """,
                (owner, now),
            ).fetchone()
            if row:
                db.execute(
                    """
                    UPDATE reminders SET state = 'running', attempt = 1,
                        started_at = ?, lease_until = ? WHERE id = ?
                    """,
                    (now, now + LEASE_SECONDS, row["id"]),
                )
        return row

    def finish(
        self, reminder_id: str, state: str, evidence: str, downstream_ref: str | None
    ) -> None:
        now = self.clock()
        with self._connect() as db:
            db.execute(
                """
                UPDATE reminders SET state = ?, evidence = ?, downstream_ref = ?,
                    finished_at = ?, lease_until = NULL
                WHERE id = ? AND state = 'running' AND lease_until > ?
                """,
                (state, evidence, downstream_ref, now, reminder_id, now),
            )


VerifyDelivery = Callable[[str, str, str], Awaitable[bool]]


class ReminderWorker:
    def __init__(
        self,
        store: ReminderStore,
        owner: str,
        client: httpx.AsyncClient,
        verify: VerifyDelivery | None = None,
    ) -> None:
        self.store = store
        self.owner = owner
        self.client = client
        self.verify = verify

    async def run_once(self, *, bridge_ready: bool = True) -> str | None:
        row = await asyncio.to_thread(self.store.claim, self.owner, bridge_ready=bridge_ready)
        if row is None:
            return None
        reminder_id = row["id"]
        downstream_ref = None
        state, evidence = "unknown", "delivery_unconfirmed"
        try:
            async with asyncio.timeout(DELIVERY_TIMEOUT):
                response = await self.client.post(
                    "/reminders/deliver",
                    json={"id": reminder_id, "to": self.owner, "message": row["text"]},
                )
                payload = response.json()
                if response.status_code == 422 and payload.get("status") == "rejected":
                    state, evidence = "failed", "bridge_rejected_before_send"
                elif response.is_success and payload.get("recipient") == self.owner:
                    message_id = payload.get("message_id")
                    if isinstance(message_id, str) and re.fullmatch(r"[0-9]{1,20}", message_id):
                        downstream_ref = message_id
                        evidence = "provider_accepted"
                        if self.verify:
                            if await self.verify(reminder_id, self.owner, message_id):
                                state, evidence = "verified", "independent_delivery_readback"
                            else:
                                evidence = "delivery_readback_mismatch"
        except Exception as exc:
            evidence = "delivery_readback_error" if downstream_ref else "delivery_transport_error"
            logger.warning("reminder.delivery_uncertain", id=reminder_id, kind=type(exc).__name__)

        await asyncio.to_thread(self.store.finish, reminder_id, state, evidence, downstream_ref)
        return reminder_id

    async def run(self) -> None:
        while True:
            try:
                # Leave the due job unclaimed while the bridge is starting or offline.
                try:
                    health = await self.client.get("/health")
                    ready = health.is_success and health.json().get("connected") is True
                except (httpx.TransportError, ValueError, AttributeError):
                    ready = False
                if await self.run_once(bridge_ready=ready) is not None:
                    continue
            except Exception as exc:
                logger.error("reminder.worker_error", kind=type(exc).__name__)
            await asyncio.sleep(1)


@asynccontextmanager
async def run_worker(worker: ReminderWorker | None) -> AsyncIterator[None]:
    if worker is None:
        yield
        return
    task = asyncio.create_task(worker.run())
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
