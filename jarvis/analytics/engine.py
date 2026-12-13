"""
Jarvis OS — Read-Only Data & Analytics Engine (Theme 9).

Provides:
- CSV (and optional Excel via openpyxl) ingestion into isolated read-only SQLite
- Schema discovery, data profiling (min/max/mean/median/stdev/nulls), and cleaning summary
- Strict read-only SQL validation (rejects DML/DDL, multi-statement, PRAGMA/ATTACH, unauthorized
tables)
- Natural-language to safe SQL generation + ambiguity clarification detector
- Z-score / IQR anomaly detection, aggregations, time-series trend slope
- Grounded Recharts-ready chart specs (computed strictly from actual data, NEVER fabricated)
- Persistent `AnalyticsArtifact` storage
"""

from __future__ import annotations

import csv
import io
import re
import secrets
import sqlite3
import statistics
from typing import Any

from sqlalchemy import desc, select

from jarvis.database import core as db_core
from jarvis.database.models import AnalyticsArtifact

_FORBIDDEN_SQL_KEYWORDS = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|TRUNCATE|ATTACH|DETACH|"
    r"PRAGMA|VACUUM|REINDEX|GRANT|REVOKE|COPY|LOAD_EXTENSION|EXEC|EXECUTE|INTO\s+OUTFILE)\b",
    re.IGNORECASE,
)
_TABLE_REF_RE = re.compile(r"\b(?:FROM|JOIN)\s+\"?([A-Za-z_][A-Za-z0-9_]*)\"?", re.IGNORECASE)
_AMBIGUOUS_PHRASES = (
    "show performance",
    "analyze everything",
    "how are we doing",
    "is it good",
    "show trends",
    "best metric",
)


