"""
Jarvis OS — Deep Research & Knowledge Retrieval Engine (Theme 4).

Replaces the previous `asyncio.sleep(2)` stub with a genuine evidence-grounded
research pipeline:
1. Question decomposition into focused sub-questions
2. Multi-source retrieval across documents, scoped memory, knowledge graph, and web
3. Hybrid keyword + semantic scoring and reranking
4. Contradiction detection across retrieved sources
5. Evidence-backed claim citation binding (`[S1]`, `[S2]`, or explicit `uncertain`)
6. Persistent `ResearchSession` & `ResearchSource` records + Markdown export + follow-ups
"""

from __future__ import annotations

import re
import secrets
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import structlog
from sqlalchemy import desc, select

from jarvis.database import core as db_core
from jarvis.database.models import ResearchSession, ResearchSource
from jarvis.memory.memory_manager import MemoryManager
from jarvis.providers.base import Message
from jarvis.router.ai_router import AIRouter
from jarvis.tools.builtin.web_tools import WebSearchTool

logger = structlog.get_logger(__name__)

_NUMBER_RE = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*(%|ms|s|gb|mb|usd|\$|hours?|days?|rpm)\b", re.IGNORECASE
)
_NEGATION_RE = re.compile(r"(?i)\b(not|never|cannot|no longer|deprecated|unsupported|false)\b")


@dataclass
class RetrievedEvidence:
    source_id: str
    source_type: str  # web | document | knowledge_graph | memory
    title: str
    url_or_ref: str
    excerpt: str
    relevance_score: float
    retrieved_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "source_type": self.source_type,
            "title": self.title,
            "url_or_ref": self.url_or_ref,
            "excerpt": self.excerpt,
            "relevance_score": round(self.relevance_score, 4),
            "retrieved_at": self.retrieved_at,
        }


