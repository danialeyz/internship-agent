<h1 align="center">AI Job Search · Internship Edition</h1>

<p align="center">
  <b>An AI agent that finds the internships nobody else is applying to,<br>writes a fact-checked CV and cover letter for each one, and keeps it all in one live dashboard.</b><br>
  Runs locally on your machine. It never applies, emails or messages anyone. You read it, you press Submit.<br>
  <sub>Inspired by and built on <a href="https://github.com/ai-job-search-dev/ai-job-search">ai-job-search</a> by Mads Lorentzen and contributors.</sub>
</p>

<p align="center">
  <a href="#quick-start"><b>Quick start</b></a> &nbsp;·&nbsp;
  <a href="#the-dashboard"><b>Dashboard</b></a> &nbsp;·&nbsp;
  <a href="#how-it-works"><b>How it works</b></a> &nbsp;·&nbsp;
  <a href="#honesty-and-privacy"><b>Honesty & privacy</b></a> &nbsp;·&nbsp;
  <a href="INTERNSHIPS.md"><b>Internship commands</b></a>
</p>

<p align="center">
  <img src="assets/readme/dashboard-dark.png" alt="Applications dashboard: a priority queue of roles on the left; on the right the selected role with fit, ATS score, fact-check and posting-status badges, a pre-apply checklist, keyword chips and the tailored CV and cover letter side by side." width="100%">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/built_on-Claude_Code-8b5cf6?style=flat" alt="Built on Claude Code" height="20">
  <img src="https://img.shields.io/badge/runs-100%25_local-06b6d4?style=flat" alt="Runs locally" height="20">
  <img src="https://img.shields.io/badge/auto--submit-never-ec4899?style=flat" alt="Never auto-submits" height="20">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-10b981?style=flat" alt="MIT license" height="20"></a>
</p>

---

## Why this exists

Students applying for internships all send the same CV to the same 50 big-tech postings. This project does three things differently:

1. **It looks where others don't.** Besides LinkedIn and the big boards, it searches research institutes, university labs, Mittelstand companies, small startups' own job pages, and organisations in your network. It also suggests targets with no posting at all, together with a pitch.
2. **It tailors every application to the job without inventing anything.** Every CV is rewritten for one posting, and a check in code blocks any number or claim that isn't in your own verified profile.
3. **It keeps the search alive.** A scheduled scan checks for new roles twice a day, marks closed postings, and updates the dashboard.

## What you get

| | Feature | What it does |
|---|---|---|
| 🌊 | **Blue-ocean search** | Ranks low-competition roles (labs, Mittelstand, startups, warm-network targets) by *fit × chance*, each with a concrete next step. |
| ✍️ | **One pack per job** | A 1-page ATS CV in the XYZ bullet style, a cover letter that leads with the value you bring, and a strategy note covering fit, honest gaps, interview stories and questions. |
| 🎯 | **Honest ATS scorer** | `tools/ats_score.py` weights required keywords above nice-to-haves, understands English and German synonyms, and splits missing keywords into *addable* (you have the skill, so add it truthfully) and *gap* (never add). |
| 🛡️ | **Fact gate** | `tools/verify_facts.py` fails a document if it contains a number found nowhere in your verified sources, or a phrase on your personal never-claim list. |
| 🟢 | **Posting checks** | `tools/check_liveness.py` re-checks every tracked posting (read-only). Closed postings drop out of the queue automatically. |
| 🪟 | **Live dashboard** | One self-contained HTML file: priority queue, CV and letter previews with download, strategy, posting text, follow-up reminders, a pre-apply checklist, dark and light glass themes, phone-friendly. |
| 🧭 | **Ranked source list** | [SOURCES.md](SOURCES.md) scores about 70 German job boards, ATS feeds, university and research portals as daily, weekly, monthly or skip, with access methods and pitfalls from real sweeps. |
| 📡 | **ATS board poller** | `tools/ats_boards.py` reads the public feeds of 245 startup and Mittelstand career boards (Ashby, Personio, Greenhouse, Lever and more) and reports only new student tech roles, with full posting text. |
| 🎚️ | **Grade and nationality signals** | `tools/posting_signals.py` flags postings that set a grade bar or ask for a transcript, and postings that screen on citizenship, security clearance or export control. The dashboard shows both as chips and ranks roles that don't screen on them first. |
| ⏰ | **Follow-up cadence** | Mark a role Applied and the dashboard schedules follow-ups (7 days after applying, 3 after a reply, 1 after an interview) and marks silent applications cold after two. |
| 🎓 | **Internship mode** | `/internships`, `/deadlines`, `/outreach`, `/oa-prep` and a local web Hub, with an eligibility gate for dates, degree level, language and work permit. See [INTERNSHIPS.md](INTERNSHIPS.md). |

## The dashboard

<p align="center">
  <img src="assets/readme/dashboard-blue-ocean.png" alt="Blue ocean tab: niche roles ranked by fit and chance with a next step per row" width="49%">
  <img src="assets/readme/dashboard-light.png" alt="Light glass theme with the strategy tab open" width="49%">
</p>
<p align="center">
  <img src="assets/readme/dashboard-mobile.png" alt="The dashboard on a phone: role list, role detail with documents, and the Blue ocean cards" width="80%">
</p>

**Try it in 10 seconds** with fictional demo data:

```bash
python3 tools/build_dashboard.py --demo     # writes assets/readme/dashboard-demo.html, open it in a browser
```

Keyboard shortcuts: `/` search · `j` / `k` move between roles · `1` `2` `3` switch tabs · `Esc` closes the zoomed page.

## Quick start

You need [Claude Code](https://claude.com/claude-code), Python 3.10+ and a LaTeX distribution (TinyTeX is enough). `pdftoppm` (from poppler) is optional and adds page previews to the dashboard.

### 1. Fork and clone

**For your own job search**, start from a private copy, because your profile and applications will live in it:

```bash
gh repo clone danialeyz/internship-agent
cd internship-agent
git remote rename origin upstream
gh repo create internship-agent --private --source=. --remote=origin --push
gh repo set-default <your-github-username>/internship-agent
```

**To contribute changes back**, fork instead:

```bash
gh repo fork danialeyz/internship-agent --clone
cd internship-agent
```

> [!IMPORTANT]
> **A fork of a public repo is always public** (GitHub does not allow private forks of
> public repositories), and `/setup` writes your personal data (name, contact details,
> employment history) into **tracked** files. Fork only to contribute. Updates work the
> same way from a private copy; see [SETUP.md section 8](SETUP.md#8-pulling-upstream-updates-into-your-fork).

### 2. Build your profile and first applications

```bash
claude                       # then inside Claude Code:
/setup                       # builds your profile (put your CV PDF in documents/cv/ first)
/internships                 # finds and screens internships for your dates, locations and tracks
/apply <posting-url>         # tailored CV + cover letter + strategy note in documents/applications/
```

### 3. Open your dashboard

```bash
python3 tools/check_liveness.py     # optional: which postings are still open
python3 tools/ats_boards.py         # optional: new student roles on 245 company career boards
python3 tools/build_dashboard.py    # -> internships/applications_dashboard.html
```

To keep it fresh, run those commands on a schedule: cron, launchd, or the scheduler of your agent runner. Twice a day is plenty. Searching for new roles is the agent's job (`/internships` or `/scrape`); the scripts only fetch, check and render. [SOURCES.md](SOURCES.md) lists which sources are worth checking daily, weekly or monthly.

## How it works

```
search          screen              tailor                    verify                   review
/internships -> eligibility gate -> CV + letter per job -> ATS scorer + fact gate -> dashboard -> you submit
/scrape         dates, permit,      XYZ bullets, value-     layout checks,           follow-ups,
blue ocean      language, pay       first letter            posting still open       checklist
```

Every application lives in its own folder, `documents/applications/<company>_<role>/`, containing `job_posting.md`, `strategy.md`, and the CV and cover letter (`.tex` and `.pdf`). The dashboard is built from those folders, so you can edit anything by hand.

## Honesty and privacy

- **Nothing is ever sent for you.** There is no auto-apply, no email sending and no messaging. LinkedIn access, if you enable it, is read-only.
- **Reformulate, never fabricate.** Missing numbers become questions for you, not estimates. Team projects stay credited to the team.
- **Your data stays local.** Your profile, CVs, applications, job lists and the generated dashboard are gitignored, and statuses live in your browser's local storage. The README screenshots come from the fictional `--demo` data.
- **Job postings are treated as untrusted data.** Instructions hidden inside a posting are ignored.

## Origins and credits

This is an independent project maintained by [@danialeyz](https://github.com/danialeyz), inspired by the MIT-licensed [ai-job-search](https://github.com/ai-job-search-dev/ai-job-search) by Mads Lorentzen and [contributors](https://github.com/ai-job-search-dev/ai-job-search/graphs/contributors). It started as a fork of that repo and has since been reworked for internship search; it no longer tracks it. The base workflow (`/setup`, `/scrape`, `/rank`, `/apply`, `/interview`, `/outcome`), templates and portal-skill format come from there; the original documentation is kept in **[README.upstream.md](README.upstream.md)**, with setup details in [SETUP.md](SETUP.md).

Some ideas (fact gate, liveness checks, follow-up cadence, recruiter-side checks) were adapted from [career-ops](https://github.com/career-ops-hq/career-ops) (MIT).

<details>
<summary><b>Files added on top of the original</b></summary>

```
tools/
├── build_dashboard.py        # dashboard builder (--demo for fictional data)
├── dashboard/template.html   # dashboard UI: glass theme, dark/light, responsive
├── ats_score.py              # honest ATS scorer: weighted keywords, addable vs gap
├── verify_facts.py           # fact gate: numbers and never-claim phrases vs your sources
├── check_liveness.py         # read-only check that tracked postings are still open
└── internship_hub.py         # local web Hub for the internship commands
.claude/commands/             # /internships /deadlines /outreach /oa-prep
.claude/skills/job-application-assistant/11-internship-mode.md
documents/cv/never_claim.txt  # (you create it, gitignored) one regex per line
internships/                  # your generated lists, liveness.json and dashboard (gitignored)
```
</details>

## License

MIT. Copyright [@danialeyz](https://github.com/danialeyz) for this project's changes; the original code remains copyright Mads Lorentzen and [ai-job-search contributors](https://github.com/ai-job-search-dev/ai-job-search/graphs/contributors), whose notice the MIT licence requires to stay. See [LICENSE](LICENSE).
