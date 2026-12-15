# Where to search: internship and working-student sources (Germany)

A ranked list of job sources, scored on real sweeps in December 2026 (about 3,200 student postings
read and screened for tech internships, working-student and HiWi roles). Use it to decide what your
agent checks daily, weekly or monthly. Sources change: when one starts failing or its yield drops,
move it and note why.

**What the sweeps showed:** most rejections on German boards were language requirements
("sehr gute / fließende Deutschkenntnisse", C1). If you are not fluent in German, English-language
postings, startups' own ATS boards and research labs give far more usable roles per hour than the
big boards.

## Daily (cheap, fresh, high yield)

| Source | How to read it | Notes |
|---|---|---|
| Company ATS boards (Ashby, Personio, Greenhouse, Lever, SmartRecruiters, Recruitee, Workable, Teamtailor) | `python3 tools/ats_boards.py` | Best source in the sweeps. Startups and Mittelstand often post only here. Full posting text, no scraping. Personio needs slow, sequential requests (about 2.5 s apart) or it returns 429 for minutes. |
| LinkedIn (guest job search) | your agent's LinkedIn portal skill, one search term per call, `--jobage 1` | Largest fresh inventory. Rate-limits (429) under parallel use. |
| XING Jobs | `xing.com/jobs/search?keywords=<term>&location=<city or Deutschland>`; job data is JSON inside `<script id="runtime-config">` | Many Mittelstand roles. Run city searches as well as "Deutschland"; ads reached through search engines are often already gone (410). |
| StepStone | `stepstone.de/jobs/<query-slug>/in-<city>?radius=30`; the detail page carries ld+json | Never blocked in the sweeps. The remote filter (`wfh=1`) has no effect. |
| Stellenticket university feeds | `<portal>/stellenangebote.atom` (e.g. uni-bremen, tu-berlin) | Cheap Atom feeds of student jobs near a university. TU Berlin titles are generic, so read the body. |
| stellenwerk (Hamburg, Bremen and others) | search page per city | Only about 10 results per query, so use many narrow terms. |
| University job portals (e.g. TUM) | student-job category page | HiWi roles are often open to students of other universities. |
| Regional portals (e.g. Jobs für Niedersachsen) | `?search=<q>&page=N`, detail pages carry ld+json | Covers companies that never use national boards. |

## Weekly

- Indeed through JobSpy (`country_indeed: germany`, full text included). The Indeed website itself blocks scripts.
- Discovering new ATS boards: web searches like `site:jobs.ashbyhq.com "working student" Berlin` or
  `site:jobs.personio.de Werkstudent KI`, across the ATS domains and your target cities. Add each new
  board to `internships/ats_boards_extra.json` so the daily poll covers it.
- Large employers' own portals (SAP on SmartRecruiters, Siemens, Allianz, Munich Re, VW and similar).
- Student boards: workingstudentjobs.de, Absolventa, stellenanzeigen.de, meinpraktikum.de, Jobware (browser only).
- Bundesagentur für Arbeit job search (low volume, but Mittelstand roles found nowhere else).
- Research: jobs.fraunhofer.de (through its sitemap), Leibniz, academics.de, your university's job board.
- Welcome to the Jungle (pace requests 3 to 5 s apart), Himalayas, local startup boards (e.g. Munich Startup), regional newspapers' job pages.

## Monthly

Talent.com, Adzuna, internradar, get-in-it.de, kimeta, YC Work at a Startup, Wellfound (through web
search), GermanTechJobs, aijobs.net (browser only), DLR, Helmholtz and DFKI portals, other large
corporate portals. Big-tech summer-programme lists: check them September to November.

## Skip (blocked, dead or duplicates)

Glassdoor (403 and no text), the Indeed website (403: use JobSpy), Otta (login), Startbase (login),
EU-Startups (Cloudflare, stale), jobvector and Jooble (Cloudflare), Careerjet (captcha), Joblift
(robots.txt), Monster.de (offline), jobs.de (ignores the query), praktikum.info (same as Absolventa),
Yourfirm (same as stellenanzeigen), Make it in Germany and EURES (copies of Bundesagentur listings).
Remote-only boards (Remotive, RemoteOK, We Work Remotely, Working Nomads) had no student roles open to
residents of Germany.

## Screening pitfalls seen across sources

- Read the language line in full: scripts misread "B1 oder C1" and miss "muttersprachlich" or "mindestens C1".
- "Mandatory internship" or "Pflichtpraktikum" means students whose degree requires it.
- Postings on Personio boards can be years old: check the date before applying.
- Defence and space employers, and some US and semiconductor employers, screen on citizenship or
  export control. `tools/posting_signals.py` flags these, and the dashboard shows the result as a chip.
- When two sources disagree about a role, re-read the posting rather than trusting the more optimistic verdict.
