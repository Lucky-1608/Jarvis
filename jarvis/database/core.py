"""
Jarvis OS — Database Core (Supabase / PostgreSQL Primary).

Configures the SQLAlchemy async engine for Supabase PostgreSQL (`postgresql+asyncpg://`)
with Supavisor / PgBouncer compatibility (`statement_cache_size=0` on pooler URLs) and
SSL enforcement for hosted Supabase instances. Never silently falls back to a local
`jarvis.db` file at runtime.
"""

from __future__ import annotations

import os
from collections.abc import AsyncGenerator
from typing import Any
from urllib.parse import urlparse

from dotenv import load_dotenv
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import declarative_base

load_dotenv(".env")


def normalize_postgres_url(raw_url: str) -> str:
    """Normalize Supabase/PostgreSQL connection strings to `postgresql+asyncpg://`."""
    url = (raw_url or "").strip()
    if url.startswith("postgres://"):
        return "postgresql+asyncpg://" + url[len("postgres://") :]
    if url.startswith("postgresql://") and "+asyncpg" not in url:
        return "postgresql+asyncpg://" + url[len("postgresql://") :]
    return url


DATABASE_URL = normalize_postgres_url(
    os.getenv("JARVIS_DATABASE_URL") or os.getenv("DATABASE_URL") or ""
)
is_sqlite = DATABASE_URL.startswith("sqlite")


def _supabase_connect_args(database_url: str) -> dict[str, Any]:
    """Configure SSL and PgBouncer/Supavisor compatibility for hosted Supabase PostgreSQL."""
    if not database_url.startswith("postgresql"):
        return {}
    parsed = urlparse(database_url.replace("+asyncpg", ""))
    host = (parsed.hostname or "").lower()
    port = parsed.port
    connect_args: dict[str, Any] = {}

    is_local = host in ("localhost", "127.0.0.1", "::1", "")
    if not is_local:
        connect_args["ssl"] = "require"

    # Supabase Supavisor transaction pooler (port 6543 or *.pooler.supabase.com)
    # requires disabling asyncpg prepared statement caching.
    if port == 6543 or "pooler.supabase.com" in host or "supabase.co" in host:
        connect_args["statement_cache_size"] = 0
        connect_args["prepared_statement_cache_size"] = 0

    return connect_args


def build_async_engine(database_url: str) -> AsyncEngine:
    """Create a configured async SQLAlchemy engine for Supabase PostgreSQL."""
    normalized = normalize_postgres_url(database_url)
    if not normalized:
        raise RuntimeError(
            "JARVIS_DATABASE_URL is not configured. Set JARVIS_DATABASE_URL to your "
            "Supabase PostgreSQL connection string (postgresql+asyncpg://...)."
        )

    engine_kwargs: dict[str, Any] = {"echo": False}
    if normalized.startswith("postgresql"):
        engine_kwargs["pool_size"] = 5
        engine_kwargs["max_overflow"] = 10
        engine_kwargs["pool_pre_ping"] = True
        connect_args = _supabase_connect_args(normalized)
        if connect_args:
            engine_kwargs["connect_args"] = connect_args

    return create_async_engine(normalized, **engine_kwargs)


def _init_default_engine() -> AsyncEngine | None:
    """Initialize default engine lazily when JARVIS_DATABASE_URL and asyncpg are available."""
    if not DATABASE_URL:
        return None
    try:
        return build_async_engine(DATABASE_URL)
    except ModuleNotFoundError:
        # Allows importing models/modules in tooling environments without asyncpg installed;
        # actual DB operations require `pip install asyncpg` or explicit `configure_database()`.
        return None


engine: AsyncEngine | None = _init_default_engine()

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)

Base = declarative_base()


def configure_database(database_url: str) -> AsyncEngine:
    """Rebind module-level engine and sessionmaker (used by tests and isolated profiles)."""
    global DATABASE_URL, is_sqlite, engine, AsyncSessionLocal
    DATABASE_URL = normalize_postgres_url(database_url)
    is_sqlite = DATABASE_URL.startswith("sqlite")
    engine = build_async_engine(DATABASE_URL)
    AsyncSessionLocal = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    return engine


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Dependency for getting an async database session."""
    if engine is None:
        raise RuntimeError(
            "Database engine is not initialized. Install `asyncpg` and configure "
            "JARVIS_DATABASE_URL with your Supabase PostgreSQL connection string."
        )
    async with AsyncSessionLocal() as session:
        yield session
