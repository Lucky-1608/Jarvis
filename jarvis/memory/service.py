"""
Jarvis OS — Async Background Memory Extraction Service.

Subscribes a bounded background worker queue to ``jarvis/events/bus.py``
(``EventTypes.CHAT_EXCHANGE_COMPLETED``) so long-term fact extraction and
deduplication run out-of-band without blocking streaming chat responses.

Safety guarantees:
- Exchanges flagged as ``high`` or ``critical`` prompt-injection threats are
  skipped completely before extraction or storage.
- Facts containing secrets/OTPs/cards (via ``looks_secret``) are never stored.
- Worker failures are isolated so flaky models/DBs never impact live chat.
"""

from __future__ import annotations

import asyncio
import hashlib
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import structlog

from jarvis.events.bus import Event, EventBus, EventTypes, get_event_bus
from jarvis.security.prompt_guard import scan_for_prompt_injection
from jarvis.security.redactor import looks_secret

logger = structlog.get_logger(__name__)

_BLOCKING_THREAT_LEVELS = frozenset({"high", "critical"})

# Lightweight deterministic patterns for offline/zero-LLM personal fact extraction
_FACT_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"\b(?:my name is|call me)\s+([A-Z][a-zA-Z0-9 _-]{1,40})", re.I),
    re.compile(r"\bi\s+(?:live|am based|am located)\s+in\s+([^.!?\n]{2,60})", re.I),
    re.compile(r"\bi\s+(?:work\s+(?:at|for|as)|am\s+a)\s+([^.!?\n]{2,80})", re.I),
    re.compile(r"\bi\s+(?:prefer|like|love|use)\s+([^.!?\n]{3,80})", re.I),
    re.compile(r"\bremember\s+(?:that\s+)?([^.!?\n]{4,140})", re.I),
    re.compile(r"\bmy\s+favorite\s+([a-z0-9 ]{2,30}\s+is\s+[^.!?\n]{2,60})", re.I),
]


def extract_facts_heuristic(user_text: str, assistant_text: str = "") -> list[str]:
    """Deterministically extract candidate personal facts from the user's message."""
    _ = assistant_text
    if not user_text or not user_text.strip():
        return []
    found: list[str] = []
    seen: set[str] = set()
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", user_text.strip()):
        cleaned = sentence.strip()
        if len(cleaned) < 6 or len(cleaned) > 220 or cleaned.endswith("?"):
            continue
        for pat in _FACT_PATTERNS:
            if pat.search(cleaned):
                norm = " ".join(cleaned.lower().split())
                if norm not in seen:
                    seen.add(norm)
                    found.append(cleaned)
                break
    return found[:8]


@dataclass
class ExchangeJob:
    user_text: str
    assistant_text: str = ""
    user_id: int | None = None
    organization_id: int | None = None
    project_id: str | None = None


FactExtractorFn = Callable[[str, str], Awaitable[list[str]] | list[str]]
ScannerFn = Callable[[str], Any]


