"""
Jarvis OS — Opt-In Personal Digital Twin Service.

Maintains an explicit, user-editable model of preferences, working hours,
coding conventions, communication preferences, and routines. Never infers
sensitive personal characteristics without explicit user input.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select

from jarvis.database import core as db_core
from jarvis.database.models import DigitalTwinProfile


class DigitalTwinService:
    """Explicit opt-in personal preference and routine profile."""

    async def get_profile(self, *, user_id: int) -> dict[str, Any]:
        async with db_core.AsyncSessionLocal() as db:
            row = await db.scalar(
                select(DigitalTwinProfile).where(DigitalTwinProfile.user_id == user_id)
            )
            if row is None:
                return {
                    "user_id": user_id,
                    "opt_in_enabled": False,
                    "display_name": "",
                    "working_hours": {},
                    "communication_preferences": {},
                    "coding_conventions": {},
                    "routines": [],
                }
            return {
                "user_id": row.user_id,
                "opt_in_enabled": bool(row.opt_in_enabled),
                "display_name": row.display_name or "",
                "working_hours": row.working_hours or {},
                "communication_preferences": row.communication_preferences or {},
                "coding_conventions": row.coding_conventions or {},
                "routines": row.routines or [],
                "updated_at": row.updated_at.isoformat() if row.updated_at else None,
            }

    async def upsert_profile(
        self,
        *,
        user_id: int,
        organization_id: int | None = None,
        opt_in_enabled: bool | None = None,
        display_name: str | None = None,
        working_hours: dict[str, Any] | None = None,
        communication_preferences: dict[str, Any] | None = None,
        coding_conventions: dict[str, Any] | None = None,
        routines: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        async with db_core.AsyncSessionLocal() as db:
            row = await db.scalar(
                select(DigitalTwinProfile).where(DigitalTwinProfile.user_id == user_id)
            )
            if row is None:
                row = DigitalTwinProfile(
                    user_id=user_id,
                    organization_id=organization_id,
                    opt_in_enabled=bool(opt_in_enabled) if opt_in_enabled is not None else False,
                    display_name=(display_name or "")[:120],
                    working_hours=working_hours or {},
                    communication_preferences=communication_preferences or {},
                    coding_conventions=coding_conventions or {},
                    routines=routines or [],
                )
                db.add(row)
            else:
                if opt_in_enabled is not None:
                    row.opt_in_enabled = bool(opt_in_enabled)
                if display_name is not None:
                    row.display_name = display_name[:120]
                if working_hours is not None:
                    row.working_hours = working_hours
                if communication_preferences is not None:
                    row.communication_preferences = communication_preferences
                if coding_conventions is not None:
                    row.coding_conventions = coding_conventions
                if routines is not None:
                    row.routines = routines
            await db.commit()
        return await self.get_profile(user_id=user_id)

    async def delete_profile(self, *, user_id: int) -> bool:
        async with db_core.AsyncSessionLocal() as db:
            row = await db.scalar(
                select(DigitalTwinProfile).where(DigitalTwinProfile.user_id == user_id)
            )
            if row is None:
                return False
            await db.delete(row)
            await db.commit()
            return True


digital_twin_service = DigitalTwinService()
