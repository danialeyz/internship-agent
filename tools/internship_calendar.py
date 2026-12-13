#!/usr/bin/env python3
"""Internship calendar and records CLI, used by /deadlines, /outreach and /oa-prep.

  python3 tools/internship_calendar.py upcoming [--days 30] [--format table|json]
  python3 tools/internship_calendar.py list watchlist|contacts|prep [--format table|json]
  python3 tools/internship_calendar.py upsert watchlist|contacts|prep key=value [key=value ...]
  python3 tools/internship_calendar.py upsert <kind> --json '{"company": "...", ...}'
  python3 tools/internship_calendar.py ics [--out internships/deadlines.ics]
  python3 tools/internship_calendar.py stats

`upcoming` merges four date sources into one agenda: program openings and
closings (watchlist), application deadlines of open tracker rows, and contact
follow-ups. Past-due items that still need action are listed as OVERDUE.
Reads and writes only files under the repo (see internship_data.py); no
network access.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import internship_data as data  # noqa: E402

OPEN_TRACKER = {"drafted", "applied", "interview", "offer"}


def _utf8():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def agenda(root: Path | None = None, days: int = 30, today: date | None = None) -> dict:
    today = today or date.today()
    horizon = today + timedelta(days=days)
    events, overdue = [], []

    def add(when: str, kind: str, title: str, detail: str, url: str = "", needs_action: bool = True):
        d = data.days_until(when, today)
        if d is None:
            return
        item = {"date": when, "days": d, "kind": kind, "title": title, "detail": detail, "url": url}
        if d < 0:
            if needs_action:
                overdue.append(item)
        elif date.fromisoformat(when) <= horizon:
            events.append(item)

    for w in data.load("watchlist", root):
        label = f"{w['company']} - {w['program']}"
        active = w["status"] in ("watching", "open")
        if w["opens"]:
            # An opening in the past is not overdue: it is "open now" until it closes.
            add(w["opens"], "opens", label, f"priority {w['priority']}, {w['status']}", w["url"],
                needs_action=False)
        if w["closes"]:
            add(w["closes"], "closes", label, f"priority {w['priority']}, {w['status']}", w["url"],
                needs_action=active)
    for t in data.load_tracker(root):
        status = "_".join(t["status"].casefold().split())
        if t["deadline"] and status in OPEN_TRACKER:
            add(t["deadline"], "deadline", f"{t['company']} - {t['role']}", f"tracker status {status or '?'}",
                t["source"], needs_action=status == "drafted")
    for c in data.load("contacts", root):
        if c["next_followup"] and c["status"] in ("to_contact", "drafted", "sent"):
            add(c["next_followup"], "follow-up", f"{c['name']} ({c['company']})",
                f"{c['purpose']} via {c['channel']}, {c['status']}")

    open_now = [
        {"company": w["company"], "program": w["program"], "closes": w["closes"], "url": w["url"],
         "priority": w["priority"]}
        for w in data.load("watchlist", root)
        if w["status"] in ("watching", "open")
        and (not w["opens"] or w["opens"] <= today.isoformat())
        and (not w["closes"] or w["closes"] >= today.isoformat())
        and (w["opens"] or w["status"] == "open")
    ]
    events.sort(key=lambda e: (e["date"], e["kind"]))
    overdue.sort(key=lambda e: e["date"])
    return {"today": today.isoformat(), "days": days, "overdue": overdue, "upcoming": events, "open_now": open_now}


def stats(root: Path | None = None, today: date | None = None) -> dict:
    today = today or date.today()
    prep = data.load("prep", root)
    dates = {p["date"] for p in prep if p["date"]}
    streak, d = 0, today
    if today.isoformat() not in dates:
        d = today - timedelta(days=1)  # today not logged yet does not break the streak
    while d.isoformat() in dates:
        streak += 1
        d -= timedelta(days=1)
    week = (today - timedelta(days=6)).isoformat()
    tracker = data.load_tracker(root)
    by_status: dict[str, int] = {}
    for t in tracker:
        s = "_".join(t["status"].casefold().split()) or "unknown"
        by_status[s] = by_status.get(s, 0) + 1
    contacts = data.load("contacts", root)
    return {
        "applications": len(tracker),
        "applications_by_status": by_status,
        "watchlist": len(data.load("watchlist", root)),
        "contacts": len(contacts),
        "referrals": sum(1 for c in contacts if c["status"] == "referred"),
        "replies": sum(1 for c in contacts if c["status"] in ("replied", "referred")),
        "prep_sessions": len(prep),
        "prep_minutes_7d": sum(int(p["minutes"] or 0) for p in prep if p["date"] >= week),
        "prep_streak_days": streak,
    }


def _ics_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def to_ics(root: Path | None = None, today: date | None = None) -> str:
    today = today or date.today()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//ai-job-search//internship-calendar//EN",
             "CALSCALE:GREGORIAN", "X-WR-CALNAME:Internship deadlines"]
    big = agenda(root, days=3650, today=today)
    for e in big["upcoming"]:
        day = e["date"].replace("-", "")
        nxt = (date.fromisoformat(e["date"]) + timedelta(days=1)).strftime("%Y%m%d")
        uid = f"{e['kind']}-{day}-{abs(hash(e['title'])) % 10**10}@ai-job-search"
        summary = {"opens": "Opens", "closes": "Closes", "deadline": "Deadline",
                   "follow-up": "Follow up"}[e["kind"]]
        lines += ["BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{stamp}", f"DTSTART;VALUE=DATE:{day}",
                  f"DTEND;VALUE=DATE:{nxt}", f"SUMMARY:{_ics_escape(summary + ': ' + e['title'])}",
                  f"DESCRIPTION:{_ics_escape(e['detail'])}"]
        if e["url"]:
            lines.append(f"URL:{e['url']}")
        if e["kind"] in ("closes", "deadline"):
            lines += ["BEGIN:VALARM", "ACTION:DISPLAY", "TRIGGER:-P3D",
                      f"DESCRIPTION:{_ics_escape(summary + ' in 3 days: ' + e['title'])}", "END:VALARM"]
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


def _table(rows: list[dict], cols: list[str]) -> str:
    if not rows:
        return "(none)"
    widths = {c: min(40, max(len(c), *(len(str(r.get(c, ""))) for r in rows))) for c in cols}
    out = ["  ".join(c.ljust(widths[c]) for c in cols), "  ".join("-" * widths[c] for c in cols)]
    for r in rows:
        out.append("  ".join(str(r.get(c, ""))[:40].ljust(widths[c]) for c in cols))
    return "\n".join(out)


def parse_pairs(pairs: list[str]) -> dict:
    record = {}
    for p in pairs:
        if "=" not in p:
            raise data.DataError(f"expected key=value, got {p!r}")
        k, v = p.split("=", 1)
        record[k.strip()] = v
    return record


def main(argv=None) -> int:
    _utf8()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    up = sub.add_parser("upcoming")
    up.add_argument("--days", type=int, default=30)
    up.add_argument("--format", choices=("table", "json"), default="table")
    ls = sub.add_parser("list")
    ls.add_argument("kind", choices=sorted(data.SCHEMAS))
    ls.add_argument("--format", choices=("table", "json"), default="table")
    us = sub.add_parser("upsert")
    us.add_argument("kind", choices=sorted(data.SCHEMAS))
    us.add_argument("pairs", nargs="*")
    us.add_argument("--json", dest="json_record")
    ic = sub.add_parser("ics")
    ic.add_argument("--out", default="internships/deadlines.ics")
    sub.add_parser("stats")
    args = ap.parse_args(argv)

    try:
        if args.cmd == "upcoming":
            a = agenda(days=args.days)
            if args.format == "json":
                print(json.dumps(a, indent=2, ensure_ascii=False))
            else:
                print(f"Today {a['today']}, next {a['days']} days\n")
                print("OVERDUE\n" + _table(a["overdue"], ["date", "days", "kind", "title", "detail"]) + "\n")
                print("OPEN NOW\n" + _table(a["open_now"], ["company", "program", "closes", "priority"]) + "\n")
                print("UPCOMING\n" + _table(a["upcoming"], ["date", "days", "kind", "title", "detail"]))
        elif args.cmd == "list":
            rows = data.load(args.kind)
            if args.format == "json":
                print(json.dumps(rows, indent=2, ensure_ascii=False))
            else:
                print(_table(rows, data.SCHEMAS[args.kind]["fields"][:7]))
        elif args.cmd == "upsert":
            record = json.loads(args.json_record) if args.json_record else {}
            if not isinstance(record, dict):
                raise data.DataError("--json must be an object")
            record.update(parse_pairs(args.pairs))
            unknown = set(record) - set(data.SCHEMAS[args.kind]["fields"])
            if unknown:
                raise data.DataError(f"unknown field(s) for {args.kind}: {', '.join(sorted(unknown))}")
            action, row = data.upsert(args.kind, record)
            print(json.dumps({"action": action, "row": row}, ensure_ascii=False))
        elif args.cmd == "ics":
            out = Path(args.out)
            if out.suffix.lower() != ".ics":
                raise data.DataError("--out must end in .ics")
            if not out.is_absolute():
                out = data.ROOT / out
            if out.is_symlink():
                raise data.DataError("--out is a symlink; refusing to write through it")
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(to_ics(), encoding="utf-8", newline="")
            print(f"wrote {out}")
        elif args.cmd == "stats":
            print(json.dumps(stats(), indent=2))
    except data.DataError as exc:
        print(f"internship_calendar: {exc}", file=sys.stderr)
        return 1
    except json.JSONDecodeError as exc:
        print(f"internship_calendar: --json is not valid JSON: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
