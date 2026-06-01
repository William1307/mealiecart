"""SQLite persistence for run history and per-run logs.

Uses aiosqlite (async) throughout. The DB lives at ``{DATA_DIR}/mealiecart.db``.
``init_db`` is called once at startup (lifespan) to create tables.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import aiosqlite

from .config import DATA_DIR

DB_PATH = DATA_DIR / "mealiecart.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at  TEXT NOT NULL,
    finished_at TEXT,
    status      TEXT NOT NULL,
    store_id    TEXT NOT NULL,
    recipes     TEXT,
    item_count  INTEGER,
    matched     INTEGER,
    skipped     INTEGER,
    cart_url    TEXT
);

CREATE TABLE IF NOT EXISTS run_logs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id     INTEGER NOT NULL REFERENCES runs(id),
    timestamp  TEXT NOT NULL,
    level      TEXT NOT NULL,
    message    TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_run_logs_run_id ON run_logs(run_id);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


async def init_db() -> None:
    """Create tables if they do not exist."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(SCHEMA)
        await db.commit()


async def create_run(store_id: str, status: str = "RUNNING") -> int:
    """Insert a new run row and return its id."""
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "INSERT INTO runs (started_at, status, store_id) VALUES (?, ?, ?)",
            (_now(), status, store_id),
        )
        await db.commit()
        return cursor.lastrowid


async def update_run(run_id: int, **fields: Any) -> None:
    """Update arbitrary columns on a run. ``recipes`` is JSON-encoded if a list.

    Setting status to a terminal state auto-stamps ``finished_at`` unless the
    caller provides one explicitly.
    """
    if not fields:
        return
    if "recipes" in fields and not isinstance(fields["recipes"], (str, type(None))):
        fields["recipes"] = json.dumps(fields["recipes"], ensure_ascii=False)
    terminal = {"DONE", "ERROR", "CANCELLED", "AWAITING_CONFIRMATION"}
    if fields.get("status") in terminal and "finished_at" not in fields:
        fields["finished_at"] = _now()

    columns = ", ".join(f"{key} = ?" for key in fields)
    values = list(fields.values()) + [run_id]
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(f"UPDATE runs SET {columns} WHERE id = ?", values)
        await db.commit()


async def add_log(run_id: int, level: str, message: str, timestamp: Optional[str] = None) -> None:
    """Append a log line for a run."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO run_logs (run_id, timestamp, level, message) VALUES (?, ?, ?, ?)",
            (run_id, timestamp or _now(), level, message),
        )
        await db.commit()


def _row_to_run(row: aiosqlite.Row) -> dict:
    run = dict(row)
    if run.get("recipes"):
        try:
            run["recipes"] = json.loads(run["recipes"])
        except (json.JSONDecodeError, TypeError):
            run["recipes"] = []
    else:
        run["recipes"] = []
    return run


async def list_runs(limit: int = 50) -> list[dict]:
    """Return recent runs, newest first."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM runs ORDER BY id DESC LIMIT ?", (limit,)
        )
        rows = await cursor.fetchall()
        return [_row_to_run(row) for row in rows]


async def get_run(run_id: int) -> Optional[dict]:
    """Return a single run with its full log lines, or None if missing."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM runs WHERE id = ?", (run_id,))
        row = await cursor.fetchone()
        if row is None:
            return None
        run = _row_to_run(row)
        log_cursor = await db.execute(
            "SELECT timestamp, level, message FROM run_logs WHERE run_id = ? ORDER BY id ASC",
            (run_id,),
        )
        logs = await log_cursor.fetchall()
        run["logs"] = [dict(log) for log in logs]
        return run
