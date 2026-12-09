"""Standalone database initialization and schema migration script for Jarvis OS."""

from __future__ import annotations

import asyncio

from jarvis.database import models as _models  # noqa: F401
from jarvis.database.core import engine
from jarvis.database.migrations import run_migrations


async def init_db() -> None:
    print("Initializing Jarvis OS database schema and running migrations...")
    applied = await run_migrations(engine)
    print(f"Database ready. Applied changes: {len(applied)}")


if __name__ == "__main__":
    asyncio.run(init_db())
