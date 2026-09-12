"""Persist a summary of every scan so patch health can be tracked over time."""

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

DB_PATH = Path(__file__).resolve().parent.parent / "drydock.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS scans (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    scanned_at   TEXT    NOT NULL,
    platform     TEXT,
    source       TEXT,
    total        INTEGER NOT NULL,
    outdated     INTEGER NOT NULL,
    risk_high    INTEGER NOT NULL,
    risk_medium  INTEGER NOT NULL,
    risk_low     INTEGER NOT NULL,
    risk_unknown INTEGER NOT NULL,
    hull_score   INTEGER NOT NULL
);
"""

_COLUMNS = [
    "scannedAt", "platform", "source", "total", "outdated",
    "riskHigh", "riskMedium", "riskLow", "riskUnknown", "hullScore",
]


def _connect() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH, timeout=5)
    connection.execute(_SCHEMA)
    return connection


def patch_score(risk_counts: Dict[str, int], total: int) -> int:
    """A 0-100 reading of software patch health, from the risk spread alone.

    Driver defects are deliberately excluded: they are collected by a separate
    endpoint, so including them would make stored history depend on whether that
    endpoint happened to be reachable at scan time.
    """
    if not total:
        return 100
    penalty = (risk_counts.get("high", 0) * 9 + risk_counts.get("medium", 0) * 3) / total * 10
    return max(0, min(100, round(100 - penalty)))


def record_scan(platform_name: str, source: str, summary: Dict) -> None:
    """Append one scan summary. Never raises - history is not worth failing a scan over."""
    risk = summary.get("risk", {})
    row = (
        datetime.now(timezone.utc).isoformat(),
        platform_name,
        source,
        summary.get("total", 0),
        summary.get("outdated", 0),
        risk.get("high", 0),
        risk.get("medium", 0),
        risk.get("low", 0),
        risk.get("unknown", 0),
        patch_score(risk, summary.get("total", 0)),
    )
    try:
        with _connect() as connection:
            connection.execute(
                "INSERT INTO scans (scanned_at, platform, source, total, outdated,"
                " risk_high, risk_medium, risk_low, risk_unknown, hull_score)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                row,
            )
    except sqlite3.Error:
        pass


def recent_scans(limit: int = 30) -> List[Dict]:
    """Past scans, oldest first, so the frontend can plot them left to right."""
    try:
        with _connect() as connection:
            rows = connection.execute(
                "SELECT scanned_at, platform, source, total, outdated, risk_high,"
                " risk_medium, risk_low, risk_unknown, hull_score"
                " FROM scans ORDER BY id DESC LIMIT ?",
                (max(1, min(limit, 365)),),
            ).fetchall()
    except sqlite3.Error:
        return []

    return [dict(zip(_COLUMNS, row)) for row in reversed(rows)]
