"""Each company's own careers site, so a job seen on LinkedIn or Google can be read where the employer posted it.

Most large employers post on Workday, which none of the boards in ats.py cover. A Workday careers site has a public
job search, the one its own pages use, with no sign-in: POST {"searchText": title} to
https://{tenant}.{pod}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs. A title match there gives the full posting
(describe.from_workday), its date and the direct apply link without reading LinkedIn. Tested 2026-11-28: NVIDIA,
Capital One and Zillow each listed a job stuck without a description under its exact title.

A company's site is found once and kept in the career_sites table:
- from Workday links already in the database: apply links and listing links (`learn`)
- by Claude, one web search per company, for the companies with the most jobs still missing a description
  (`./jr career-sites --export`, then `--save`). A company without a Workday site is saved too, with the system
  its careers site uses when that's known, so it isn't searched again for a month.
"""
from __future__ import annotations

import http.client
import json
import re
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Dict, Iterable, List, Optional, Tuple

from . import describe, filters
from .ats import USER_AGENT, Posting, _pay_in_text, best_match
from .store import _COMPANY_SUFFIXES, _norm, now

SPACING_SECONDS = 1.0       # between calls to one Workday site
SEARCHES_PER_RUN = 200      # jobs searched per command; the rest wait for the next run, newest first
RECHECK_HOURS = 20          # a job its company's site didn't list is searched again after this
NONE_FOUND_DAYS = 30        # a company whose search found no Workday site waits this long before another search
MAX_AGE_DAYS = 14
RESULTS = 20                # search results read per job; the match is nearly always near the top
RETIRE_AFTER = 10           # a site that listed none of this many jobs searched there is the wrong one (e.g. a
                            # company's Ireland board for its US jobs): it's dropped, and the company can be looked
                            # up again after NONE_FOUND_DAYS

TABLE = """
CREATE TABLE IF NOT EXISTS career_sites (
  company_key TEXT NOT NULL,
  url         TEXT NOT NULL,       -- a Workday site's base, e.g. https://nvidia.wd5.myworkdayjobs.com/NVIDIAExternalCareerSite
  system      TEXT NOT NULL,       -- 'workday', the system another careers site uses, or 'none'
  found       INTEGER NOT NULL,    -- 1: a Workday site Job Radar searches
  source      TEXT NOT NULL,       -- 'job link' or 'web search'
  checked_at  TEXT NOT NULL,
  searched    INTEGER NOT NULL DEFAULT 0,   -- jobs searched for there
  matched     INTEGER NOT NULL DEFAULT 0,   -- jobs found there
  PRIMARY KEY (company_key, url)
);
"""

_SITE = re.compile(r"https?://([a-z0-9-]+)\.(wd\d+)\.myworkdayjobs\.com/"
                   r"(?:wday/cxs/[a-z0-9-]+/|[a-z]{2}-[A-Z]{2}/)?([A-Za-z0-9_-]+)")
_NOT_A_SITE = {"job", "details", "login", "wday", "apply"}
_OPEN = describe.OPEN


def company_key(company: Optional[str]) -> str:
    return _norm(_COMPANY_SUFFIXES.sub("", company or ""))


def site_base(url: Optional[str]) -> Optional[str]:
    """The Workday careers site a link belongs to, as its base URL, or None for any other link."""
    parts = urllib.parse.urlsplit(url or "")
    m = _SITE.match(f"{parts.scheme}://{(parts.hostname or '').lower()}{parts.path}") if parts.hostname else None
    if not m or m.group(3).lower() in _NOT_A_SITE:
        return None
    tenant, pod, site = m.groups()
    return f"https://{tenant}.{pod}.myworkdayjobs.com/{site}"


def _api(base: str) -> str:
    m = _SITE.match(base)
    tenant, pod, site = m.groups()
    return f"https://{tenant}.{pod}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs"


