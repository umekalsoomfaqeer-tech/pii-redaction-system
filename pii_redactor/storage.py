from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def initialize_database(database_path: Path) -> None:
    database_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS scan_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                scanned_at TEXT NOT NULL,
                file_type TEXT NOT NULL,
                total_count INTEGER NOT NULL,
                category_counts TEXT NOT NULL,
                redaction_status TEXT NOT NULL
            )
            """
        )
        connection.commit()


def record_scan(
    database_path: Path,
    *,
    file_type: str,
    category_counts: dict[str, int],
    redaction_status: str,
) -> None:
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            """
            INSERT INTO scan_history
                (scanned_at, file_type, total_count, category_counts, redaction_status)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                timestamp,
                file_type,
                sum(category_counts.values()),
                json.dumps(category_counts, sort_keys=True),
                redaction_status,
            ),
        )
        connection.commit()


def get_recent_scans(database_path: Path, limit: int = 25) -> list[dict]:
    if not database_path.exists():
        return []
    with sqlite3.connect(database_path) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            """
            SELECT scanned_at, file_type, total_count, category_counts, redaction_status
            FROM scan_history
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [
        {
            "scanned_at": row["scanned_at"],
            "file_type": row["file_type"],
            "total_count": row["total_count"],
            "category_counts": json.loads(row["category_counts"]),
            "redaction_status": row["redaction_status"],
        }
        for row in rows
    ]
