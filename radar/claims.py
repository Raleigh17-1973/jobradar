"""Who is working on a job right now, so two sessions never do the same work.

The hourly run, the fast check and a chat session can all be going at once. Each one claims a job before scoring it
or writing its packet; the others skip a claimed job. A claim lapses on its own after a while, so a session that
stopped halfway doesn't hold a job for good.
"""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Iterable, List, Optional

from .run_lock import SESSION_ENV

SCORE, PACKET = "score", "packet"
MINUTES = {SCORE: 45, PACKET: 60}      # longer than either takes; the longest scoring step so far was 20 minutes

TABLE = """
CREATE TABLE IF NOT EXISTS claims (
  kind   TEXT NOT NULL,        -- score | packet
  job_id INTEGER NOT NULL,
  by     TEXT NOT NULL,        -- the Claude Code session; 'terminal' outside one
  at     TEXT NOT NULL,
  PRIMARY KEY (kind, job_id)
);
"""


def me() -> str:
    return os.environ.get(SESSION_ENV) or "terminal"


def _since(kind: str, at: Optional[datetime] = None) -> str:
    return ((at or datetime.now(timezone.utc)) - timedelta(minutes=MINUTES[kind])).isoformat(timespec="seconds")


def connect_schema(conn: sqlite3.Connection) -> None:
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'claims'").fetchone():
        conn.executescript(TABLE)


def held_by_others(conn: sqlite3.Connection, kind: str, by: Optional[str] = None) -> List[int]:
    """Jobs another session has claimed and is still within its time on."""
    connect_schema(conn)
    return [r[0] for r in conn.execute("SELECT job_id FROM claims WHERE kind = ? AND by != ? AND at > ?",
                                       (kind, by or me(), _since(kind)))]


def holder(conn: sqlite3.Connection, kind: str, job_id: int, by: Optional[str] = None) -> Optional[str]:
    """When another session claimed the job, or None when it's free (or yours)."""
    connect_schema(conn)
    row = conn.execute("SELECT at FROM claims WHERE kind = ? AND job_id = ? AND by != ? AND at > ?",
                       (kind, job_id, by or me(), _since(kind))).fetchone()
    return row[0] if row else None


def take(conn: sqlite3.Connection, kind: str, job_ids: Iterable[int], by: Optional[str] = None,
         force: bool = False) -> List[int]:
    """Claim the jobs nobody else has. Returns the ones you got. One transaction, so two sessions can't both win."""
    connect_schema(conn)
    by, got = by or me(), []
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    for job_id in job_ids:
        if not force and holder(conn, kind, job_id, by):
            continue
        conn.execute("INSERT OR REPLACE INTO claims VALUES (?, ?, ?, ?)",
                     (kind, job_id, by, datetime.now(timezone.utc).isoformat(timespec="seconds")))
        got.append(job_id)
    conn.commit()
    return got


def release(conn: sqlite3.Connection, kind: str, job_ids: Iterable[int]) -> None:
    connect_schema(conn)
    conn.executemany("DELETE FROM claims WHERE kind = ? AND job_id = ?", [(kind, i) for i in job_ids])
    conn.commit()
