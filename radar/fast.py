"""The fast check: a short run between the hourly ones that only finds, scores and alerts.

The hourly run spends most of its time on LinkedIn, which has to be read slowly, and scores nothing until that's
done. The fast check (prompts/fast_run.md, a scheduled task of its own) skips LinkedIn. It reads the watched
companies' own job boards, where postings show up first, and hands Claude every job that already has its full
description, including ones an hourly run has found but not reached yet. It can run while an hourly run is going:
each job is claimed before it's scored (radar/claims.py).

It also names the jobs strong enough to have a packet written before you decide (`packets_ahead`).

Turned on by `fast_check: enabled: true` in config/settings.yaml.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional, Tuple

from . import config
from .liveness import posted_estimate

DEFAULTS = {"enabled": False, "score_limit": 15}
AHEAD_DEFAULTS = {"enabled": False, "min_score": 80, "per_run": 2, "max_age_days": 4}
STALE_MINUTES = 45        # a check still holding the lock after this long has stopped


def options(settings: dict) -> dict:
    return {**DEFAULTS, **(settings.get("fast_check") or {})}


def ahead_options(settings: dict) -> dict:
    return {**AHEAD_DEFAULTS, **(settings.get("packets_ahead") or {})}


def _lock_path() -> Path:
    return config.project_path("data/fast.lock")


def start(settings: dict, at: Optional[datetime] = None) -> Tuple[bool, str]:
    """Take the lock, so two fast checks never overlap. The hourly run has its own lock and doesn't matter here."""
    at = at or datetime.now(timezone.utc)
    if not options(settings)["enabled"]:
        return False, "STOP: the fast check is off (fast_check: enabled in config/settings.yaml)."
    path = _lock_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(2):
        try:
            with open(path, "x") as f:
                json.dump({"started": at.isoformat(timespec="seconds")}, f)
            return True, "STARTED"
        except FileExistsError:
            try:
                began = datetime.fromisoformat(json.loads(path.read_text())["started"])
            except (OSError, ValueError, KeyError, TypeError):
                began = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc) if path.exists() else at
            if at - began < timedelta(minutes=STALE_MINUTES):
                return False, f"STOP: another fast check has been going since {began.astimezone():%-I:%M %p}."
            path.unlink(missing_ok=True)
    return False, "STOP: another fast check just started."


def done() -> str:
    _lock_path().unlink(missing_ok=True)
    return "Fast check done."


def packets_ahead(conn: sqlite3.Connection, settings: dict, at: Optional[datetime] = None) -> List[sqlite3.Row]:
    """Strong jobs you haven't decided on whose packet is worth writing now, best first. Your click then only has to
    wait for the form, not for the writing."""
    from . import claims
    opts = ahead_options(settings)
    if not opts["enabled"]:
        return []
    at = at or datetime.now(timezone.utc)
    busy = set(claims.held_by_others(conn, claims.PACKET))
    out = []
    for r in conn.execute("SELECT * FROM jobs WHERE status = 'scored' AND verdict = 'apply' AND score >= ? "
                          "AND length(COALESCE(description, '')) >= 500 ORDER BY score DESC, first_seen DESC",
                          (opts["min_score"],)).fetchall():
        signals = json.loads(r["signals"] or "{}")
        if r["id"] in busy or signals.get("packet") or (signals.get("history") or {}).get("same_role"):
            continue
        posted = posted_estimate(conn, r)[0] or datetime.fromisoformat(r["first_seen"])
        if posted.tzinfo is None:
            posted = posted.replace(tzinfo=timezone.utc)
        if at - posted > timedelta(days=opts["max_age_days"]):
            continue
        out.append(r)
    return out[:opts["per_run"]]


def backlog(conn: sqlite3.Connection, max_age_days: int, at: Optional[datetime] = None) -> int:
    """Jobs that passed your filters over a day ago and still haven't been scored. They're dropped unread once they
    pass your age limit, so a growing number means runs aren't keeping up."""
    at = at or datetime.now(timezone.utc)
    newest, oldest = (at - timedelta(days=1)).isoformat(), (at - timedelta(days=max_age_days)).isoformat()
    return conn.execute("SELECT COUNT(*) FROM jobs WHERE status = 'candidate' AND score IS NULL "
                        "AND first_seen BETWEEN ? AND ?", (oldest, newest)).fetchone()[0]
