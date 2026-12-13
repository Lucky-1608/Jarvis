"""
Jarvis OS — Database Schema Migration Runner (PostgreSQL & SQLite Safe).

Supports both Alembic migrations (`alembic upgrade head`) and safe, idempotent
additive upgrades via SQLAlchemy inspection so existing PostgreSQL (6-table
baseline) and SQLite databases upgrade cleanly without destructive drops or
NULL-constraint failures on populated tables.
"""

from __future__ import annotations

from datetime import UTC, datetime

import structlog
from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import AsyncEngine

from jarvis.database import models as _models  # noqa: F401 — ensure all ORM tables are registered
from jarvis.database.core import Base

logger = structlog.get_logger(__name__)

BASELINE_SCHEMA_REVISION = "0001_baseline_legacy_schema"
PLATFORM_SCHEMA_REVISION = "0002_platform_29_tables_and_additive_upgrade"
CURRENT_SCHEMA_REVISION = "0003_unified_workflow_runtime"

# Safe, strictly widening PostgreSQL type changes from the 6-table baseline to the 29-table target
_PG_SAFE_WIDENINGS: list[tuple[str, str, str, int | None]] = [
    ("users", "username", "VARCHAR(80)", 80),
    ("users", "role", "VARCHAR(32)", 32),
    ("projects", "name", "VARCHAR(120)", 120),
    ("audit_logs", "action", "VARCHAR(120)", 120),
    ("oauth_accounts", "account_id", "VARCHAR(120)", 120),
    ("oauth_accounts", "access_token", "TEXT", None),
    ("oauth_accounts", "refresh_token", "TEXT", None),
    ("oauth_accounts", "scopes", "TEXT", None),
    ("memory_nodes", "id", "VARCHAR(64)", 64),
]


def _default_sql_for_column(col, dialect: str) -> str:
    """Build a safe SQL DEFAULT clause for newly added columns on populated tables."""
    if col.default is not None and getattr(col.default, "is_scalar", False):
        default_val = col.default.arg
        if isinstance(default_val, bool):
            if dialect == "postgresql":
                return " DEFAULT TRUE" if default_val else " DEFAULT FALSE"
            return f" DEFAULT {1 if default_val else 0}"
        if isinstance(default_val, (int, float)):
            return f" DEFAULT {default_val}"
        if isinstance(default_val, str):
            safe_default = default_val.replace("'", "''")
            return f" DEFAULT '{safe_default}'"
    if col.server_default is not None and dialect == "postgresql":
        # PostgreSQL supports non-constant DEFAULT CURRENT_TIMESTAMP in ALTER TABLE ADD COLUMN;
        # SQLite does not.
        arg_text = str(getattr(col.server_default, "arg", "")).lower()
        if "now" in arg_text or "current_timestamp" in arg_text:
            return " DEFAULT CURRENT_TIMESTAMP"
    return ""


def _apply_safe_backfills(sync_conn, existing_tables: set[str], dialect: str) -> list[str]:
    """Backfill legacy NULL rows on pre-existing tables before enforcing NOT NULL."""
    applied: list[str] = []
    true_lit = "TRUE" if dialect == "postgresql" else "1"

    backfills: list[tuple[str, str, str]] = [
        ("users", "users.role_backfill", "UPDATE users SET role = 'user' WHERE role IS NULL"),
        (
            "users",
            "users.is_active_backfill",
            f"UPDATE users SET is_active = {true_lit} WHERE is_active IS NULL",
        ),
        (
            "users",
            "users.memory_retention_backfill",
            f"UPDATE users SET memory_retention_enabled = {true_lit} WHERE "
            "memory_retention_enabled IS NULL",
        ),
        (
            "projects",
            "projects.description_backfill",
            "UPDATE projects SET description = '' WHERE description IS NULL",
        ),
        (
            "audit_logs",
            "audit_logs.outcome_backfill",
            "UPDATE audit_logs SET outcome = 'success' WHERE outcome IS NULL",
        ),
        (
            "memory_nodes",
            "memory_nodes.category_backfill",
            (
                "\n"
                "            UPDATE memory_nodes\n"
                "            SET category = CASE\n"
                "                WHEN memory_type = 'conversations' THEN "
                "'conversation'\n"
                "                WHEN memory_type = 'knowledge' THEN 'semantic'\n"
                "                WHEN memory_type IN "
                "('conversation','preferences','goals','project','episodic','procedur"
                "al','semantic','working')\n"
                "                    THEN memory_type\n"
                "                ELSE 'semantic'\n"
                "            END\n"
                "            WHERE category IS NULL\n"
                "               OR (category = 'semantic' AND memory_type IN "
                "('conversations','conversation','preferences','goals','project','epi"
                "sodic','procedural','working'))\n"
                "            "
            ),
        ),
        (
            "memory_nodes",
            "memory_nodes.source_trust_backfill",
            "UPDATE memory_nodes SET source_trust = 'trusted_user' WHERE source_trust IS NULL",
        ),
    ]

    inspector = inspect(sync_conn)
    for table_name, label, sql in backfills:
        if table_name not in existing_tables:
            continue
        cols = {c["name"] for c in inspector.get_columns(table_name)}
        # Ensure target column exists before running UPDATE
        if (
            ("is_active" in sql and "is_active" not in cols)
            or ("memory_retention_enabled" in sql and "memory_retention_enabled" not in cols)
            or ("description" in sql and "description" not in cols)
            or ("outcome" in sql and "outcome" not in cols)
            or ("category" in sql and "category" not in cols)
            or ("source_trust" in sql and "source_trust" not in cols)
        ):
            continue
        res = sync_conn.execute(text(sql))
        if res.rowcount and res.rowcount > 0:
            applied.append(f"backfill:{label}({res.rowcount})")

    return applied


