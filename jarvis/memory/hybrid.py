"""
Jarvis OS — Hybrid Retrieval with Reciprocal Rank Fusion (RRF).

Combines ranked results across three complementary retrievers:
1. Dense vector retrieval (embeddings / pgvector via ``MemoryManager``)
2. Sparse keyword + fuzzy retrieval (BM25 + optional ``rapidfuzz``)
3. ``Graphify`` knowledge graph entity/community retrieval

Fuses rankings via ``RRF_score(d) = sum(weight_i / (k + rank_i + 1))`` so
heterogeneous score scales merge cleanly without score calibration fragility.
"""

from __future__ import annotations

import asyncio
import math
import re
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

import structlog

from jarvis.events.bus import Event, EventTypes, get_event_bus

logger = structlog.get_logger(__name__)

_TOKEN_RE = re.compile(r"[a-z0-9]+")


@dataclass
class RetrievalResult:
    """Normalized retrieval hit used as input/output for RRF fusion."""

    content: str
    score: float = 0.0
    source: str = ""
    doc_id: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


def _norm_key(result: RetrievalResult) -> str:
    if result.doc_id:
        return f"id:{result.doc_id}"
    return "txt:" + " ".join(result.content.strip().lower().split())


def reciprocal_rank_fusion(
    ranked_lists: list[list[RetrievalResult]],
    *,
    k: int = 60,
    weights: list[float] | None = None,
) -> list[RetrievalResult]:
    """Fuse multiple ranked result lists using Reciprocal Rank Fusion.

    ``RRF_score(d) = sum(weight_i / (k + rank_i + 1))``
    """
    if not ranked_lists:
        return []
    if weights is None:
        weights = [1.0] * len(ranked_lists)
    if len(weights) != len(ranked_lists):
        raise ValueError("weights length must match ranked_lists length")

    scores: dict[str, float] = {}
    best_result: dict[str, RetrievalResult] = {}
    sources_map: dict[str, list[str]] = {}

    for weight, results in zip(weights, ranked_lists):
        if weight <= 0:
            continue
        seen_in_list: set[str] = set()
        for rank, result in enumerate(results):
            key = _norm_key(result)
            if key in seen_in_list:
                continue
            seen_in_list.add(key)
            scores[key] = scores.get(key, 0.0) + (float(weight) / (k + rank + 1))
            if key not in best_result or result.score > best_result[key].score:
                best_result[key] = result
            if result.source:
                src_list = sources_map.setdefault(key, [])
                if result.source not in src_list:
                    src_list.append(result.source)

    fused: list[RetrievalResult] = []
    for key, fused_score in sorted(scores.items(), key=lambda pair: pair[1], reverse=True):
        orig = best_result[key]
        meta = dict(orig.metadata)
        if key in sources_map:
            meta["rrf_sources"] = sources_map[key]
        fused.append(
            RetrievalResult(
                content=orig.content,
                score=fused_score,
                source=orig.source,
                doc_id=orig.doc_id,
                metadata=meta,
            )
        )
    return fused


def bm25_fuzzy_rank(
    query: str,
    documents: list[RetrievalResult],
    *,
    top_k: int = 10,
    k1: float = 1.5,
    b: float = 0.75,
) -> list[RetrievalResult]:
    """Score *documents* with Okapi BM25 plus optional ``rapidfuzz`` fuzzy boost."""
    if not query or not documents:
        return []

    q_tokens = _TOKEN_RE.findall(query.lower())
    if not q_tokens:
        return []

    doc_tokens = [_TOKEN_RE.findall(d.content.lower()) for d in documents]
    n_docs = len(documents)
    avgdl = sum(len(toks) for toks in doc_tokens) / max(1, n_docs)
    df: Counter[str] = Counter()
    for toks in doc_tokens:
        for tok in set(toks):
            df[tok] += 1

    fuzz_ratio: Callable[[str, str], float] | None = None
    try:
        from rapidfuzz import fuzz

        fuzz_ratio = fuzz.partial_ratio
    except ImportError:
        fuzz_ratio = None

    q_lower = query.lower().strip()
    scored: list[RetrievalResult] = []
    for doc, toks in zip(documents, doc_tokens):
        if not toks:
            continue
        tf = Counter(toks)
        dl = len(toks)
        bm25 = 0.0
        for tok in q_tokens:
            freq = tf.get(tok, 0)
            if freq == 0:
                continue
            idf = math.log(1.0 + (n_docs - df[tok] + 0.5) / (df[tok] + 0.5))
            bm25 += idf * (freq * (k1 + 1.0)) / (freq + k1 * (1.0 - b + b * dl / max(1.0, avgdl)))

        fuzzy_bonus = 0.0
        if fuzz_ratio is not None:
            ratio = float(fuzz_ratio(q_lower, doc.content.lower()[:500])) / 100.0
            if ratio >= 0.65:
                fuzzy_bonus = 0.25 * ratio

        total = bm25 + fuzzy_bonus
        if total > 0.0:
            scored.append(
                RetrievalResult(
                    content=doc.content,
                    score=round(total, 4),
                    source="keyword",
                    doc_id=doc.doc_id,
                    metadata=dict(doc.metadata),
                )
            )

    scored.sort(key=lambda r: r.score, reverse=True)
    return scored[:top_k]


RetrieverFn = Callable[[str, int], Awaitable[list[RetrievalResult]]]


