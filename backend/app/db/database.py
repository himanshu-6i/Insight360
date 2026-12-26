"""SQLite database manager with metadata tables and strict read-only query connections."""
from __future__ import annotations

import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Generator
from urllib.parse import quote

from app.core.config import settings


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def sanitize_identifier(name: str, fallback: str = "col") -> str:
    """Convert arbitrary Excel/CSV names into safe lowercase SQL identifiers."""
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", str(name).strip()).strip("_").lower()
    if not cleaned:
        cleaned = fallback
    if cleaned[0].isdigit():
        cleaned = f"c_{cleaned}"
    return cleaned[:60]


def quote_ident(identifier: str) -> str:
    """Safely double-quote a SQLite identifier."""
    return '"' + str(identifier).replace('"', '""') + '"'


def get_db_path() -> Path:
    return settings.db_path


@contextmanager
def get_conn() -> Generator[sqlite3.Connection, None, None]:
    conn = sqlite3.connect(str(get_db_path()), timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


ALLOWED_SQLITE_ACTIONS = {
    sqlite3.SQLITE_SELECT,
    sqlite3.SQLITE_READ,
    sqlite3.SQLITE_FUNCTION,
}
# SQLite constants for CTE / recursive / subquery read operations vary by build
for _attr in ("SQLITE_RECURSIVE",):
    if hasattr(sqlite3, _attr):
        ALLOWED_SQLITE_ACTIONS.add(getattr(sqlite3, _attr))


def _readonly_authorizer(action: int, arg1: Any, arg2: Any, db_name: Any, trigger: Any) -> int:
    if action in ALLOWED_SQLITE_ACTIONS:
        return sqlite3.SQLITE_OK
    # Allow harmless read-only built-in functions; deny pragma/attach/write/ddl
    return sqlite3.SQLITE_DENY


@contextmanager
def get_readonly_conn() -> Generator[sqlite3.Connection, None, None]:
    """Open SQLite strictly in read-only URI mode plus engine-level authorizer."""
    db_file = get_db_path().resolve()
    encoded = quote(db_file.as_posix(), safe="/:")
    uri = f"file:{encoded}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=5.0)
    conn.row_factory = sqlite3.Row
    conn.set_authorizer(_readonly_authorizer)
    try:
        yield conn
    finally:
        conn.close()


def init_db() -> None:
    """Create Insight360 platform metadata tables."""
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS _i360_datasets (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                table_name TEXT NOT NULL UNIQUE,
                source_filename TEXT NOT NULL,
                row_count INTEGER NOT NULL,
                column_count INTEGER NOT NULL,
                quality_score REAL NOT NULL DEFAULT 100.0,
                schema_json TEXT NOT NULL,
                roles_json TEXT NOT NULL,
                parent_dataset_id TEXT,
                is_sample INTEGER NOT NULL DEFAULT 0,
                description TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS _i360_cleaning_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dataset_id TEXT NOT NULL,
                target_dataset_id TEXT NOT NULL,
                before_score REAL NOT NULL,
                after_score REAL NOT NULL,
                rows_before INTEGER NOT NULL,
                rows_after INTEGER NOT NULL,
                cells_modified INTEGER NOT NULL,
                steps_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS _i360_query_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dataset_id TEXT,
                source TEXT NOT NULL,
                prompt TEXT,
                sql_text TEXT NOT NULL,
                row_count INTEGER NOT NULL,
                execution_ms REAL NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS _i360_anomaly_statuses (
                dataset_id TEXT NOT NULL,
                row_key TEXT NOT NULL,
                status TEXT NOT NULL,
                note TEXT DEFAULT '',
                updated_at TEXT NOT NULL,
                PRIMARY KEY (dataset_id, row_key)
            );

            CREATE TABLE IF NOT EXISTS _i360_reports (
                id TEXT PRIMARY KEY,
                dataset_id TEXT NOT NULL,
                title TEXT NOT NULL,
                engine TEXT NOT NULL,
                report_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )


def list_datasets() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT * FROM _i360_datasets
            ORDER BY
                CASE WHEN id = 'demo_enterprise_sales' THEN 0
                     WHEN is_sample = 0 THEN 1
                     ELSE 2 END,
                created_at DESC
            """
        ).fetchall()
    result = []
    for r in rows:
        item = dict(r)
        item["schema"] = json.loads(item.pop("schema_json"))
        item["roles"] = json.loads(item.pop("roles_json"))
        item["is_sample"] = bool(item["is_sample"])
        result.append(item)
    return result


def get_dataset(dataset_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM _i360_datasets WHERE id = ?", (dataset_id,)
        ).fetchone()
    if not row:
        return None
    item = dict(row)
    item["schema"] = json.loads(item.pop("schema_json"))
    item["roles"] = json.loads(item.pop("roles_json"))
    item["is_sample"] = bool(item["is_sample"])
    return item


def delete_dataset_record(dataset_id: str) -> bool:
    meta = get_dataset(dataset_id)
    if not meta:
        return False
    with get_conn() as conn:
        conn.execute(f"DROP TABLE IF EXISTS {quote_ident(meta['table_name'])}")
        conn.execute("DELETE FROM _i360_datasets WHERE id = ?", (dataset_id,))
        conn.execute("DELETE FROM _i360_cleaning_logs WHERE dataset_id = ? OR target_dataset_id = ?", (dataset_id, dataset_id))
        conn.execute("DELETE FROM _i360_anomaly_statuses WHERE dataset_id = ?", (dataset_id,))
        conn.execute("DELETE FROM _i360_reports WHERE dataset_id = ?", (dataset_id,))
    return True