def _apply_postgres_widenings_and_constraints(sync_conn, existing_tables: set[str]) -> list[str]:
    """Perform safe PostgreSQL-only column widenings, NOT NULL enforcement, and indexes."""
    applied: list[str] = []
    inspector = inspect(sync_conn)

    # 1. Safe VARCHAR/TEXT widenings (never narrows)
    for table_name, col_name, target_type, target_len in _PG_SAFE_WIDENINGS:
        if table_name not in existing_tables:
            continue
        cols = {c["name"]: c for c in inspector.get_columns(table_name)}
        if col_name not in cols:
            continue
        cur_type = cols[col_name]["type"]
        cur_len = getattr(cur_type, "length", None)
        cur_type_str = str(cur_type).upper()
        if target_type == "TEXT" and cur_type_str != "TEXT":
            sync_conn.execute(
                text(f'ALTER TABLE "{table_name}" ALTER COLUMN "{col_name}" TYPE TEXT')
            )
            applied.append(f"widen:{table_name}.{col_name}->TEXT")
        elif target_len is not None and cur_len is not None and cur_len < target_len:
            sync_conn.execute(
                text(f'ALTER TABLE "{table_name}" ALTER COLUMN "{col_name}" TYPE {target_type}')
            )
            applied.append(f"widen:{table_name}.{col_name}->{target_type}")

    # 2. Enforce NOT NULL on backfilled columns safely
    not_null_targets = [
        ("users", "role"),
        ("users", "is_active"),
        ("users", "memory_retention_enabled"),
        ("memory_nodes", "source_trust"),
    ]
    for table_name, col_name in not_null_targets:
        if table_name not in existing_tables:
            continue
        cols = {c["name"]: c for c in inspector.get_columns(table_name)}
        if col_name in cols and cols[col_name].get("nullable", True):
            sync_conn.execute(
                text(f'ALTER TABLE "{table_name}" ALTER COLUMN "{col_name}" SET NOT NULL')
            )
            applied.append(f"notnull:{table_name}.{col_name}")

    # 3. Ensure critical lookup indexes exist on upgraded baseline tables
    safe_indexes = [
        (
            "memory_nodes",
            "ix_memory_scope",
            'CREATE INDEX IF NOT EXISTS ix_memory_scope ON "memory_nodes" '
            "(organization_id, user_id, category)",
        ),
        (
            "memory_nodes",
            "ix_memory_nodes_user_id",
            'CREATE INDEX IF NOT EXISTS ix_memory_nodes_user_id ON "memory_nodes" (user_id)',
        ),
        (
            "memory_nodes",
            "ix_memory_nodes_content_hash",
            'CREATE INDEX IF NOT EXISTS ix_memory_nodes_content_hash ON "memory_nodes" '
            "(content_hash)",
        ),
        (
            "users",
            "ix_users_email",
            'CREATE UNIQUE INDEX IF NOT EXISTS ix_users_email ON "users" (email) WHERE '
            "email IS NOT NULL",
        ),
        (
            "users",
            "ix_users_organization_id",
            'CREATE INDEX IF NOT EXISTS ix_users_organization_id ON "users" (organization_id)',
        ),
        (
            "audit_logs",
            "ix_audit_logs_correlation_id",
            'CREATE INDEX IF NOT EXISTS ix_audit_logs_correlation_id ON "audit_logs" '
            "(correlation_id)",
        ),
    ]
    for table_name, idx_name, ddl in safe_indexes:
        if table_name in existing_tables:
            sync_conn.execute(text(ddl))
            applied.append(f"index:{idx_name}")

    # 4. Add uq_oauth_user_provider_account ONLY if no legacy duplicates exist
    if "oauth_accounts" in existing_tables:
        existing_uqs = {uq.get("name") for uq in inspector.get_unique_constraints("oauth_accounts")}
        if "uq_oauth_user_provider_account" not in existing_uqs:
            dup_count = sync_conn.execute(
                text(
                    """
                    SELECT COUNT(*) FROM (
                        SELECT user_id, provider, account_id
                        FROM oauth_accounts
                        GROUP BY user_id, provider, account_id
                        HAVING COUNT(*) > 1
                    ) d
                    """
                )
            ).scalar()
            if dup_count == 0:
                sync_conn.execute(
                    text(
                        'ALTER TABLE "oauth_accounts" ADD CONSTRAINT '
                        "uq_oauth_user_provider_account "
                        "UNIQUE (user_id, provider, account_id)"
                    )
                )
                applied.append("unique:oauth_accounts.uq_oauth_user_provider_account")
            else:
                logger.warning(
                    "db.oauth_duplicates_detected_constraint_deferred",
                    duplicate_groups=dup_count,
                    hint=(
                        "Deduplicate oauth_accounts (user_id, provider, account_id) before "
                        "adding uq_oauth_user_provider_account."
                    ),
                )

    return applied


