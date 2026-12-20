"""
Jarvis OS — User-Scoped 8-Category Memory Manager.

Supports 8 structured memory categories:
  conversation | preference | goal | project | episodic | procedural | semantic | working

Guarantees:
- Strict user, organization, and project isolation
- Duplicate detection & conflict update via content_hash
- Untrusted-content & prompt-injection memory write guard
- Non-blocking async embeddings with LRU caching
- User-controlled retention opt-out, viewing, editing, and deletion
- Rebind-safe database access (`db_core.AsyncSessionLocal`)
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import math
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import Enum, StrEnum
from typing import Any

import structlog
from sqlalchemy import func, or_, select
from sqlalchemy.sql import ColumnElement

from jarvis.config.settings import get_settings
from jarvis.database import core as db_core
from jarvis.database.models import MemoryNode, MemorySnapshotRecord, User
from jarvis.events.bus import Event, EventTypes, get_event_bus
from jarvis.memory.embeddings import JarvisEmbeddingFunction, chunk_text
from jarvis.security.prompt_guard import scan_for_prompt_injection

logger = structlog.get_logger(__name__)

VALID_MEMORY_CATEGORIES = {
    "conversation",
    "preference",
    "goal",
    "project",
    "episodic",
    "procedural",
    "semantic",
    "working",
}


class MemoryType(StrEnum):
    __str__ = Enum.__str__
    CONVERSATION = "conversations"
    DOCUMENT = "documents"
    PREFERENCE = "preferences"
    PROJECT = "projects"
    TASK = "tasks"
    WORKFLOW = "workflows"
    EPISODIC = "episodic"
    GOAL = "goals"
    PROCEDURAL = "procedural"
    SEMANTIC = "semantic"
    KNOWLEDGE = "knowledge"


_TYPE_TO_CATEGORY: dict[str, str] = {
    "conversations": "conversation",
    "preferences": "preference",
    "goals": "goal",
    "projects": "project",
    "episodic": "episodic",
    "procedural": "procedural",
    "workflows": "procedural",
    "tasks": "goal",
    "documents": "semantic",
    "knowledge": "semantic",
    "semantic": "semantic",
}


@dataclass
class MemoryEntry:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:16])
    content: str = ""
    memory_type: MemoryType = MemoryType.CONVERSATION
    category: str = "conversation"
    user_id: int | None = None
    organization_id: int | None = None
    project_id: str | None = None
    source_trust: str = "trusted_user"
    metadata: dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)
    importance: float = 0.5

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "content": self.content,
            "memory_type": self.memory_type.value
            if isinstance(self.memory_type, MemoryType)
            else str(self.memory_type),
            "category": self.category,
            "user_id": self.user_id,
            "organization_id": self.organization_id,
            "project_id": self.project_id,
            "source_trust": self.source_trust,
            "timestamp": self.timestamp,
            "importance": self.importance,
            "metadata": self.metadata,
        }


@dataclass
class SearchResult:
    entry: MemoryEntry
    score: float
    distance: float


def is_document() -> ColumnElement[bool]:
    """Document chunks require reauthorization in UniversalKnowledgeIndex."""
    return func.coalesce(MemoryNode.metadata_["kind"].as_string(), "") == "knowledge_document"


def active_memory_filter() -> ColumnElement[bool]:
    """Exclude expired rows before ranking, pagination or aggregation, even before purge."""
    return or_(MemoryNode.expires_at.is_(None), MemoryNode.expires_at > datetime.now(UTC))


def _content_hash(user_id: int | None, category: str, text: str) -> str:
    norm = " ".join(text.strip().lower().split())
    return hashlib.sha256(f"{user_id}:{category}:{norm}".encode()).hexdigest()


def _coerce_memory_type(val: MemoryType | str) -> MemoryType:
    if isinstance(val, MemoryType):
        return val
    s = val.strip().lower()
    for mt in MemoryType:
        if mt.value == s or mt.name.lower() == s:
            return mt
    return MemoryType.SEMANTIC


class MemoryManager:
    """User-scoped, isolated long-term and working memory manager."""

    def __init__(self) -> None:
        self._settings = get_settings().memory
        self._bus = get_event_bus()
        self._embedding_fn = JarvisEmbeddingFunction()
        self._embed_cache: dict[str, list[float]] = {}

        # Scoped ephemeral working & conversation buffers keyed by user_key
        self._working_memory: dict[str, Any] = {}
        self._scoped_working: dict[str, dict[str, Any]] = {}
        self._conversation_buffer: list[dict[str, Any]] = []
        self._scoped_conversations: dict[str, list[dict[str, Any]]] = {}
        self._max_buffer = 50

    async def _embed_async(self, texts: list[str]) -> list[list[float]]:
        if not self._settings.embeddings_enabled:
            return [[] for _ in texts]
        missing_idx: list[int] = []
        missing_texts: list[str] = []
        results: list[list[float] | None] = [None] * len(texts)

        for idx, t in enumerate(texts):
            key = hashlib.sha256(t.encode("utf-8")).hexdigest()
            cached = self._embed_cache.get(key)
            if cached is not None:
                results[idx] = cached
            else:
                missing_idx.append(idx)
                missing_texts.append(t)

        if missing_texts:
            try:
                computed = await asyncio.to_thread(self._embedding_fn, missing_texts)
            except Exception as exc:
                logger.warning("memory.embedding_unavailable", error_type=type(exc).__name__)
                computed = [[] for _ in missing_texts]
            for idx, vec in zip(missing_idx, computed):
                vec_list = list(vec)
                results[idx] = vec_list
                if not vec_list:
                    continue
                if len(self._embed_cache) >= 512:
                    self._embed_cache.pop(next(iter(self._embed_cache)), None)
                self._embed_cache[hashlib.sha256(texts[idx].encode("utf-8")).hexdigest()] = vec_list

        return [r or [] for r in results]

    # -- Working Memory (ephemeral) -----------------------------------------

    def set_working(self, key: str, value: Any, *, scope: str | None = None) -> None:
        if scope:
            self._scoped_working.setdefault(scope, {})[key] = value
        else:
            self._working_memory[key] = value

    def get_working(self, key: str, default: Any = None, *, scope: str | None = None) -> Any:
        if scope:
            return self._scoped_working.get(scope, {}).get(key, default)
        return self._working_memory.get(key, default)

    def clear_working(self, *, scope: str | None = None) -> None:
        if scope:
            self._scoped_working.pop(scope, None)
        else:
            self._working_memory.clear()

    # -- Conversation Buffer (short-term) -----------------------------------

    def add_to_conversation(self, role: str, content: str, *, scope: str | None = None) -> None:
        entry = {"role": role, "content": content, "timestamp": time.time()}
        buf = (
            self._scoped_conversations.setdefault(scope, []) if scope else self._conversation_buffer
        )
        buf.append(entry)
        if len(buf) > self._max_buffer:
            del buf[: -self._max_buffer]

    def get_conversation(
        self, limit: int = 20, *, scope: str | None = None
    ) -> list[dict[str, Any]]:
        buf = self._scoped_conversations.get(scope, []) if scope else self._conversation_buffer
        return buf[-limit:]

    def clear_conversation(self, *, scope: str | None = None) -> None:
        if scope:
            self._scoped_conversations.pop(scope, None)
        else:
            self._conversation_buffer.clear()

    def remove_last_if_user(self, *, scope: str | None = None) -> None:
        buf = self._scoped_conversations.get(scope, []) if scope else self._conversation_buffer
        if buf and buf[-1].get("role") == "user":
            buf.pop()

    # -- Long-Term Scoped Memory --------------------------------------------

    async def store(
        self,
        content: str,
        memory_type: MemoryType | str = MemoryType.CONVERSATION,
        metadata: dict[str, Any] | None = None,
        importance: float = 0.5,
        chunk: bool = True,
        project_id: int | str | None = None,
        *,
        user_id: int | None = None,
        organization_id: int | None = None,
        category: str | None = None,
        source_trust: str = "trusted_user",
        ttl_seconds: int | None = None,
        expires_at_utc: datetime | None = None,
        supersedes_id: str | None = None,
    ) -> list[str]:
        """Store user-scoped memory with dedup, retention check, and prompt-injection guard."""
        if not content or not content.strip():
            return []

        # Guard: Never auto-convert untrusted external content or injection payloads into personal
        # memory
        if source_trust == "untrusted_external":
            raise PermissionError(
                "Untrusted external content cannot be persisted as personal memory"
            )
        scan = scan_for_prompt_injection(content)
        if scan.suspicious and scan.severity == "high":
            raise PermissionError(
                "Blocked suspected memory poisoning / prompt injection "
                f"({', '.join(scan.matched_rules)})"
            )

        mt = _coerce_memory_type(memory_type)
        resolved_cat = (category or _TYPE_TO_CATEGORY.get(mt.value, "semantic")).lower()
        if resolved_cat not in VALID_MEMORY_CATEGORIES:
            resolved_cat = "semantic"
        proj_str = str(project_id) if project_id is not None else None

        # Respect user's memory retention opt-out preference
        async with db_core.AsyncSessionLocal() as session:
            if user_id is not None:
                user_row = await session.get(User, user_id)
                if user_row is not None and not user_row.memory_retention_enabled:
                    logger.info("memory.retention_disabled_skip", user_id=user_id)
                    return []

            meta = dict(metadata or {})
            texts = chunk_text(content) if (chunk and len(content) > 500) else [content]
            embeddings = await self._embed_async(texts)
            stored_ids: list[str] = []

            for idx, (text_chunk, emb) in enumerate(zip(texts, embeddings)):
                c_hash = _content_hash(user_id, resolved_cat, text_chunk)
                if meta.get("kind") == "knowledge_document":
                    identity = [
                        c_hash,
                        meta.get("path"),
                        meta.get("content_hash"),
                        meta.get("chunk_index"),
                    ]
                    c_hash = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
                # Duplicate detection within same user+category
                dup_stmt = select(MemoryNode).where(
                    active_memory_filter(),
                    MemoryNode.content_hash == c_hash,
                    is_document() == (meta.get("kind") == "knowledge_document"),
                    MemoryNode.user_id == user_id,
                    MemoryNode.organization_id == organization_id,
                    MemoryNode.category == resolved_cat,
                    MemoryNode.project_id == proj_str,
                )
                dup_res = await session.execute(dup_stmt)
                existing: Any = dup_res.scalars().first()
                if existing is not None:
                    existing.timestamp = time.time()
                    existing.importance = max(float(existing.importance or 0.5), importance)
                    existing.metadata_ = {**(existing.metadata_ or {}), **meta}
                    stored_ids.append(existing.id)
                    continue

                entry_id = uuid.uuid4().hex[:16]
                db_meta = {
                    **meta,
                    "chunk_index": meta.get("chunk_index", idx) if not chunk else idx,
                    "total_chunks": len(texts),
                    "version": int(meta.get("version", 1)),
                }
                if supersedes_id:
                    db_meta["supersedes_id"] = supersedes_id
                if proj_str is not None:
                    db_meta["project_id"] = proj_str
                expires_at = (
                    datetime.now(UTC) + timedelta(seconds=max(1, ttl_seconds))
                    if ttl_seconds is not None
                    else None
                )

                if expires_at_utc is not None:
                    if expires_at_utc.tzinfo is None:
                        raise ValueError("Memory expiry must include a timezone")
                    if expires_at_utc <= datetime.now(UTC):
                        continue
                    expires_at = min(expires_at, expires_at_utc) if expires_at else expires_at_utc

                node = MemoryNode(
                    id=entry_id,
                    user_id=user_id,
                    organization_id=organization_id,
                    project_id=proj_str,
                    content=text_chunk,
                    memory_type=mt.value,
                    category=resolved_cat,
                    source_trust=source_trust,
                    content_hash=c_hash,
                    metadata_=db_meta,
                    timestamp=time.time(),
                    importance=importance,
                    expires_at=expires_at,
                    embedding=emb or None,
                )
                session.add(node)
                stored_ids.append(entry_id)

            await session.commit()

        await self._bus.publish(
            Event(
                type=EventTypes.MEMORY_STORED,
                data={
                    "memory_type": mt.value,
                    "category": resolved_cat,
                    "ids": stored_ids,
                    "user_id": user_id,
                },
                source="memory_manager",
            )
        )
        return stored_ids

    @staticmethod
    def _cosine_similarity(a: list[float], b: list[float]) -> float:
        dot = sum(x * y for x, y in zip(a, b))
        na = math.sqrt(sum(x * x for x in a))
        nb = math.sqrt(sum(x * x for x in b))
        if na == 0.0 or nb == 0.0:
            return 0.0
        return max(0.0, min(1.0, dot / (na * nb)))

    @staticmethod
    def _keyword_score(query: str, text: str) -> float:
        q_tokens = {w for w in query.lower().split() if len(w) > 2}
        if not q_tokens:
            return 0.0
        t_lower = text.lower()
        hits = sum(1 for tok in q_tokens if tok in t_lower)
        return hits / len(q_tokens)

    async def search(
        self,
        query: str,
        *,
        memory_type: MemoryType | None = None,
        category: str | None = None,
        limit: int = 5,
        min_relevance: float = 0.0,
        project_id: int | str | None = None,
        project_ids: list[str] | None = None,
        mode: str = "hybrid",
        include_expired: bool = False,
        user_id: int | None = None,
        organization_id: int | None = None,
        is_admin: bool = False,
        strict_scope: bool = False,
        knowledge_only: bool = False,
    ) -> list[SearchResult]:
        """Scoped retrieval with vector, keyword or hybrid ranking.

        ``project_ids`` is an allowlist: when present, memories from projects
        outside it never surface even if they belong to the same user.
        """
        ranking = (mode or "hybrid").strip().lower()
        if ranking not in {"hybrid", "vector", "keyword"}:
            raise ValueError("mode must be one of: hybrid, vector, keyword")
        query_vec = [] if ranking == "keyword" else (await self._embed_async([query]))[0]

        async with db_core.AsyncSessionLocal() as session:
            stmt = select(MemoryNode).where(is_document() == knowledge_only)
            if not include_expired:
                stmt = stmt.where(active_memory_filter())
            if not is_admin and user_id is not None:
                stmt = stmt.where(MemoryNode.user_id == user_id)
            elif user_id is not None:
                stmt = stmt.where(MemoryNode.user_id == user_id)
            if organization_id is not None or strict_scope:
                stmt = stmt.where(MemoryNode.organization_id == organization_id)
            if memory_type is not None:
                stmt = stmt.where(MemoryNode.memory_type == _coerce_memory_type(memory_type).value)
            if category is not None:
                stmt = stmt.where(MemoryNode.category == category.lower())
            if project_id is not None:
                stmt = stmt.where(MemoryNode.project_id == str(project_id))
            if project_ids is not None:
                stmt = stmt.where(MemoryNode.project_id.in_([str(p) for p in project_ids]))

            res = await session.execute(stmt)
            rows = res.scalars().all()

        scored: list[SearchResult] = []
        now_ts = time.time()
        q_lower = query.lower().strip()
        for row in rows:
            emb = row.embedding
            if isinstance(emb, str):
                try:
                    emb = json.loads(emb)
                except Exception:
                    emb = None
            vec_sim = self._cosine_similarity(query_vec, list(emb)) if emb is not None else 0.0
            kw_sim = self._keyword_score(query, row.content)
            phrase_bonus = (
                0.08 if len(q_lower) > 0 and q_lower in str(row.content).lower() else 0.0
            )
            age_days = max(0.0, (now_ts - float(row.timestamp or now_ts)) / 86400.0)
            recency_score = math.exp(-0.03 * age_days)
            # Hybrid reranked score combining vector similarity, lexical overlap,
            # recency & importance. Explicit modes stay pure for evaluation.
            if ranking == "vector":
                if not query_vec or emb is None:
                    continue
                combined = vec_sim
            elif ranking == "keyword" or not query_vec or emb is None:
                if kw_sim == 0 and not phrase_bonus:
                    continue
                combined = kw_sim + phrase_bonus
            else:
                combined = (
                    0.55 * vec_sim
                    + 0.25 * kw_sim
                    + 0.10 * recency_score
                    + 0.10 * float(row.importance or 0.5)
                    + phrase_bonus
                )
            combined = min(1.0, combined)
            if combined < min_relevance:
                continue
            entry = MemoryEntry(
                id=row.id,
                content=row.content,
                memory_type=_coerce_memory_type(row.memory_type),
                category=row.category or "semantic",
                user_id=row.user_id,
                organization_id=row.organization_id,
                project_id=row.project_id,
                source_trust=row.source_trust or "trusted_user",
                metadata=dict(row.metadata_ or {}),
                timestamp=row.timestamp,
                importance=float(row.importance or 0.5),
            )
            scored.append(
                SearchResult(
                    entry=entry, score=round(combined, 4), distance=round(1.0 - vec_sim, 4)
                )
            )

        scored.sort(key=lambda r: r.score, reverse=True)
        return scored[:limit]

    async def hybrid_search(
        self,
        query: str,
        *,
        limit: int = 5,
        user_id: int | None = None,
        organization_id: int | None = None,
        project_id: str | None = None,
        graph_registry: Any | None = None,
        k: int = 60,
    ) -> list[Any]:
        """Three-way RRF search combining vector, BM25/fuzzy keyword, and Graphify."""
        from jarvis.memory.hybrid import HybridRetriever

        retriever = HybridRetriever(
            memory_manager=self,
            graph_registry=graph_registry,
            k=k,
        )
        return await retriever.retrieve(
            query,
            top_k=limit,
            user_id=user_id,
            organization_id=organization_id,
            project_id=project_id,
        )

    async def get_recent(
        self,
        *,
        limit: int = 20,
        memory_type: MemoryType | None = None,
        category: str | None = None,
        user_id: int | None = None,
        organization_id: int | None = None,
        project_id: int | str | None = None,
        project_ids: list[str] | None = None,
        include_expired: bool = False,
        is_admin: bool = False,
        strict_scope: bool = False,
    ) -> list[MemoryEntry]:
        async with db_core.AsyncSessionLocal() as session:
            stmt = select(MemoryNode).where(~is_document())
            if not include_expired:
                stmt = stmt.where(active_memory_filter())
            stmt = stmt.order_by(MemoryNode.timestamp.desc()).limit(min(200, max(1, limit)))
            if not is_admin and user_id is not None:
                stmt = stmt.where(MemoryNode.user_id == user_id)
            elif user_id is not None:
                stmt = stmt.where(MemoryNode.user_id == user_id)
            if organization_id is not None or strict_scope:
                stmt = stmt.where(MemoryNode.organization_id == organization_id)
            if memory_type is not None:
                stmt = stmt.where(MemoryNode.memory_type == _coerce_memory_type(memory_type).value)
            if category is not None:
                stmt = stmt.where(MemoryNode.category == category.lower())
            if project_id is not None:
                stmt = stmt.where(MemoryNode.project_id == str(project_id))
            if project_ids is not None:
                stmt = stmt.where(MemoryNode.project_id.in_([str(p) for p in project_ids]))
            res = await session.execute(stmt)
            rows = res.scalars().all()
            return [
                MemoryEntry(
                    id=r.id,
                    content=r.content,
                    memory_type=_coerce_memory_type(r.memory_type),
                    category=r.category or "semantic",
                    user_id=r.user_id,
                    organization_id=r.organization_id,
                    project_id=r.project_id,
                    source_trust=r.source_trust or "trusted_user",
                    metadata=dict(r.metadata_ or {}),
                    timestamp=r.timestamp,
                    importance=float(r.importance or 0.5),
                )
                for r in rows
            ]

    async def update_memory(
        self,
        memory_id: str,
        new_content: str,
        *,
        user_id: int | None = None,
        is_admin: bool = False,
        organization_id: int | None = None,
        strict_scope: bool = False,
        category: str | None = None,
    ) -> bool:
        async with db_core.AsyncSessionLocal() as session:
            node: Any = await session.get(MemoryNode, memory_id)
            if node is None:
                return False
            if (not is_admin and node.user_id != user_id) or (
                (strict_scope or organization_id is not None)
                and node.organization_id != organization_id
            ):
                raise PermissionError("Cannot modify another user's memory")
            scan = scan_for_prompt_injection(new_content)
            if scan.suspicious and scan.severity == "high":
                raise PermissionError("Memory correction contains instruction-override content")
            if (node.metadata_ or {}).get("kind") == "knowledge_document":
                raise PermissionError("Edit the source file and re-index it")
            node.content = new_content
            meta = dict(node.metadata_ or {})
            meta["corrected_by"] = user_id
            meta["version"] = int(meta.get("version", 1)) + 1
            node.metadata_ = meta
            node.source_trust = "trusted_user"
            if category and category.lower() in VALID_MEMORY_CATEGORIES:
                node.category = category.lower()
            node.content_hash = _content_hash(
                node.user_id, node.category or "semantic", new_content
            )
            node.timestamp = time.time()
            vecs = await self._embed_async([new_content])
            node.embedding = vecs[0] or None
            await session.commit()
            return True

    async def delete_memory(
        self,
        memory_id: str,
        *,
        user_id: int | None = None,
        is_admin: bool = False,
        organization_id: int | None = None,
        strict_scope: bool = False,
    ) -> bool:
        async with db_core.AsyncSessionLocal() as session:
            node = await session.get(MemoryNode, memory_id)
            if node is None:
                return False
            if (not is_admin and node.user_id != user_id) or (
                (strict_scope or organization_id is not None)
                and node.organization_id != organization_id
            ):
                raise PermissionError("Cannot delete another user's memory")
            # Delete snapshot copies in the same transaction as the live row.
            snapshots = await session.scalars(
                select(MemorySnapshotRecord)
                .where(
                    MemorySnapshotRecord.user_id == node.user_id,
                )
                .with_for_update()
            )
            for snapshot in snapshots:
                snap_row: Any = snapshot
                payload = snap_row.state_payload or {}
                entries = payload.get("entries", [])
                kept = [entry for entry in entries if entry.get("id") != memory_id]
                if len(kept) != len(entries):
                    snap_row.state_payload = {**payload, "entries": kept}
                    snap_row.node_count = len(kept)
            await session.delete(node)
            await session.commit()
            return True

    async def get_stats(
        self,
        *,
        user_id: int | None = None,
        is_admin: bool = False,
        organization_id: int | None = None,
        strict_scope: bool = False,
    ) -> dict[str, Any]:
        async with db_core.AsyncSessionLocal() as session:
            stmt = (
                select(MemoryNode.category, func.count(MemoryNode.id))
                .where(active_memory_filter(), ~is_document())
                .group_by(MemoryNode.category)
            )
            if not is_admin and user_id is not None:
                stmt = stmt.where(MemoryNode.user_id == user_id)
            if strict_scope or organization_id is not None:
                stmt = stmt.where(MemoryNode.organization_id == organization_id)
            res = await session.execute(stmt)
            by_cat = {cat or "semantic": cnt for cat, cnt in res.all()}
        return {
            "total": sum(by_cat.values()),
            "by_category": by_cat,
            "categories": sorted(VALID_MEMORY_CATEGORIES),
            "working_memory_keys": len(self._working_memory),
            "conversation_buffer": len(self._conversation_buffer),
        }

    async def purge_expired(self, *, user_id: int | None = None) -> int:
        """Delete expired memories whose TTL has elapsed."""
        now_dt = datetime.now(UTC)
        async with db_core.AsyncSessionLocal() as session:
            stmt = select(MemoryNode).where(MemoryNode.expires_at.is_not(None))
            if user_id is not None:
                stmt = stmt.where(MemoryNode.user_id == user_id)
            rows = (await session.scalars(stmt)).all()
            removed = 0
            for r in rows:
                exp = (
                    r.expires_at.replace(tzinfo=UTC)
                    if r.expires_at.tzinfo is None
                    else r.expires_at
                )
                if exp <= now_dt:
                    await session.delete(r)
                    removed += 1
            if removed:
                await session.commit()
            return removed

    async def detect_contradictions(
        self,
        statement: str,
        *,
        user_id: int | None,
        organization_id: int | None = None,
        category: str | None = None,
        project_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Detect existing memories on the same topic that contain conflicting polarity or
        values."""
        candidates = await self.search(
            statement,
            user_id=user_id,
            organization_id=organization_id,
            category=category,
            project_id=project_id,
            limit=10,
            min_relevance=0.25,
            strict_scope=True,
        )
        neg_words = {"not", "never", "no", "dont", "don't", "disabled", "disable", "avoid", "stop"}
        stmt_tokens = {w.strip(".,!?").lower() for w in statement.split()}
        stmt_has_neg = bool(stmt_tokens & neg_words)
        contradictions: list[dict[str, Any]] = []
        for cand in candidates:
            if cand.entry.content.strip().lower() == statement.strip().lower():
                continue
            cand_tokens = {w.strip(".,!?").lower() for w in cand.entry.content.split()}
            cand_has_neg = bool(cand_tokens & neg_words)
            overlap = len((stmt_tokens - neg_words) & (cand_tokens - neg_words))
            if overlap >= 2 and (stmt_has_neg != cand_has_neg or cand.score >= 0.55):
                contradictions.append(
                    {
                        "memory_id": cand.entry.id,
                        "existing_content": cand.entry.content,
                        "category": cand.entry.category,
                        "similarity": cand.score,
                        "reason": "Polarity conflict"
                        if stmt_has_neg != cand_has_neg
                        else "Potential conflicting statement on same topic",
                    }
                )
        return contradictions

    async def consolidate_memories(
        self,
        *,
        user_id: int,
        organization_id: int | None = None,
        category: str = "episodic",
        project_id: str | None = None,
        max_items: int = 20,
    ) -> dict[str, Any]:
        """Consolidate older redundant memories in a category into a compressed summary with
        provenance."""
        entries = await self.get_recent(
            limit=max_items,
            category=category,
            project_id=project_id,
            user_id=user_id,
            organization_id=organization_id,
        )
        if len(entries) < 3:
            return {
                "consolidated": False,
                "reason": "Fewer than 3 memories in scope",
                "count": len(entries),
            }

        source_ids = [e.id for e in entries]
        bullets = [f"- {e.content.strip()[:200]}" for e in entries[:12]]
        summary = f"Consolidated {category} summary ({len(entries)} items):\n" + "\n".join(bullets)
        new_ids = await self.store(
            summary,
            memory_type=MemoryType.SEMANTIC,
            category=category,
            importance=0.8,
            project_id=project_id,
            user_id=user_id,
            organization_id=organization_id,
            metadata={
                "consolidated_from": source_ids,
                "compression_ratio": round(
                    len(summary) / max(1, sum(len(e.content) for e in entries)), 3
                ),
            },
            chunk=False,
        )
        return {
            "consolidated": True,
            "summary_ids": new_ids,
            "source_count": len(source_ids),
            "source_ids": source_ids,
        }

    async def compress_memories(
        self,
        *,
        user_id: int,
        organization_id: int | None = None,
        category: str = "conversation",
        project_id: str | None = None,
        max_items: int = 40,
        min_items: int = 4,
        retention_days: int = 30,
    ) -> dict[str, Any]:
        """Extractive compression that preserves provenance instead of deleting data.

        Source rows keep their content, gain ``superseded_by`` metadata and expire
        after ``retention_days``; the compressed summary is a normal memory row so
        it is retrievable and exportable like any other.
        """
        entries = await self.get_recent(
            limit=max_items,
            category=category,
            project_id=project_id,
            user_id=user_id,
            organization_id=organization_id,
        )
        if len(entries) < min_items:
            return {
                "compressed": False,
                "reason": f"Fewer than {min_items} memories in scope",
                "count": len(entries),
            }

        source_ids = [e.id for e in entries]
        bullets = [f"- [{e.id}] {e.content.strip()[:180]}" for e in entries[:20]]
        summary = f"Compressed {category} memory ({len(entries)} entries):\n" + "\n".join(bullets)
        new_ids = await self.store(
            summary,
            memory_type=MemoryType.SEMANTIC,
            category=category,
            importance=0.8,
            project_id=project_id,
            user_id=user_id,
            organization_id=organization_id,
            metadata={
                "compressed_from": source_ids,
                "compression": "extractive",
                "compression_ratio": round(
                    len(summary) / max(1, sum(len(e.content) for e in entries)), 3
                ),
            },
            chunk=False,
        )
        summary_id = new_ids[0] if new_ids else ""

        expires_at = datetime.now(UTC) + timedelta(days=max(1, retention_days))
        async with db_core.AsyncSessionLocal() as session:
            for source_id in source_ids:
                node_row: Any = await session.get(MemoryNode, source_id)
                if node_row is None:
                    continue
                meta = dict(node_row.metadata_ or {})
                meta["superseded_by"] = summary_id
                meta["compressed_at"] = time.time()
                node_row.metadata_ = meta
                node_row.expires_at = expires_at
            await session.commit()

        return {
            "compressed": True,
            "summary_ids": new_ids,
            "source_ids": source_ids,
            "source_count": len(source_ids),
            "retention_days": retention_days,
        }

    async def get_history(
        self,
        memory_id: str,
        *,
        user_id: int | None,
        is_admin: bool = False,
        organization_id: int | None = None,
        strict_scope: bool = False,
        max_depth: int = 20,
    ) -> dict[str, Any] | None:
        """Walk the recorded supersedes/compressed provenance chain for a memory."""
        async with db_core.AsyncSessionLocal() as session:
            node = await session.scalar(
                select(MemoryNode).where(
                    MemoryNode.id == memory_id, ~is_document(), active_memory_filter()
                )
            )
            if node is None:
                return None
            if (not is_admin and node.user_id != user_id) or (
                (strict_scope or organization_id is not None)
                and node.organization_id != organization_id
            ):
                raise PermissionError("Cannot read another user's memory history")

            chain: list[dict[str, Any]] = []
            current = node
            seen: set[str] = set()
            while current is not None and current.id not in seen and len(chain) < max_depth:
                seen.add(current.id)
                meta = dict(current.metadata_ or {})
                chain.append(
                    {
                        "id": current.id,
                        "content": current.content,
                        "category": current.category,
                        "version": int(meta.get("version", 1)),
                        "supersedes_id": meta.get("supersedes_id"),
                        "superseded_by": meta.get("superseded_by"),
                        "compressed_from": meta.get("compressed_from"),
                        "timestamp": current.timestamp,
                        "expires_at": (
                            current.expires_at.isoformat() if current.expires_at else None
                        ),
                    }
                )
                parent = meta.get("supersedes_id")
                if not parent:
                    break
                current = await session.scalar(
                    select(MemoryNode).where(
                        MemoryNode.id == str(parent),
                        ~is_document(),
                        MemoryNode.user_id == node.user_id,
                        MemoryNode.organization_id == node.organization_id,
                        MemoryNode.project_id == node.project_id,
                        active_memory_filter(),
                    )
                )
        return {"memory_id": memory_id, "chain": chain}

    async def export_memories(
        self,
        *,
        user_id: int | None,
        organization_id: int | None = None,
        project_id: str | None = None,
        fmt: str = "json",
        strict_scope: bool = False,
        is_admin: bool = False,
    ) -> dict[str, Any]:
        """Export scoped user/project memories in JSON or Markdown."""
        entries = await self.get_recent(
            limit=200,
            project_id=project_id,
            user_id=user_id,
            organization_id=organization_id,
            is_admin=is_admin,
            strict_scope=strict_scope,
        )
        items = [e.to_dict() for e in entries]
        if fmt.lower() == "markdown":
            lines = ["# Jarvis Scoped Memory Export", ""]
            for it in items:
                lines.append(f"- **[{it['category']}]** (`{it['id']}`): {it['content']}")
            return {"format": "markdown", "count": len(items), "content": "\n".join(lines)}
        return {"format": "json", "count": len(items), "items": items}