class MemoryService:
    """Bounded async background worker extracting & deduplicating long-term facts."""

    def __init__(
        self,
        memory_manager: Any,
        *,
        event_bus: EventBus | None = None,
        extractor: FactExtractorFn | None = None,
        scanner: ScannerFn | None = None,
        max_queue: int = 256,
    ) -> None:
        self._memory = memory_manager
        self._bus = event_bus or get_event_bus()
        self._extractor: FactExtractorFn = extractor or extract_facts_heuristic
        self._scanner: ScannerFn = scanner or scan_for_prompt_injection
        self._max_queue = max(1, max_queue)
        self._queue: asyncio.Queue[ExchangeJob | None] | None = None
        self._worker_task: asyncio.Task[None] | None = None
        self._running = False
        self._subscribed = False
        self._seen_hashes: set[str] = set()
        self.stats: dict[str, int] = {
            "enqueued": 0,
            "dropped": 0,
            "processed": 0,
            "skipped_injection": 0,
            "stored": 0,
        }

    @property
    def is_running(self) -> bool:
        return self._running

    async def start(self) -> None:
        """Start the bounded background worker and subscribe to CHAT_EXCHANGE_COMPLETED."""
        if self._running:
            return
        self._queue = asyncio.Queue(maxsize=self._max_queue)
        self._running = True
        if not self._subscribed:
            self._bus.subscribe(EventTypes.CHAT_EXCHANGE_COMPLETED, self._on_exchange_event)
            self._subscribed = True
        self._worker_task = asyncio.create_task(self._worker_loop(), name="jarvis-memory-service")
        logger.debug("memory_service.started", max_queue=self._max_queue)

    async def stop(self, *, timeout: float = 2.0) -> None:
        """Unsubscribe, drain remaining items, and stop the background worker."""
        if not self._running:
            return
        self._running = False
        if self._subscribed:
            self._bus.unsubscribe(EventTypes.CHAT_EXCHANGE_COMPLETED, self._on_exchange_event)
            self._subscribed = False
        if self._queue is not None:
            try:
                self._queue.put_nowait(None)
            except asyncio.QueueFull:
                pass
        if self._worker_task is not None:
            try:
                await asyncio.wait_for(self._worker_task, timeout=timeout)
            except (TimeoutError, asyncio.CancelledError):
                self._worker_task.cancel()
            self._worker_task = None
        logger.debug("memory_service.stopped")

    def submit(
        self,
        user_text: str,
        assistant_text: str = "",
        *,
        user_id: int | None = None,
        organization_id: int | None = None,
        project_id: str | None = None,
    ) -> bool:
        """Enqueue an exchange non-blockingly. Returns False if stopped or full."""
        if not self._running or self._queue is None:
            return False
        if not user_text or not user_text.strip():
            return False
        job = ExchangeJob(
            user_text=user_text,
            assistant_text=assistant_text,
            user_id=user_id,
            organization_id=organization_id,
            project_id=project_id,
        )
        try:
            self._queue.put_nowait(job)
            self.stats["enqueued"] += 1
            return True
        except asyncio.QueueFull:
            self.stats["dropped"] += 1
            logger.debug("memory_service.queue_full_dropped")
            return False

    async def drain(self, *, timeout: float = 5.0) -> None:
        """Wait until all currently queued exchanges finish processing (helpful in tests)."""
        if self._queue is not None:
            await asyncio.wait_for(self._queue.join(), timeout=timeout)

    async def _on_exchange_event(self, event: Event) -> None:
        data = event.data or {}
        self.submit(
            str(data.get("user_text") or ""),
            str(data.get("assistant_text") or ""),
            user_id=event.user_id if event.user_id is not None else data.get("user_id"),
            organization_id=(
                event.organization_id
                if event.organization_id is not None
                else data.get("organization_id")
            ),
            project_id=data.get("project_id"),
        )

    @staticmethod
    def _is_blocking_threat(scan_result: Any) -> bool:
        if scan_result is None:
            return False
        suspicious = getattr(scan_result, "suspicious", None)
        is_clean = getattr(scan_result, "is_clean", None)
        if suspicious is False or is_clean is True:
            return False
        level = getattr(scan_result, "severity", None) or getattr(scan_result, "threat_level", "")
        level_name = str(getattr(level, "value", level) or "").strip().lower()
        return level_name in _BLOCKING_THREAT_LEVELS

    @staticmethod
    def _is_any_flag(scan_result: Any) -> bool:
        if scan_result is None:
            return False
        if getattr(scan_result, "suspicious", False):
            return True
        return getattr(scan_result, "is_clean", True) is False

    def _scan_safe(self, text: str) -> Any:
        try:
            return self._scanner(text)
        except Exception as exc:
            logger.debug("memory_service.scan_failed_open", error=str(exc))
            return None

    async def _process_job(self, job: ExchangeJob) -> None:
        combined = f"{job.user_text}\n{job.assistant_text}"
        if self._is_blocking_threat(self._scan_safe(combined)):
            self.stats["skipped_injection"] += 1
            logger.info("memory_service.skipped_prompt_injection")
            return

        extracted = self._extractor(job.user_text, job.assistant_text)
        if asyncio.iscoroutine(extracted) or isinstance(extracted, Awaitable):
            facts = await extracted
        else:
            facts = extracted

        self.stats["processed"] += 1
        if not facts:
            return

        for fact in facts:
            clean_fact = str(fact or "").strip()
            if not clean_fact or looks_secret(clean_fact):
                continue
            if self._is_any_flag(self._scan_safe(clean_fact)):
                continue

            norm_text = " ".join(clean_fact.lower().split())
            digest = hashlib.sha256(
                f"{job.organization_id}:{job.user_id}:{norm_text}".encode()
            ).hexdigest()
            if digest in self._seen_hashes:
                continue
            self._seen_hashes.add(digest)
            if len(self._seen_hashes) > 4096:
                self._seen_hashes.clear()

            if self._memory is not None:
                await self._memory.store(
                    clean_fact,
                    memory_type="semantic",
                    category="semantic",
                    user_id=job.user_id,
                    organization_id=job.organization_id,
                    project_id=job.project_id,
                    source_trust="auto_extracted",
                    metadata={"extractor": "memory_service"},
                )
                self.stats["stored"] += 1

    async def _worker_loop(self) -> None:
        assert self._queue is not None
        while True:
            job = await self._queue.get()
            try:
                if job is None:
                    return
                await self._process_job(job)
            except Exception as exc:
                logger.debug("memory_service.job_failed", error=str(exc))
            finally:
                self._queue.task_done()


__all__ = [
    "ExchangeJob",
    "MemoryService",
    "extract_facts_heuristic",
]