def _sync_upgrade_schema(sync_conn) -> list[str]:
    """Create missing tables, add missing columns with safe defaults, backfill legacy rows, and
    record revision."""
    applied: list[str] = []
    dialect = sync_conn.dialect.name

    # 1. Create any new tables (does not alter pre-existing tables)
    Base.metadata.create_all(bind=sync_conn)

    # 2. Add missing columns to pre-existing tables (safe additive migration with defaults)
    inspector = inspect(sync_conn)
    existing_tables = set(inspector.get_table_names())
    for table_name, table in Base.metadata.tables.items():
        if table_name not in existing_tables:
            continue
        existing_cols = {col["name"] for col in inspector.get_columns(table_name)}
        for col in table.columns:
            if col.name in existing_cols:
                continue
            col_type_sql = col.type.compile(dialect=sync_conn.dialect)
            default_clause = _default_sql_for_column(col, dialect)
            if dialect == "postgresql":
                ddl = (
                    f'ALTER TABLE "{table_name}" ADD COLUMN IF NOT EXISTS "{col.name}" '
                    f"{col_type_sql}{default_clause}"
                )
            else:
                ddl = (
                    f'ALTER TABLE "{table_name}" ADD COLUMN "{col.name}" '
                    f"{col_type_sql}{default_clause}"
                )
            sync_conn.execute(text(ddl))
            applied.append(f"{table_name}.{col.name}")

    # 3. Backfill NULLs on legacy rows for newly added columns
    applied.extend(_apply_safe_backfills(sync_conn, existing_tables, dialect))

    # 4. PostgreSQL-specific safe widenings, NOT NULL enforcement, and indexes
    if dialect == "postgresql":
        applied.extend(_apply_postgres_widenings_and_constraints(sync_conn, existing_tables))

    # 5. Record schema migration version table
    sync_conn.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                revision VARCHAR(120) PRIMARY KEY,
                applied_at VARCHAR(64) NOT NULL
            )
            """
        )
    )
    row = sync_conn.execute(
        text("SELECT revision FROM schema_migrations WHERE revision = :rev"),
        {"rev": CURRENT_SCHEMA_REVISION},
    ).fetchone()
    if row is None:
        sync_conn.execute(
            text("INSERT INTO schema_migrations (revision, applied_at) VALUES (:rev, :ts)"),
            {"rev": CURRENT_SCHEMA_REVISION, "ts": datetime.now(UTC).isoformat()},
        )
        applied.append(f"revision:{CURRENT_SCHEMA_REVISION}")

    return applied


async def run_migrations(target_engine: AsyncEngine | None = None) -> list[str]:
    """Run idempotent schema initialization and additive upgrades."""
    from jarvis.database.core import engine as default_engine

    active_engine = target_engine or default_engine
    async with active_engine.begin() as conn:
        if conn.dialect.name == "postgresql":
            # Use SAVEPOINT (begin_nested) so an unprivileged CREATE EXTENSION never aborts the
            # outer transaction
            try:
                async with conn.begin_nested():
                    await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            except Exception as exc:
                logger.warning("db.pgvector_extension_skipped", error=str(exc))
        applied = await conn.run_sync(_sync_upgrade_schema)

    if applied:
        logger.info("db.migrations_applied", count=len(applied), changes=applied[:20])
    return applied