def _query(title: str) -> str:
    """The title as search words: no parentheses or punctuation, which Workday's search can trip on."""
    t = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", title or "")
    return re.sub(r"\s+", " ", re.sub(r"[^\w&+]+", " ", t)).strip() or (title or "")


def _post(url: str, body: dict) -> Tuple[Optional[int], object]:
    """(HTTP status, parsed JSON). The status is None when the site couldn't be reached."""
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"User-Agent": USER_AGENT, "Accept": "application/json",
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, json.load(resp)
    except urllib.error.HTTPError as e:
        return e.code, None
    except (OSError, http.client.HTTPException, ValueError):
        return None, None


def search(base: str, title: str, results: int = RESULTS) -> Tuple[str, List[Posting]]:
    """('ok', postings) for a search of one Workday site. Otherwise 'throttled' (try again later), 'gone' (the site
    doesn't exist any more) or 'error' (no answer)."""
    status, data = _post(_api(base), {"appliedFacets": {}, "limit": results, "offset": 0, "searchText": _query(title)})
    if status in (429, 503):
        return "throttled", []
    if status in (404, 410, 422):
        return "gone", []
    if status != 200 or not isinstance(data, dict):
        return "error", []
    return "ok", [Posting("workday", (p.get("title") or "").strip(), base + p["externalPath"], p.get("locationsText") or "")
                  for p in data.get("jobPostings") or [] if p.get("externalPath")]


def answers(base: str) -> bool:
    """Whether a Workday site answers a search and lists at least one job."""
    status, data = _post(_api(base), {"appliedFacets": {}, "limit": 1, "offset": 0, "searchText": ""})
    return status == 200 and isinstance(data, dict) and bool(data.get("jobPostings"))


# ---------- the list of sites ----------

def learn(conn: sqlite3.Connection) -> int:
    """Adds every company's Workday site found in its jobs' apply links and listing links. Returns how many are new."""
    conn.executescript(TABLE)
    links = conn.execute("SELECT company, apply_url FROM jobs WHERE apply_url LIKE '%myworkdayjobs.com%' UNION ALL "
                         "SELECT j.company, s.url FROM sightings s JOIN jobs j ON j.id = s.job_id "
                         "WHERE s.url LIKE '%myworkdayjobs.com%'").fetchall()
    added = 0
    for company, url in links:
        key, base = company_key(company), site_base(url)
        if key and base:
            added += conn.execute("INSERT OR IGNORE INTO career_sites (company_key, url, system, found, source, checked_at) "
                                  "VALUES (?, ?, 'workday', 1, 'job link', ?)", (key, base, now())).rowcount
    conn.commit()
    return added


def sites(conn: sqlite3.Connection) -> Dict[str, List[str]]:
    """Company key -> the Workday sites to search."""
    conn.executescript(TABLE)
    out: Dict[str, List[str]] = defaultdict(list)
    for key, url in conn.execute("SELECT company_key, url FROM career_sites WHERE found = 1 AND system = 'workday' "
                                 "ORDER BY source, url"):
        out[key].append(url)
    return dict(out)


def _stuck(conn: sqlite3.Connection, max_age_days: int = MAX_AGE_DAYS,
           fit: Optional[filters.TitleFit] = None) -> List[sqlite3.Row]:
    """Open jobs still without a description: the best title fits first (filters.TitleFit), newest first within
    each level."""
    since = (datetime.now(timezone.utc) - timedelta(days=max_age_days)).isoformat()
    fit = fit or filters.title_fit()
    rows = conn.execute(f"SELECT id, company, title, signals, salary_max, salary_min, first_seen FROM jobs "
                        f"WHERE {_OPEN} AND length(COALESCE(description, '')) < ? AND first_seen >= ?",
                        (describe.MIN_DESCRIPTION, since)).fetchall()
    return sorted(rows, key=lambda r: (fit(r["title"]), r["first_seen"], r["id"]), reverse=True)


