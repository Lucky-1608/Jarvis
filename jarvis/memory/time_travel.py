"""
Jarvis OS — Time-Travel Memory Snapshots.

Supports creating versioned snapshots of user/project memory and recorded state,
listing historical checkpoints, and reconstructing/restoring a prior snapshot.
"""

from __future__ import annotations

import secrets
import time
from typing import Any

import structlog
from sqlalchemy import desc, func, select

from jarvis.database import core as db_core
from jarvis.database.models import MemoryNode, MemorySnapshotRecord
from jarvis.memory.memory_manager import active_memory_filter

logger = structlog.get_logger(__name__)


class TimeTravelMemory:
    """Versioned memory snapshots and historical state reconstruction."""

    async def create_snapshot(
        self,
        *,
        user_id: int,
        organization_id: int | None = None,
        project_id: str | None = None,
        label: str = "Checkpoint",
    ) -> dict[str, Any]:
        async with db_core.AsyncSessionLocal() as db:
            stmt = select(MemoryNode).where(
                MemoryNode.user_id == user_id, active_memory_filter()
            )
            if organization_id is not None:
                stmt = stmt.where(MemoryNode.organization_id == organization_id)
            if project_id is not None:
                stmt = stmt.where(MemoryNode.project_id == project_id)
            nodes = (await db.scalars(stmt.order_by(MemoryNode.timestamp.asc()))).all()

            ver_stmt = select(func.max(MemorySnapshotRecord.version)).where(
                MemorySnapshotRecord.user_id == user_id,
                MemorySnapshotRecord.project_id == project_id,
            )
            prev_ver = (await db.scalar(ver_stmt)) or 0
            version = int(prev_ver) + 1

            entries = [
                {
                    "id": n.id,
                    "content": n.content,
                    "memory_type": n.memory_type,
                    "category": n.category,
                    "project_id": n.project_id,
                    "source_trust": n.source_trust,
                    "importance": float(n.importance or 0.5),
                    "metadata": n.metadata_ or {},
                    "timestamp": n.timestamp,
                }
                for n in nodes
            ]
            snap_id = f"snap_{secrets.token_hex(8)}"
            rec = MemorySnapshotRecord(
                id=snap_id,
                user_id=user_id,
                organization_id=organization_id,
                project_id=project_id,
                label=label[:200],
                version=version,
                node_count=len(entries),
                state_payload={"entries": entries, "captured_at": time.time()},
            )
            db.add(rec)
            await db.commit()

        return {
            "id": snap_id,
            "label": label,
            "version": version,
            "project_id": project_id,
            "node_count": len(entries),
        }

    async def list_snapshots(
        self,
        *,
        user_id: int,
        organization_id: int | None = None,
        project_id: str | None = None,
        limit: int = 30,
    ) -> list[dict[str, Any]]:
        async with db_core.AsyncSessionLocal() as db:
            stmt = select(MemorySnapshotRecord).where(MemorySnapshotRecord.user_id == user_id)
            if organization_id is not None:
                stmt = stmt.where(MemorySnapshotRecord.organization_id == organization_id)
            if project_id is not None:
                stmt = stmt.where(MemorySnapshotRecord.project_id == project_id)
            stmt = stmt.order_by(desc(MemorySnapshotRecord.created_at)).limit(
                min(100, max(1, limit))
            )
            rows = (await db.scalars(stmt)).all()
        return [
            {
                "id": r.id,
                "label": r.label,
                "version": r.version,
                "project_id": r.project_id,
                "node_count": r.node_count,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]

    async def get_snapshot(self, snapshot_id: str, *, user_id: int) -> dict[str, Any] | None:
        async with db_core.AsyncSessionLocal() as db:
            rec = await db.get(MemorySnapshotRecord, snapshot_id)
            if rec is None or rec.user_id != user_id:
                return None
            return {
                "id": rec.id,
                "label": rec.label,
                "version": rec.version,
                "project_id": rec.project_id,
                "node_count": rec.node_count,
                "state_payload": rec.state_payload or {},
                "created_at": rec.created_at.isoformat() if rec.created_at else None,
            }

    async def restore_snapshot(
        self,
        snapshot_id: str,
        *,
        user_id: int,
        memory_manager: Any,
    ) -> dict[str, Any]:
        """Reconstruct recorded memory state from a versioned snapshot without silent data loss."""
        snap = await self.get_snapshot(snapshot_id, user_id=user_id)
        if snap is None:
            raise KeyError(f"Snapshot '{snapshot_id}' not found")
        entries = list((snap.get("state_payload") or {}).get("entries") or [])
        restored = 0
        for item in entries:
            ids = await memory_manager.store(
                content=item["content"],
                memory_type=item.get("memory_type", "semantic"),
                category=item.get("category", "semantic"),
                importance=float(item.get("importance", 0.5)),
                project_id=item.get("project_id"),
                user_id=user_id,
                metadata={**(item.get("metadata") or {}), "restored_from_snapshot": snapshot_id},
                source_trust="trusted_user",
                chunk=False,
            )
            if ids:
                restored += 1
        return {
            "snapshot_id": snapshot_id,
            "version": snap["version"],
            "entries_in_snapshot": len(entries),
            "restored_count": restored,
        }


time_travel_memory = TimeTravelMemory()