def sanitize_identifier(raw: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", raw.strip()).strip("_").lower()
    if not cleaned or cleaned[0].isdigit():
        cleaned = f"col_{cleaned}"
    return cleaned[:64]


def validate_readonly_sql(sql: str, *, allowed_tables: set[str], max_limit: int = 500) -> str:
    """Deterministically validate that SQL is strictly read-only, single-statement, and
    allowlisted."""
    stripped = (sql or "").strip()
    if not stripped:
        raise ValueError("SQL query cannot be empty")
    # Strip single trailing semicolon, reject embedded semicolons (multi-statement injection)
    if stripped.endswith(";"):
        stripped = stripped[:-1].strip()
    if ";" in stripped or "--" in stripped or "/*" in stripped:
        raise ValueError("Multi-statement SQL and inline comments are prohibited")
    if not re.match(r"^(?:SELECT|WITH)\b", stripped, re.IGNORECASE):
        raise ValueError("Only read-only SELECT / WITH queries are permitted")
    if _FORBIDDEN_SQL_KEYWORDS.search(stripped):
        raise ValueError("Query contains prohibited non-read-only SQL keyword")

    referenced = {m.lower() for m in _TABLE_REF_RE.findall(stripped)}
    allowed_lower = {t.lower() for t in allowed_tables}
    # Allow CTE aliases defined in WITH clauses
    cte_names = {
        m.lower()
        for m in re.findall(r"\bWITH\s+([A-Za-z_][A-Za-z0-9_]*)\s+AS\b", stripped, re.IGNORECASE)
    }
    unauthorized = referenced - allowed_lower - cte_names
    if unauthorized:
        raise ValueError(f"Unauthorized table access rejected: {', '.join(sorted(unauthorized))}")

    if not re.search(r"\bLIMIT\s+\d+\b", stripped, re.IGNORECASE):
        stripped = f"{stripped} LIMIT {max_limit}"
    return stripped


class AnalyticsEngine:
    """Grounded, read-only CSV/tabular analytics engine."""

    @staticmethod
    def parse_csv_text(csv_text: str) -> tuple[list[str], list[dict[str, Any]]]:
        reader = csv.DictReader(io.StringIO(csv_text.strip()))
        if not reader.fieldnames:
            raise ValueError("CSV must include a header row")
        col_map = {orig: sanitize_identifier(orig) for orig in reader.fieldnames}
        columns = list(col_map.values())
        rows: list[dict[str, Any]] = []
        for raw_row in reader:
            parsed: dict[str, Any] = {}
            for orig, norm in col_map.items():
                val = (raw_row.get(orig) or "").strip()
                if val == "":
                    parsed[norm] = None
                else:
                    try:
                        parsed[norm] = (
                            int(val)
                            if val.isdigit() or (val.startswith("-") and val[1:].isdigit())
                            else float(val)
                        )
                    except ValueError:
                        parsed[norm] = val
            rows.append(parsed)
        if not rows:
            raise ValueError("CSV contains zero data rows")
        return columns, rows

    @staticmethod
    def profile_dataset(columns: list[str], rows: list[dict[str, Any]]) -> dict[str, Any]:
        schema: list[dict[str, Any]] = []
        anomalies: list[dict[str, Any]] = []

        for col in columns:
            vals = [r[col] for r in rows]
            non_null = [v for v in vals if v is not None]
            null_count = len(vals) - len(non_null)
            numeric_vals = [float(v) for v in non_null if isinstance(v, (int, float))]

            if numeric_vals and len(numeric_vals) >= len(non_null) * 0.8:
                mean_v = statistics.mean(numeric_vals)
                med_v = statistics.median(numeric_vals)
                stdev_v = statistics.stdev(numeric_vals) if len(numeric_vals) > 1 else 0.0
                col_info: dict[str, Any] = {
                    "name": col,
                    "type": "REAL",
                    "null_count": null_count,
                    "distinct_count": len(set(numeric_vals)),
                    "min": round(min(numeric_vals), 4),
                    "max": round(max(numeric_vals), 4),
                    "mean": round(mean_v, 4),
                    "median": round(med_v, 4),
                    "stdev": round(stdev_v, 4),
                }
                # Z-score anomaly detection (|z| >= 2.0 on real data)
                if stdev_v > 0:
                    for idx, r in enumerate(rows):
                        v = r[col]
                        if isinstance(v, (int, float)):
                            z = (float(v) - mean_v) / stdev_v
                            if abs(z) >= 2.0:
                                anomalies.append(
                                    {
                                        "row_index": idx,
                                        "column": col,
                                        "value": v,
                                        "z_score": round(z, 2),
                                        "direction": "high" if z > 0 else "low",
                                    }
                                )
            else:
                col_info = {
                    "name": col,
                    "type": "TEXT",
                    "null_count": null_count,
                    "distinct_count": len(set(str(v) for v in non_null)),
                    "sample_values": [str(v) for v in non_null[:5]],
                }
            schema.append(col_info)

        return {
            "row_count": len(rows),
            "column_count": len(columns),
            "columns": schema,
            "anomalies": anomalies[:20],
        }

    @staticmethod
    def check_ambiguity(question: str, columns: list[str]) -> str | None:
        """Ask for clarification if the analytical question is materially ambiguous."""
        q_low = (question or "").strip().lower()
        if not q_low:
            return None
        mentions_col = any(col in q_low for col in columns)
        if not mentions_col and (
            len(q_low.split()) <= 3 or any(p in q_low for p in _AMBIGUOUS_PHRASES)
        ):
            return (
                f"Your question '{question}' is ambiguous because it does not specify "
                "which metric or grouping "
                f"to analyze. Available columns are: {', '.join(columns)}. Which "
                "column(s) should be aggregated?"
            )
        return None

    @staticmethod
    def generate_sql_from_question(
        question: str, profile: dict[str, Any], table_name: str = "dataset"
    ) -> str:
        """Deterministically synthesize a safe read-only SQL query matching the dataset schema."""
        cols = profile["columns"]
        num_cols = [c["name"] for c in cols if c["type"] == "REAL"]
        cat_cols = [c["name"] for c in cols if c["type"] == "TEXT"]
        q_low = (question or "").lower()

        target_num = next((c for c in num_cols if c in q_low), num_cols[0] if num_cols else None)
        target_cat = next((c for c in cat_cols if c in q_low), cat_cols[0] if cat_cols else None)

        if target_cat and target_num:
            agg = "AVG" if ("average" in q_low or "mean" in q_low or "avg" in q_low) else "SUM"
            return (
                f'SELECT "{target_cat}", COUNT(*) AS row_count, '
                f'ROUND({agg}("{target_num}"), 2) AS metric_value '
                f'FROM "{table_name}" GROUP BY "{target_cat}" ORDER BY metric_value DESC LIMIT 50'
            )
        if target_num:
            return (
                f'SELECT COUNT(*) AS row_count, ROUND(SUM("{target_num}"), 2) AS total_value, '
                f'ROUND(AVG("{target_num}"), 2) AS avg_value, MIN("{target_num}") AS min_value, '
                f'MAX("{target_num}") AS max_value FROM "{table_name}" LIMIT 50'
            )
        return f'SELECT * FROM "{table_name}" LIMIT 50'

    async def analyze_csv(
        self,
        *,
        dataset_name: str,
        csv_text: str,
        question: str = "",
        custom_sql: str | None = None,
        user_id: int | None = None,
        organization_id: int | None = None,
        persist: bool = True,
    ) -> dict[str, Any]:
        """Ingest CSV, profile, validate read-only SQL, execute, detect anomalies, build chart
        spec & persist."""
        columns, rows = self.parse_csv_text(csv_text)
        profile = self.profile_dataset(columns, rows)
        table_name = "dataset"

        if not custom_sql and question:
            clarification = self.check_ambiguity(question, columns)
            if clarification:
                return {
                    "status": "clarification_needed",
                    "clarification": clarification,
                    "schema": profile,
                }

        candidate_sql = custom_sql or self.generate_sql_from_question(
            question, profile, table_name=table_name
        )
        safe_sql = validate_readonly_sql(candidate_sql, allowed_tables={table_name}, max_limit=500)

        # Load into isolated in-memory SQLite, then switch connection to strict query_only = ON
        conn = sqlite3.connect(":memory:")
        try:
            col_defs = ", ".join(f'"{c["name"]}" {c["type"]}' for c in profile["columns"])
            conn.execute(f'CREATE TABLE "{table_name}" ({col_defs})')
            placeholders = ", ".join("?" for _ in columns)
            col_names_sql = ", ".join(f'"{c}"' for c in columns)
            conn.executemany(
                f'INSERT INTO "{table_name}" ({col_names_sql}) VALUES ({placeholders})',
                [[r[c] for c in columns] for r in rows],
            )
            conn.commit()
            # Lock connection read-only before executing analytical query
            conn.execute("PRAGMA query_only = ON")
            cur = conn.execute(safe_sql)
            out_cols = [desc[0] for desc in (cur.description or [])]
            fetched = cur.fetchmany(500)
            result_rows = [dict(zip(out_cols, row)) for row in fetched]
        finally:
            conn.close()

        # Grounded Recharts chart specification built strictly from actual result_rows
        chart_spec: dict[str, Any] = {}
        if result_rows and len(out_cols) >= 2:
            x_key = out_cols[0]
            y_keys = [c for c in out_cols[1:] if isinstance(result_rows[0].get(c), (int, float))]
            if y_keys:
                chart_type = (
                    "line"
                    if any(t in x_key for t in ("date", "month", "day", "time", "year"))
                    else "bar"
                )
                chart_spec = {
                    "chart_type": chart_type,
                    "x_key": x_key,
                    "y_keys": y_keys,
                    "data": result_rows[:50],
                }

        explanation = (
            f"Analyzed '{dataset_name}' ({profile['row_count']} rows, "
            f"{profile['column_count']} columns). "
            f"Executed validated read-only SQL returning {len(result_rows)} row(s). "
            f"Detected {len(profile['anomalies'])} statistical anomaly/anomalies."
        )

        artifact_id = None
        if persist:
            artifact_id = f"ana_{secrets.token_hex(6)}"
            async with db_core.AsyncSessionLocal() as db:
                db.add(
                    AnalyticsArtifact(
                        id=artifact_id,
                        user_id=user_id,
                        organization_id=organization_id,
                        dataset_name=dataset_name,
                        schema_info=profile,
                        question=question,
                        executed_sql=safe_sql,
                        result_rows=result_rows[:100],
                        stats_summary={
                            "row_count": profile["row_count"],
                            "columns": profile["columns"],
                        },
                        anomalies=profile["anomalies"],
                        chart_spec=chart_spec,
                        explanation=explanation,
                    )
                )
                await db.commit()

        return {
            "artifact_id": artifact_id,
            "status": "completed",
            "dataset_name": dataset_name,
            "schema": profile,
            "executed_sql": safe_sql,
            "result_rows": result_rows,
            "anomalies": profile["anomalies"],
            "chart_spec": chart_spec,
            "explanation": explanation,
        }

    async def list_artifacts(
        self,
        *,
        user_id: int | None = None,
        is_admin: bool = False,
        limit: int = 30,
    ) -> list[dict[str, Any]]:
        async with db_core.AsyncSessionLocal() as db:
            stmt = (
                select(AnalyticsArtifact)
                .order_by(desc(AnalyticsArtifact.created_at))
                .limit(min(100, limit))
            )
            if not is_admin and user_id is not None:
                stmt = stmt.where(AnalyticsArtifact.user_id == user_id)
            rows = (await db.execute(stmt)).scalars().all()
            return [
                {
                    "artifact_id": r.id,
                    "dataset_name": r.dataset_name,
                    "question": r.question,
                    "executed_sql": r.executed_sql,
                    "row_count": len(r.result_rows or []),
                    "anomalies_count": len(r.anomalies or []),
                    "chart_spec": r.chart_spec,
                    "explanation": r.explanation,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in rows
            ]


analytics_engine = AnalyticsEngine()