class ResearchEngine:
    """Evidence-backed multi-source deep research engine (zero fabricated citations)."""

    def __init__(
        self,
        router: AIRouter | None = None,
        memory: MemoryManager | None = None,
        web_search: WebSearchTool | None = None,
    ) -> None:
        self._router = router
        self._memory = memory or MemoryManager()
        self._web_search = web_search or WebSearchTool()

    @staticmethod
    def decompose_question(query: str) -> list[str]:
        """Deterministically decompose a research question into focused sub-questions."""
        clean = query.strip().rstrip("?")
        parts = [
            p.strip()
            for p in re.split(r"\b(?:and|vs\.?|versus|;)\b", clean, flags=re.IGNORECASE)
            if len(p.strip()) > 4
        ]
        subquestions: list[str] = []
        if len(parts) >= 2:
            for p in parts[:4]:
                subquestions.append(f"What factual evidence exists regarding: {p}?")
        else:
            subquestions.extend(
                [
                    f"What are the core requirements or facts about {clean}?",
                    f"What supporting documents, constraints, or dates apply to {clean}?",
                    f"Are there any conflicting reports or limitations regarding {clean}?",
                ]
            )
        return subquestions[:5]

    @staticmethod
    def _hybrid_score(query: str, text: str) -> float:
        q_words = {w for w in re.findall(r"[a-zA-Z0-9_]+", query.lower()) if len(w) > 2}
        if not q_words or not text:
            return 0.0
        t_words = set(re.findall(r"[a-zA-Z0-9_]+", text.lower()))
        overlap = len(q_words & t_words) / len(q_words)
        density = min(1.0, sum(text.lower().count(w) for w in q_words) / (len(q_words) * 3.0))
        return round(0.7 * overlap + 0.3 * density, 4)

    @staticmethod
    def detect_contradictions(sources: list[RetrievedEvidence]) -> list[dict[str, Any]]:
        """Detect numeric discrepancies or polarity conflicts across distinct sources."""
        contradictions: list[dict[str, Any]] = []
        for i in range(len(sources)):
            for j in range(i + 1, len(sources)):
                s1, s2 = sources[i], sources[j]
                if s1.source_id == s2.source_id:
                    continue
                # Check shared topic words
                w1 = {w for w in re.findall(r"[a-z]{4,}", s1.excerpt.lower())}
                w2 = {w for w in re.findall(r"[a-z]{4,}", s2.excerpt.lower())}
                shared = w1 & w2
                if len(shared) < 2:
                    continue

                # Numeric contradiction with same unit (collect all distinct values per unit)
                nums1: dict[str, set[str]] = {}
                for val, unit in _NUMBER_RE.findall(s1.excerpt):
                    nums1.setdefault(unit.lower(), set()).add(val)
                nums2: dict[str, set[str]] = {}
                for val, unit in _NUMBER_RE.findall(s2.excerpt):
                    nums2.setdefault(unit.lower(), set()).add(val)
                for unit in set(nums1) & set(nums2):
                    if nums1[unit] != nums2[unit]:
                        v1 = ", ".join(sorted(nums1[unit]))
                        v2 = ", ".join(sorted(nums2[unit]))
                        contradictions.append(
                            {
                                "type": "numeric_discrepancy",
                                "unit": unit,
                                "source_a": s1.source_id,
                                "value_a": f"{v1} {unit}",
                                "source_b": s2.source_id,
                                "value_b": f"{v2} {unit}",
                                "summary": (
                                    f"[{s1.source_id}] reports {v1} {unit}, whereas "
                                    f"[{s2.source_id}] reports {v2} {unit}."
                                ),
                            }
                        )
                        break

                # Polarity conflict
                neg1 = bool(_NEGATION_RE.search(s1.excerpt))
                neg2 = bool(_NEGATION_RE.search(s2.excerpt))
                if neg1 != neg2 and len(shared) >= 4:
                    contradictions.append(
                        {
                            "type": "polarity_conflict",
                            "source_a": s1.source_id,
                            "source_b": s2.source_id,
                            "shared_terms": sorted(shared)[:5],
                            "summary": (
                                f"[{s1.source_id}] and [{s2.source_id}] express conflicting "
                                f"polarity on {', '.join(sorted(shared)[:4])}."
                            ),
                        }
                    )
        return contradictions[:10]

    async def deep_research(
        self,
        topic: str,
        *,
        documents: list[dict[str, str]] | None = None,
        enable_web: bool = True,
        user_id: int | None = None,
        organization_id: int | None = None,
        follow_up_session_id: str | None = None,
        graph: Any | None = None,
        project_id: str | None = None,
        enable_synthesis: bool = True,
    ) -> dict[str, Any]:
        """Run multi-source deep research and persist session + sources + cited Markdown report."""
        subquestions = self.decompose_question(topic)
        raw_sources: list[RetrievedEvidence] = []

        # 1. Source type A: Provided / uploaded documents
        for idx, doc in enumerate(documents or []):
            text = str(doc.get("content") or "").strip()
            if not text:
                continue
            title = str(doc.get("title") or f"Document {idx + 1}")
            ref = str(doc.get("ref") or f"doc://{title}")
            score = max(0.25, self._hybrid_score(topic, text))
            raw_sources.append(
                RetrievedEvidence(
                    source_id="",
                    source_type="document",
                    title=title,
                    url_or_ref=ref,
                    excerpt=text[:1200],
                    relevance_score=score,
                )
            )

        # 2. Source type B: User-scoped Memory (hybrid semantic + lexical)
        try:
            mem_hits = await self._memory.search(
                topic,
                limit=5,
                min_relevance=0.15,
                strict_scope=True,
                project_id=project_id,
                user_id=user_id,
                organization_id=organization_id,
            )
            for hit in mem_hits:
                raw_sources.append(
                    RetrievedEvidence(
                        source_id="",
                        source_type="memory",
                        title=f"Memory ({hit.entry.category})",
                        url_or_ref=f"memory://{hit.entry.id}",
                        excerpt=hit.entry.content[:800],
                        relevance_score=hit.score,
                    )
                )
        except Exception as exc:
            logger.debug("research.memory_retrieval_skipped", error=str(exc))

        # Graph access is opt-in and requires a project authorized by the caller.
        if graph is not None and project_id and graph.is_available():
            for ent in graph.search_entities(topic, limit=3):
                raw_sources.append(
                    RetrievedEvidence(
                        source_id="",
                        source_type="knowledge_graph",
                        title=f"KG:{project_id}/{ent['label']}",
                        url_or_ref=f"graphify://{project_id}/{ent['id']}",
                        excerpt=str(ent)[:600],
                        relevance_score=float(ent["score"]) / 100.0,
                    )
                )

        # 4. Source type D: Live Web Search (SSRF-guarded)
        if enable_web:
            try:
                web_res = await self._web_search.execute(query=topic, max_results=4)
                if web_res.success:
                    web_output = web_res.output
                    web_items = (
                        web_output.get("results", [])
                        if isinstance(web_output, dict)
                        else web_output
                    )
                    if not isinstance(web_items, list):
                        web_items = []
                    for item in web_items[:4]:
                        if not isinstance(item, dict):
                            continue
                        snippet = str(
                            item.get("snippet") or item.get("body") or item.get("title") or ""
                        )
                        url = str(item.get("url") or item.get("href") or "")
                        title = str(item.get("title") or url or "Web Result")
                        if snippet:
                            raw_sources.append(
                                RetrievedEvidence(
                                    source_id="",
                                    source_type="web",
                                    title=title,
                                    url_or_ref=url,
                                    excerpt=snippet[:900],
                                    relevance_score=max(0.3, self._hybrid_score(topic, snippet)),
                                )
                            )
            except Exception as exc:
                logger.debug("research.web_retrieval_skipped", error=str(exc))

        # Rerank by hybrid relevance and assign deterministic citation IDs [S1..Sn]
        raw_sources.sort(key=lambda s: s.relevance_score, reverse=True)
        ranked = raw_sources[:12]
        for idx, src in enumerate(ranked, start=1):
            src.source_id = f"S{idx}"

        contradictions = self.detect_contradictions(ranked)
        claims = self._build_grounded_claims(topic, ranked)
        report_md = await self._render_report(
            topic,
            subquestions,
            ranked,
            claims,
            contradictions,
            enable_synthesis=enable_synthesis,
        )

        session_id = f"res_{secrets.token_hex(6)}"
        source_types = sorted({s.source_type for s in ranked})
        async with db_core.AsyncSessionLocal() as db:
            db.add(
                ResearchSession(
                    id=session_id,
                    user_id=user_id,
                    organization_id=organization_id,
                    query=topic,
                    subquestions=subquestions,
                    report_markdown=report_md,
                    claims=claims,
                    contradictions=contradictions,
                    status="completed",
                )
            )
            for s in ranked:
                db.add(
                    ResearchSource(
                        id=f"{session_id}_{s.source_id}",
                        session_id=session_id,
                        source_type=s.source_type,
                        title=s.title[:250],
                        url_or_ref=s.url_or_ref[:500],
                        excerpt=s.excerpt,
                        relevance_score=s.relevance_score,
                    )
                )
            await db.commit()

        return {
            "session_id": session_id,
            "query": topic,
            "subquestions": subquestions,
            "source_types": source_types,
            "sources": [s.to_dict() for s in ranked],
            "claims": claims,
            "contradictions": contradictions,
            "report_markdown": report_md,
            "follow_up_suggestions": [
                "Compare evidence reliability across "
                f"{', '.join(source_types) or 'additional sources'}",
                f"Investigate unresolved contradictions for '{topic[:60]}'",
            ],
        }

    @staticmethod
    def _build_grounded_claims(
        topic: str, sources: list[RetrievedEvidence]
    ) -> list[dict[str, Any]]:
        if not sources:
            return [
                {
                    "claim": f"No verified evidence was retrieved for '{topic}'.",
                    "citations": [],
                    "confidence": "uncertain",
                }
            ]
        claims: list[dict[str, Any]] = []
        for s in sources[:6]:
            first_sentence = s.excerpt.split(".")[0].strip()
            if not first_sentence:
                continue
            claims.append(
                {
                    "claim": f"{first_sentence}.",
                    "citations": [s.source_id],
                    "source_type": s.source_type,
                    "confidence": "grounded" if s.relevance_score >= 0.35 else "uncertain",
                }
            )
        return claims

    async def _render_report(
        self,
        topic: str,
        subquestions: list[str],
        sources: list[RetrievedEvidence],
        claims: list[dict[str, Any]],
        contradictions: list[dict[str, Any]],
        *,
        enable_synthesis: bool = True,
    ) -> str:
        # Optional LLM executive synthesis strictly constrained to provided [S1..Sn] IDs
        synthesis = ""
        if enable_synthesis and self._router and sources:
            try:
                src_block = "\n".join(
                    f"[{s.source_id}] ({s.source_type}) {s.title} ({s.url_or_ref}): "
                    f"{s.excerpt[:350]}"
                    for s in sources[:8]
                )
                resp = await self._router.chat(
                    [
                        Message(
                            role="system",
                            content=(
                                "Write a concise executive synthesis using ONLY the "
                                "provided sources. "
                                "Cite every factual claim inline with [S1], [S2], etc. "
                                "Never fabricate citations. "
                                "Mark unsupported points explicitly as uncertain."
                            ),
                        ),
                        Message(role="user", content=f"Topic: {topic}\n\nSources:\n{src_block}"),
                    ],
                    temperature=0.1,
                    max_tokens=600,
                    capability="reasoning",
                )
                known = {s.source_id for s in sources[:8]}
                candidate = (resp.content or "").strip()
                # Discard the entire optional synthesis if any line lacks a resolvable
                # source. Keep the extractive claims and retrieved excerpts intact.
                citations = [
                    re.findall(r"\[([^\]]+)\]", line)
                    for line in candidate.splitlines()
                    if line.strip()
                ]
                if citations and all(ids and set(ids) <= known for ids in citations):
                    synthesis = candidate
            except Exception as exc:
                logger.warning("research.synthesis_unavailable", error_type=type(exc).__name__)

        lines = [f"# Research Report: {topic}", ""]
        lines.append("## Sub-Questions")
        for sq in subquestions:
            lines.append(f"- {sq}")
        lines.append("")

        if synthesis:
            lines.append("## Executive Synthesis")
            lines.append(synthesis)
            lines.append("")

        lines.append("## Grounded Claims & Evidence")
        for c in claims:
            cites = " ".join(f"[{cid}]" for cid in c["citations"]) or "[UNCERTAIN]"
            lines.append(f"- {c['claim']} {cites} *(status: {c['confidence']})*")
        lines.append("")

        if contradictions:
            lines.append("## Contradictions & Discrepancies")
            for con in contradictions:
                lines.append(f"- **{con['type']}**: {con['summary']}")
            lines.append("")

        lines.append("## Sources")
        if not sources:
            lines.append("- No sources retrieved.")
        else:
            for s in sources:
                lines.append(
                    f"- **[{s.source_id}]** `{s.source_type}` — **{s.title}** ({s.url_or_ref}) "
                    f"| score={s.relevance_score:.2f} | retrieved={s.retrieved_at}"
                )
        return "\n".join(lines)

    async def list_sessions(
        self,
        *,
        user_id: int | None = None,
        is_admin: bool = False,
        organization_id: int | None = None,
        limit: int = 30,
    ) -> list[dict[str, Any]]:
        async with db_core.AsyncSessionLocal() as db:
            stmt = (
                select(ResearchSession)
                .order_by(desc(ResearchSession.created_at))
                .limit(min(100, limit))
            )
            stmt = stmt.where(
                ResearchSession.user_id == user_id,
                ResearchSession.organization_id == organization_id,
            )
            res = await db.execute(stmt)
            rows = res.scalars().all()
            return [
                {
                    "session_id": r.id,
                    "query": r.query,
                    "subquestions": r.subquestions,
                    "claims_count": len(r.claims or []),
                    "contradictions_count": len(r.contradictions or []),
                    "status": r.status,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in rows
            ]

    async def get_session(
        self,
        session_id: str,
        *,
        user_id: int | None = None,
        organization_id: int | None = None,
    ) -> dict[str, Any] | None:
        async with db_core.AsyncSessionLocal() as db:
            rec = await db.get(ResearchSession, session_id)
            if rec is None or rec.user_id != user_id or rec.organization_id != organization_id:
                return None
            src_res = await db.execute(
                select(ResearchSource).where(ResearchSource.session_id == session_id)
            )
            sources = src_res.scalars().all()
            return {
                "session_id": rec.id,
                "query": rec.query,
                "subquestions": rec.subquestions,
                "claims": rec.claims,
                "contradictions": rec.contradictions,
                "report_markdown": rec.report_markdown,
                "sources": [
                    {
                        "source_id": s.id.split("_")[-1],
                        "source_type": s.source_type,
                        "title": s.title,
                        "url_or_ref": s.url_or_ref,
                        "excerpt": s.excerpt,
                        "relevance_score": s.relevance_score,
                        "retrieved_at": s.retrieved_at.isoformat() if s.retrieved_at else None,
                    }
                    for s in sources
                ],
            }