class HybridRetriever:
    """Three-way RRF retriever fusing vector, keyword/fuzzy, and Graphify results."""

    def __init__(
        self,
        *,
        memory_manager: Any | None = None,
        graph_registry: Any | None = None,
        vector_fn: RetrieverFn | None = None,
        keyword_fn: RetrieverFn | None = None,
        graph_fn: RetrieverFn | None = None,
        k: int = 60,
        weights: tuple[float, float, float] = (1.0, 0.9, 0.8),
    ) -> None:
        self._memory = memory_manager
        self._graph_registry = graph_registry
        self._vector_fn = vector_fn
        self._keyword_fn = keyword_fn
        self._graph_fn = graph_fn
        self._k = k
        self._weights = list(weights)
        self._bus = get_event_bus()

    async def _default_vector(
        self,
        query: str,
        top_k: int,
        *,
        user_id: int | None,
        organization_id: int | None,
        project_id: str | None,
    ) -> list[RetrievalResult]:
        if self._memory is None:
            return []
        hits = await self._memory.search(
            query,
            limit=top_k,
            mode="vector",
            user_id=user_id,
            organization_id=organization_id,
            project_id=project_id,
            strict_scope=user_id is not None,
        )
        return [
            RetrievalResult(
                content=h.entry.content,
                score=float(h.score),
                source="vector",
                doc_id=h.entry.id,
                metadata={"category": h.entry.category, **h.entry.metadata},
            )
            for h in hits
        ]

    async def _default_keyword(
        self,
        query: str,
        top_k: int,
        *,
        user_id: int | None,
        organization_id: int | None,
        project_id: str | None,
    ) -> list[RetrievalResult]:
        if self._memory is None:
            return []
        hits = await self._memory.search(
            query,
            limit=top_k,
            mode="keyword",
            user_id=user_id,
            organization_id=organization_id,
            project_id=project_id,
            strict_scope=user_id is not None,
        )
        raw_docs = [
            RetrievalResult(
                content=h.entry.content,
                score=float(h.score),
                source="keyword",
                doc_id=h.entry.id,
                metadata={"category": h.entry.category, **h.entry.metadata},
            )
            for h in hits
        ]
        reranked = bm25_fuzzy_rank(query, raw_docs, top_k=top_k)
        return reranked or raw_docs

    async def _default_graph(
        self,
        query: str,
        top_k: int,
        *,
        project_id: str | None,
    ) -> list[RetrievalResult]:
        if self._graph_registry is None:
            return []
        try:
            if hasattr(self._graph_registry, "search_nodes"):
                nodes = await self._graph_registry.search_nodes(
                    query, project_id=project_id, limit=top_k
                )
            elif hasattr(self._graph_registry, "query"):
                nodes = await self._graph_registry.query(query, limit=top_k)
            else:
                return []
            out: list[RetrievalResult] = []
            for idx, node in enumerate(nodes or []):
                if isinstance(node, dict):
                    label = str(node.get("label") or node.get("name") or node.get("id") or "")
                    summary = str(node.get("summary") or node.get("content") or label)
                    if summary:
                        out.append(
                            RetrievalResult(
                                content=summary,
                                score=float(node.get("score", 1.0 / (idx + 1))),
                                source="graphify",
                                doc_id=str(node.get("id") or ""),
                                metadata={k: v for k, v in node.items() if k != "content"},
                            )
                        )
            return out[:top_k]
        except Exception as exc:
            logger.debug("hybrid_retriever.graph_skipped", error=str(exc))
            return []

    async def retrieve(
        self,
        query: str,
        *,
        top_k: int = 5,
        user_id: int | None = None,
        organization_id: int | None = None,
        project_id: str | None = None,
    ) -> list[RetrievalResult]:
        """Run vector, keyword/fuzzy, and Graphify retrievers in parallel and fuse via RRF."""
        fetch_k = max(top_k * 3, 10)

        async def _safe(coro: Awaitable[list[RetrievalResult]]) -> list[RetrievalResult]:
            try:
                return await coro
            except Exception as exc:
                logger.debug("hybrid_retriever.sub_retriever_failed", error=str(exc))
                return []

        vec_coro = (
            self._vector_fn(query, fetch_k)
            if self._vector_fn is not None
            else self._default_vector(
                query,
                fetch_k,
                user_id=user_id,
                organization_id=organization_id,
                project_id=project_id,
            )
        )
        kw_coro = (
            self._keyword_fn(query, fetch_k)
            if self._keyword_fn is not None
            else self._default_keyword(
                query,
                fetch_k,
                user_id=user_id,
                organization_id=organization_id,
                project_id=project_id,
            )
        )
        graph_coro = (
            self._graph_fn(query, fetch_k)
            if self._graph_fn is not None
            else self._default_graph(query, fetch_k, project_id=project_id)
        )

        vec_hits, kw_hits, graph_hits = await asyncio.gather(
            _safe(vec_coro), _safe(kw_coro), _safe(graph_coro)
        )

        fused = reciprocal_rank_fusion(
            [vec_hits, kw_hits, graph_hits],
            k=self._k,
            weights=self._weights,
        )[:top_k]

        await self._bus.publish(
            Event(
                type=EventTypes.MEMORY_RETRIEVED,
                user_id=user_id,
                organization_id=organization_id,
                source="hybrid_retriever",
                data={
                    "backend": "hybrid_rrf",
                    "query": query[:200],
                    "num_results": len(fused),
                    "counts": {
                        "vector": len(vec_hits),
                        "keyword": len(kw_hits),
                        "graphify": len(graph_hits),
                    },
                },
            )
        )
        return fused


__all__ = [
    "HybridRetriever",
    "RetrievalResult",
    "bm25_fuzzy_rank",
    "reciprocal_rank_fusion",
]
