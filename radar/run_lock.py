"""One scheduled run at a time.

The hourly task starts a new run on the hour even when the last one is still going, and the first run of the day
often takes more than an hour. Two runs at once score the same jobs twice, answer a message twice and race to
publish the dashboard. So each run takes this lock first (prompts/scheduled_run.md, step 0):
- `start` takes the lock and returns STARTED with a token. If another run holds it, `start` waits for it, up to
  `wait_minutes`, and returns WAITING if that run still isn't done. The run calls it a few more times, then gives up.
- `done` releases the lock, but only for the token that took it, so a run that gave up can't free another run's lock.

A run can stop without releasing the lock (it hit a usage limit, the app quit), and the next run then takes the lock
over. How soon depends on whether the lock's run can be watched:
- Under Claude Code the lock records the run's session, and the run counts as alive while its session transcript
  keeps changing or one of its `./jr` commands is still running (each touches the lock every minute: `keep_alive`).
  After QUIET_MINUTES with neither, it has stopped. The longest quiet stretch in a healthy run so far was a wait of
  about an hour on a background `./jr run`, which the touches cover.
- Otherwise a lock older than STALE_MINUTES was left by a run that stopped.
To clear one by hand, delete data/run.lock.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Optional, Tuple

from . import config

STALE_MINUTES = 180     # a lock whose run can't be watched; the longest runs so far took about two hours
QUIET_MINUTES = 30      # a watched run with no sign of life for this long has stopped
BEAT_SECONDS = 60       # how often a running ./jr command of the lock's run touches the lock
WAIT_MINUTES = 9        # one call stays under the 10-minute Bash timeout
POLL_SECONDS = 20
SESSION_ENV = "CLAUDE_CODE_SESSION_ID"
_SESSION_ID = re.compile(r"[0-9A-Za-z-]{8,64}")


def _lock_path() -> Path:
    return config.project_path("data/run.lock")


def _read() -> dict:
    try:
        return json.loads(_lock_path().read_text())
    except (OSError, ValueError):
        return {}


def _session() -> str:
    session = os.environ.get(SESSION_ENV, "")
    return session if _SESSION_ID.fullmatch(session) else ""


def _transcript(session: str) -> Optional[Path]:
    """This Claude Code session's transcript, which changes with every message and tool call."""
    if not session:
        return None
    home = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    hits = sorted((home / "projects").glob(f"*/{session}.jsonl"))
    return hits[0] if hits else None


def _began(lock: dict) -> Optional[datetime]:
    """When the run holding the lock started. An unreadable lock (one being written this instant) counts from
    the file's own time."""
    try:
        return datetime.fromisoformat(lock["started"])
    except (KeyError, TypeError, ValueError):
        try:
            return datetime.fromtimestamp(_lock_path().stat().st_mtime, timezone.utc)
        except OSError:
            return None


def _last_seen(lock: dict, began: datetime) -> Optional[datetime]:
    """When the run holding the lock last showed a sign of life: its transcript or a touch of the lock. None when
    it can't be watched (no transcript on record, or it's gone)."""
    if not lock.get("transcript"):
        return None
    try:
        times = [Path(lock["transcript"]).stat().st_mtime, _lock_path().stat().st_mtime]
    except OSError:
        return None
    return max([began] + [datetime.fromtimestamp(t, timezone.utc) for t in times])


def _clock(at: datetime) -> str:
    return at.astimezone().strftime("%-I:%M %p")


def _minutes(span: timedelta) -> str:
    n = int(span.total_seconds() // 60)
    return f"{n} minute{'' if n == 1 else 's'}"


def start(wait_minutes: float = WAIT_MINUTES, now: Callable[[], datetime] = None,
          sleep: Callable[[float], None] = time.sleep) -> Tuple[bool, str]:
    now = now or (lambda: datetime.now(timezone.utc))
    deadline = now() + timedelta(minutes=wait_minutes)
    path = _lock_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    while True:
        at = now()
        lock = _read()
        began = _began(lock)
        seen = _last_seen(lock, began) if began else None
        if began is None:
            stale = False
        elif seen is not None:
            stale = at - seen >= timedelta(minutes=QUIET_MINUTES)
        else:
            stale = at - began >= timedelta(minutes=STALE_MINUTES)
        if stale:
            path.unlink(missing_ok=True)   # left by a run that stopped without releasing it
        if began is None or stale:
            token = at.strftime("%Y%m%dT%H%M%S-") + secrets.token_hex(2)
            mine = {"token": token, "started": at.isoformat(timespec="seconds")}
            session = _session()
            transcript = _transcript(session)
            if transcript:
                mine.update(session=session, transcript=str(transcript))
            try:
                with open(path, "x") as f:   # "x" fails if another run took the lock a moment ago
                    json.dump(mine, f)
            except FileExistsError:
                continue
            note = ""
            if stale and seen is not None:
                note = (f"\nThe {_clock(began)} run had shown no sign of life for {_minutes(at - seen)}, "
                        f"so it stopped without releasing the lock.")
            elif stale:
                note = (f"\nThe lock from the {_clock(began)} run was more than {STALE_MINUTES // 60} hours old, so "
                        f"that run stopped without releasing it.")
            return True, f"STARTED {token}{note}"
        if at >= deadline:
            active = f", last active {_minutes(at - seen)} ago" if seen is not None else ""
            return False, (f"WAITING: the run that started at {_clock(began)} is still going "
                           f"({_minutes(at - began)} so far{active}).")
        sleep(POLL_SECONDS)


def keep_alive(interval: float = BEAT_SECONDS) -> bool:
    """Called as every ./jr command starts. When the command belongs to the run holding the lock (the same Claude
    Code session), it touches the lock now and every `interval` seconds until it exits, so a long command running in
    the background (./jr run can take an hour) keeps its run from looking stopped. It never creates the lock: once
    the run releases it, or another run takes it over, the touching stops."""
    session = _session()
    if not session or _read().get("session") != session:
        return False

    def touch() -> bool:
        if _read().get("session") != session:
            return False
        try:
            os.utime(_lock_path())
        except OSError:
            return False
        return True

    def beat() -> None:
        while True:
            time.sleep(interval)
            if not touch():
                return

    if not touch():
        return False
    threading.Thread(target=beat, name="run-lock-beat", daemon=True).start()
    return True


def done(token: str) -> str:
    lock = _read()
    if not lock:
        return "No run lock to release."
    if lock.get("token") != token:
        began = _began(lock)
        when = f"the run that started at {_clock(began)}" if began else "another run"
        return f"Not released: the lock belongs to {when}. Leave it for that run."
    _lock_path().unlink(missing_ok=True)
    return "Released the run lock."