def to_look_up(conn: sqlite3.Connection, limit: int) -> List[dict]:
    """The companies whose waiting jobs fit your target titles best, among those whose careers site isn't known yet,
    for Claude to find with a web search. Each job counts by its TitleFit level (0 to 3), so a company with a few
    program roles goes before one with many engineering roles. (A company with a board in ats.py rarely shows up here: its jobs get matched there.
    Its guessed names can hit another company's board, so that isn't a reason to leave a company out.)"""
    conn.executescript(TABLE)
    recent = (datetime.now(timezone.utc) - timedelta(days=NONE_FOUND_DAYS)).isoformat()
    known = {r[0] for r in conn.execute("SELECT company_key FROM career_sites WHERE found = 1 OR checked_at > ?", (recent,))}
    groups: Dict[str, dict] = {}
    weight: Dict[str, int] = defaultdict(int)
    fit = filters.title_fit()
    for r in _stuck(conn, fit=fit):
        key = company_key(r["company"])
        if not key or key in known:
            continue
        g = groups.setdefault(key, {"company": r["company"], "jobs": 0, "titles": []})
        g["jobs"] += 1
        weight[key] += fit(r["title"])[0]
        if len(g["titles"]) < 2:
            g["titles"].append(r["title"])
    order = sorted(groups, key=lambda k: (-weight[k], -groups[k]["jobs"]))
    return [groups[k] for k in order[:limit]]


def save(conn: sqlite3.Connection, items: Iterable[dict]) -> Dict[str, object]:
    """Saves what Claude found, [{company, url, system}], and searches the new sites' jobs right away. A Workday link
    is kept only when its site answers; anything else is noted so the company waits a month for another search."""
    conn.executescript(TABLE)
    counts: Dict[str, object] = {"workday": 0, "other": 0, "none": 0, "not answering": 0}
    new: List[str] = []
    for it in items:
        key = company_key(it.get("company"))
        if not key:
            continue
        base = site_base(it.get("url"))
        conn.commit()       # before the site is read, so other runs can write meanwhile
        if base and answers(base):
            conn.execute("INSERT OR REPLACE INTO career_sites (company_key, url, system, found, source, checked_at) "
                         "VALUES (?, ?, 'workday', 1, 'web search', ?)", (key, base, now()))
            counts["workday"] += 1
            new.append(key)
            continue
        if base:
            system, url = "workday", base
            counts["not answering"] += 1
        else:
            system = (it.get("system") or "").strip().lower() or ("other" if it.get("url") else "none")
            url = it.get("url") or ""
            counts["none" if system == "none" else "other"] += 1
        conn.execute("INSERT OR REPLACE INTO career_sites (company_key, url, system, found, source, checked_at) "
                     "VALUES (?, ?, ?, 0, 'web search', ?)", (key, url, system, now()))
    conn.commit()
    counts["search"] = run(conn, companies=new, force=True) if new else None
    return counts


# ---------- searching ----------

def _signals(row) -> dict:
    return json.loads(row["signals"] or "{}")


def _due(signals: dict, force: bool) -> bool:
    at = signals.get("workday_checked_at")
    if force or not at:
        return True
    return datetime.fromisoformat(at) < datetime.now(timezone.utc) - timedelta(hours=RECHECK_HOURS)


def _host(base: str) -> str:
    return urllib.parse.urlsplit(base).hostname or base


def _search_host(jobs: List[Tuple[sqlite3.Row, List[str]]], spacing: float) -> List[tuple]:
    """Searches one Workday host's jobs one at a time. Returns (job, outcome, posting, page, gone sites, sites searched)."""
    out, gone, stop = [], set(), False
    first = True
    for job, bases in jobs:
        if stop:
            out.append((job, "left", None, None, set(), []))
            continue
        outcome, match, page, searched = "not listed", None, None, []
        for base in bases:
            if base in gone:
                continue
            if not first:
                time.sleep(spacing)
            first = False
            status, postings = search(base, job["title"])
            if status == "gone":
                gone.add(base)
                continue
            if status != "ok":
                outcome, stop = "left", True       # throttled or not answering: the rest wait for the next run
                break
            searched.append(base)
            match = best_match(job["title"], postings) if postings else None
            if match:
                time.sleep(spacing)
                page = describe.from_workday(match.url)
                outcome = "matched"
                break
        if outcome == "not listed" and len(gone) == len(bases):
            outcome = "left"
        out.append((job, outcome, match, page, gone, searched))
    return out


