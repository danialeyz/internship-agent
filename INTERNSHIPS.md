# Internship Toolkit

Additions on top of AI Job Search for an internship / co-op / new-grad search. Everything upstream still works the same; these pieces add student-specific rules, three workflows that matter most for internships (timing, referrals, assessments), and a local web interface.

## Quick start

```bash
cd ~/Projects/ai-job-search
claude                      # then, inside Claude Code:
/setup                      # build your profile (drop your CV PDF in documents/cv/ first)
/internships                # asks for graduation date, season, tracks, locations the first time
/rank                       # if it found more than a handful
/apply <url>                # internship mode: eligibility gate + 1-page student CV
```

And in a second terminal, the interface:

```bash
python3 tools/internship_hub.py --open     # http://127.0.0.1:8765
```

## What was added

| Piece | Path | What it does |
|---|---|---|
| Internship mode | `.claude/skills/job-application-assistant/11-internship-mode.md` | Internship Eligibility Gate (graduation window, enrollment, degree level, dates, GPA), intern-bar scoring, return-offer weighting, **1-page** student CV rules, short cover letters, season timing. `/apply` and the assistant skill load it automatically for internship postings. |
| `/internships` | `.claude/commands/internships.md` | `/scrape` with an internship overlay: curated internship lists, ATS `site:` searches, target companies' early-careers pages; gate-filtered; programs not open yet go to the watchlist. |
| `/deadlines` | `.claude/commands/deadlines.md` | Researches when programs open/close (from employer pages only), shows overdue / open now / upcoming, exports `internships/deadlines.ics` with 3-day reminders. |
| `/outreach` | `.claude/commands/outreach.md` | Finds alumni / ex-interns / recruiters to contact and drafts connection notes, coffee-chat asks, referral requests and thank-yous in your voice. **Drafts only, never sends.** |
| `/oa-prep` | `.claude/commands/oa-prep.md` | Researches a company's assessment format, builds a day-by-day practice plan, runs practice problems with hints, logs sessions. Refuses to help during a live assessment. |
| `/hub` | `.claude/commands/hub.md` | How to start the web interface. |
| Internship Hub | `tools/internship_hub.py` | Local web UI: Today (agenda, KPIs, next steps), Board (drag-and-drop tracker kanban), Discover (ranked shortlist), Deadlines, Network, Prep (12-week heatmap, weakest topics), Commands. Buttons copy the slash command to paste into Claude Code. |
| Data + CLI | `tools/internship_data.py`, `tools/internship_calendar.py` | Validated read/write of `internships/watchlist.csv`, `contacts.csv`, `prep_log.csv`; agenda, stats, `.ics` export. Pre-approved in `.claude/settings.json`. |
| Profile fields | `CLAUDE.md` → `### Internship profile` | Degree, expected graduation, availability, GPA policy, coursework, target tracks/seasons/locations. |
| Tests | `tests/test_internship_toolkit.py` | Data validation, agenda/ics, hub security (host check, token, origin) and writes. |
| Source list | `SOURCES.md` | Job sources for Germany ranked daily / weekly / monthly / skip, with access methods and screening pitfalls. |
| ATS board poller | `tools/ats_boards.py`, `tools/ats_boards.json` | Polls public ATS feeds (Ashby, Personio, Greenhouse, Lever, SmartRecruiters, Recruitee, Workable, Teamtailor) and writes new student tech roles in Germany to `internships/ats_candidates_<date>.json`. Add your own boards in `internships/ats_boards_extra.json`. |
| Posting signals | `tools/posting_signals.py` | Grade-bar / transcript signal and citizenship / clearance / export-control signal per posting; shown as dashboard chips. |
| Tests | `tests/test_ats_boards_signals.py` | Offline tests for the poller's filters and both signals. |

## Data and privacy

`internships/*.csv`, `internships/*.ics`, `job_search_tracker.csv` and `job_scraper/seen_jobs.json` are gitignored, like all personal data in this repo: they stay on this machine and are **not** pushed to GitHub, even to your private repo. Back them up separately if you want them off-machine.

The Hub listens on `127.0.0.1` only, rejects other Host headers (DNS rebinding), and requires a per-run token for every write.

## Weekly rhythm

- **Mon:** `/internships` → `/rank` → `/deadlines`
- **Tue-Thu:** `/apply` to the top 2-4; `/outreach` for each company you apply to
- **Daily, 30-60 min:** `/oa-prep practice`, logged in the Hub
- **Fri:** `/outcome followup`, `/gmail-sync` (if connected), update the Board

## Updating from upstream

`upstream` points at ai-job-search-dev/ai-job-search, `origin` at your private repo. See SETUP.md section 8; the toolkit lives mostly in new files, and the few upstream files it touches (`CLAUDE.md`, `apply.md`, `SKILL.md`, `reset.md`, `settings.json`, `security_guards.py`, `.gitignore`) have small, clearly marked additions.
