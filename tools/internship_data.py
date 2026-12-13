#!/usr/bin/env python3
"""Data layer for the internship toolkit (/deadlines, /outreach, /oa-prep, /hub).

Three small CSV files under internships/ hold what the core tracker has no
column for, and this module is the one place that reads and writes them:

- internships/watchlist.csv  programs to watch: when applications open/close
- internships/contacts.csv   people contacted for referrals / coffee chats
- internships/prep_log.csv   online-assessment and interview practice log

It also reads (and, for the status column only, writes) job_search_tracker.csv
and reads /rank's job_scraper/seen_jobs.json, so the hub can show one picture.

Every file is personal data and gitignored. Writes are atomic (temp file +
os.replace) so an interrupted save never truncates a file. Nothing here
fetches anything from the network.
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "internships"
TRACKER = ROOT / "job_search_tracker.csv"
SEEN = ROOT / "job_scraper" / "seen_jobs.json"

ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# Same 14 columns, same order, as /apply Step 6b and tools/report_data.py.
TRACKER_FIELDS = ["date", "company", "sector", "role", "role_type", "channel", "status", "contact_person",
                  "fit_rating", "notes", "cv_file", "cover_letter_file", "source", "deadline"]
TRACKER_STATUSES = ("drafted", "applied", "interview", "offer", "hired",
                    "rejected", "no_response", "offer_declined", "withdrawn")

SCHEMAS: dict[str, dict] = {
    "watchlist": {
        "file": "watchlist.csv",
        "fields": ["company", "program", "track", "location", "url", "opens", "closes",
                   "status", "priority", "notes"],
        "key": ("company", "program"),
        "dates": ("opens", "closes"),
        "choices": {"status": ("watching", "open", "applied", "closed", "skipped"),
                    "priority": ("high", "medium", "low")},
        "defaults": {"status": "watching", "priority": "medium"},
    },
    "contacts": {
        "file": "contacts.csv",
        "fields": ["date", "name", "company", "role", "channel", "relationship", "purpose",
                   "status", "next_followup", "notes"],
        "key": ("name", "company"),
        "dates": ("date", "next_followup"),
        "choices": {"status": ("to_contact", "drafted", "sent", "replied", "referred", "no_reply", "closed"),
                    "channel": ("email", "linkedin", "career_fair", "event", "other"),
                    "purpose": ("referral", "coffee_chat", "info", "recruiter", "thank_you", "other")},
        "defaults": {"status": "to_contact", "channel": "linkedin", "purpose": "coffee_chat"},
    },
    "prep": {
        "file": "prep_log.csv",
        "fields": ["date", "company", "kind", "topic", "item", "result", "minutes", "notes"],
        "key": None,  # append-only log
        "dates": ("date",),
        "choices": {"kind": ("oa", "leetcode", "behavioral", "system_design", "mock", "other"),
                    "result": ("solved", "partial", "failed", "reviewed", "done")},
        "defaults": {"kind": "leetcode", "result": "solved"},
    },
}


class DataError(ValueError):
    """Bad input: shown to the user verbatim, never a traceback."""


def path_for(kind: str, root: Path | None = None) -> Path:
    base = (root / "internships") if root else DIR
    return base / SCHEMAS[kind]["file"]


def _read_csv(path: Path) -> tuple[list[str], list[dict]]:
    if not path.is_file():
        return [], []
    text = path.read_text(encoding="utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    header = list(reader.fieldnames or [])
    rows = []
    for row in reader:
        clean = {k: (v or "").strip() for k, v in row.items() if k is not None}
        if any(clean.values()):
            rows.append(clean)
    return header, rows


def _write_csv(path: Path, header: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.stem}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=header, extrasaction="ignore")
            writer.writeheader()
            for row in rows:
                writer.writerow({h: row.get(h, "") for h in header})
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _norm(value: str) -> str:
    return " ".join(str(value or "").casefold().split())


def validate(kind: str, record: dict) -> dict:
    """Return a clean record for `kind`, or raise DataError naming the bad field."""
    schema = SCHEMAS[kind]
    out = {}
    for field in schema["fields"]:
        value = record.get(field, "")
        value = "" if value is None else str(value).strip()
        if "\n" in value or "\r" in value:
            value = " ".join(value.split())
        if len(value) > 2000:
            raise DataError(f"{field} is longer than 2000 characters")
        out[field] = value
    for field, default in schema["defaults"].items():
        if not out[field]:
            out[field] = default
    for field in schema["dates"]:
        if out[field] and not ISO.match(out[field]):
            raise DataError(f"{field} must be YYYY-MM-DD, got {out[field]!r}")
        if out[field]:
            try:
                date.fromisoformat(out[field])
            except ValueError:
                raise DataError(f"{field} is not a real date: {out[field]!r}") from None
    for field, allowed in schema["choices"].items():
        out[field] = out[field].casefold().replace(" ", "_")
        if out[field] not in allowed:
            raise DataError(f"{field} must be one of {', '.join(allowed)}; got {out[field]!r}")
    if kind == "prep" and out["minutes"] and not out["minutes"].isdigit():
        raise DataError("minutes must be a whole number")
    if kind == "watchlist" and out["opens"] and out["closes"] and out["closes"] < out["opens"]:
        raise DataError("closes is before opens")
    if kind == "prep" and not out["date"]:
        out["date"] = date.today().isoformat()
    if kind == "contacts" and not out["date"]:
        out["date"] = date.today().isoformat()
    for field in (schema["key"] or ()):
        if not out[field]:
            raise DataError(f"{field} is required")
    if kind == "prep" and not (out["topic"] or out["item"]):
        raise DataError("give a topic or an item")
    if out.get("url") and not re.match(r"^https?://", out["url"]):
        raise DataError("url must start with http:// or https://")
    return out


def load(kind: str, root: Path | None = None) -> list[dict]:
    fields = SCHEMAS[kind]["fields"]
    _, rows = _read_csv(path_for(kind, root))
    return [{f: r.get(f, "") for f in fields} for r in rows]


def upsert(kind: str, record: dict, root: Path | None = None) -> tuple[str, dict]:
    """Insert, or update the row with the same key. Returns ("added"|"updated", row).

    On update, an empty incoming field keeps the stored value, so a partial
    record (say, only a new status) never blanks the rest of the row.
    """
    schema = SCHEMAS[kind]
    rows = load(kind, root)
    key = schema["key"]
    if key:
        want = tuple(_norm(record.get(k, "")) for k in key)
        for i, row in enumerate(rows):
            if tuple(_norm(row[k]) for k in key) == want:
                merged = dict(row)
                merged.update({k: v for k, v in record.items() if k in schema["fields"] and str(v or "").strip()})
                rows[i] = validate(kind, merged)
                _write_csv(path_for(kind, root), schema["fields"], rows)
                return "updated", rows[i]
    clean = validate(kind, record)
    rows.append(clean)
    _write_csv(path_for(kind, root), schema["fields"], rows)
    return "added", clean


def replace(kind: str, index: int, record: dict, root: Path | None = None) -> dict:
    """Overwrite row `index` with a validated record (the hub's edit form).
    Refuses an edit that would duplicate another row's key."""
    schema = SCHEMAS[kind]
    rows = load(kind, root)
    if not 0 <= index < len(rows):
        raise DataError(f"no {kind} row {index} - reload the page")
    clean = validate(kind, record)
    if schema["key"]:
        want = tuple(_norm(clean[k]) for k in schema["key"])
        for i, row in enumerate(rows):
            if i != index and tuple(_norm(row[k]) for k in schema["key"]) == want:
                raise DataError(f"another {kind} row already has that {' + '.join(schema['key'])}")
    rows[index] = clean
    _write_csv(path_for(kind, root), schema["fields"], rows)
    return clean


def delete(kind: str, index: int, root: Path | None = None) -> dict:
    rows = load(kind, root)
    if not 0 <= index < len(rows):
        raise DataError(f"no {kind} row {index}")
    removed = rows.pop(index)
    _write_csv(path_for(kind, root), SCHEMAS[kind]["fields"], rows)
    return removed


# ---------------------------------------------------------------- tracker ----

def tracker_path(root: Path | None = None) -> Path:
    return (root / "job_search_tracker.csv") if root else TRACKER


def load_tracker(root: Path | None = None) -> list[dict]:
    header, rows = _read_csv(tracker_path(root))
    out = []
    for i, r in enumerate(rows):
        row = {f: r.get(f, "") for f in TRACKER_FIELDS}
        row["_row"] = i
        out.append(row)
    return out


def set_tracker_status(index: int, status: str, expect_company: str, expect_role: str,
                       root: Path | None = None) -> dict:
    """Change one row's status. The company and role must match the row the UI
    showed, so a tracker edited elsewhere in the meantime is never mis-written."""
    status = "_".join(str(status).casefold().split())
    if status not in TRACKER_STATUSES:
        raise DataError(f"status must be one of {', '.join(TRACKER_STATUSES)}")
    path = tracker_path(root)
    header, rows = _read_csv(path)
    if not header:
        raise DataError("job_search_tracker.csv not found - run /apply first")
    if not 0 <= index < len(rows):
        raise DataError("that tracker row no longer exists - reload the page")
    row = rows[index]
    if (row.get("company", ""), row.get("role", "")) != (expect_company, expect_role):
        raise DataError("the tracker changed since the page loaded - reload the page")
    row["status"] = status
    for field in TRACKER_FIELDS:  # an old 13-column file gains `deadline` on write
        if field not in header:
            header.append(field)
    _write_csv(path, header, rows)
    return {f: row.get(f, "") for f in TRACKER_FIELDS}


# ------------------------------------------------------------- seen jobs ----

def load_ranked(root: Path | None = None, limit: int = 50) -> list[dict]:
    """/rank's scored, not-yet-applied postings, best first. Read-only."""
    path = (root / "job_scraper" / "seen_jobs.json") if root else SEEN
    if not path.is_file():
        return []
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    seen = doc.get("seen") if isinstance(doc, dict) and "seen" in doc else doc
    if not isinstance(seen, dict):
        return []
    out = []
    for key, e in seen.items():
        if not isinstance(e, dict) or e.get("status") not in ("ranked", "new", None):
            continue
        out.append({
            "key": key,
            "title": e.get("title") or "",
            "company": e.get("company") or "",
            "location": e.get("location") or "",
            "url": e.get("url") or "",
            "score": e.get("rank_score"),
            "verdict": e.get("rank_verdict") or "",
            "deadline": e.get("deadline") or "",
            "status": e.get("status") or "new",
            "employment_type": e.get("employment_type") or "",
            "strengths": e.get("strengths") or [],
            "gaps": e.get("gaps") or [],
            "first_seen": e.get("first_seen") or "",
        })
    out.sort(key=lambda r: (r["score"] is not None, r["score"] or 0, r["first_seen"]), reverse=True)
    return out[:limit]


def days_until(iso: str, today: date | None = None) -> int | None:
    if not iso or not ISO.match(iso):
        return None
    try:
        return (date.fromisoformat(iso) - (today or date.today())).days
    except ValueError:
        return None