def run(conn: sqlite3.Connection, limit: int = SEARCHES_PER_RUN, companies: Optional[List[str]] = None,
        force: bool = False, spacing: float = SPACING_SECONDS) -> Dict[str, int]:
    """Searches the known Workday sites for open jobs still missing a description, the best title fits first, then
    newest. One worker per Workday host, so each site sees one call at a time."""
    learn(conn)
    known = sites(conn)
    counts = {"searched": 0, "described": 0, "closed": 0, "not listed": 0, "left for next run": 0,
              "sites": sum(len(v) for v in known.values())}
    picked: List[Tuple[sqlite3.Row, List[str]]] = []
    for r in _stuck(conn):
        key = company_key(r["company"])
        if key not in known or (companies is not None and key not in companies) or not _due(_signals(r), force):
            continue
        if len(picked) >= limit:
            counts["left for next run"] += 1
            continue
        picked.append((r, known[key]))
    by_host: Dict[str, List[Tuple[sqlite3.Row, List[str]]]] = defaultdict(list)
    for job, bases in picked:
        by_host[_host(bases[0])].append((job, bases))
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = [x for batch in pool.map(lambda jobs: _search_host(jobs, spacing), by_host.values()) for x in batch]

    for job, outcome, match, page, gone, searched in results:
        for base in gone:
            conn.execute("UPDATE career_sites SET found = 0, checked_at = ? WHERE url = ?", (now(), base))
        for base in searched:
            conn.execute("UPDATE career_sites SET searched = searched + 1, matched = matched + ? WHERE url = ?",
                         (int(match is not None and match.url.startswith(base + "/")), base))
        if outcome == "left":
            counts["left for next run"] += 1
            continue
        counts["searched"] += 1
        signals = _signals(job)
        signals["workday_checked_at"] = now()
        conn.execute("UPDATE jobs SET signals = ? WHERE id = ?", (json.dumps(signals, sort_keys=True), job["id"]))
        if outcome != "matched":
            counts["not listed"] += 1
            continue
        conn.execute("UPDATE jobs SET ats = 'workday', apply_url = ? WHERE id = ?", (match.url, job["id"]))
        text = (page or {}).get("text") or ""
        if text and not job["salary_max"] and not job["salary_min"]:
            lo, hi = _pay_in_text(text)
            if hi:
                conn.execute("UPDATE jobs SET salary_min = ?, salary_max = ?, salary_source = 'posted' WHERE id = ?",
                             (lo, hi, job["id"]))
        conn.commit()
        result = describe.store(conn, job["id"], page) if page else "no text"
        if result == "described":
            counts["described"] += 1
        elif result == "closed":
            counts["closed"] += 1
        else:
            counts["not listed"] += 1
    counts["sites dropped"] = conn.execute("UPDATE career_sites SET found = 0, checked_at = ? WHERE found = 1 "
                                           "AND matched = 0 AND searched >= ?", (now(), RETIRE_AFTER)).rowcount
    conn.commit()
    return counts


def summary(c: Dict[str, int]) -> str:
    return (f"Company career sites (Workday): {c['searched']} searched -> {c['described']} descriptions, "
            f"{c['closed']} closed, {c['not listed']} not listed"
            + (f", {c['left for next run']} left for the next run" if c["left for next run"] else "")
            + (f", {c['sites dropped']} sites dropped for listing none of their jobs" if c.get("sites dropped") else "")
            + f" ({c['sites']} sites known).")
