---
framework_version: 1.0.0
---

# Internship Mode

## When it applies

Internship mode is **on** for a posting when either is true:

- the posting is an internship, co-op, placement, industrial year, working-student, summer analyst/associate, apprenticeship-for-students or new-grad *program* (read the title and the "who can apply" section, not just the word "junior"), or
- the `### Internship profile` section in CLAUDE.md is filled in and the candidate's **Status** says they are a student or graduating within 12 months.

When it is on, the rules below **override** the general rules in `04-job-evaluation.md`, `05-cv-templates.md` and `06-cover-letter-templates.md` where they conflict. Everything else (trust boundary, echo traps, writing style, verification checklist, honesty rule) still applies unchanged.

The candidate data this file reads lives in CLAUDE.md under `### Internship profile`: degree and level, institution, **expected graduation** (YYYY-MM), **availability window** (start and end dates they can work), GPA and their GPA-sharing policy, relevant coursework, target tracks and target seasons. If a value this file needs still holds its `[PLACEHOLDER]`, ask the user once, write the answer into that line, and continue - never guess a graduation date or a GPA.

## Internship Eligibility Gate - run after the Eligibility and Language Gates, before scoring

Internship postings carry hard student-status conditions that a full-time posting does not. Read the posting's requirements **verbatim** and classify each condition it states:

| Condition in the posting | Compare against | Verdict |
|---|---|---|
| Graduation window ("graduating between Dec 2027 and Jun 2028", "class of 2028") | Expected graduation | Outside the window → **FAIL**. Within it → PASS. |
| Must be enrolled / returning to school after the internship | Status + expected graduation after the internship ends | Graduating before the internship ends → **FAIL**. |
| Degree level (BS / MS / PhD / MBA only) | Degree level | Different level → **FAIL**, unless the posting says "or equivalent". |
| Year of study ("penultimate year", "rising junior", "2nd year") | Expected graduation and degree length | Mismatch → **FLAG** (programs are often flexible; the user decides). |
| Dates / duration ("12 weeks from June", "6-month placement starting January") | Availability window | Fits → PASS. Partly overlaps → **FLAG** with both date ranges quoted. No overlap → **FAIL**. |
| Minimum GPA | GPA | Below → **FAIL**. GPA not in profile → ask. Posting states none → no verdict. |
| Field of study ("CS, EE or related") | Degree field | Unrelated field → **FLAG**, never FAIL ("related" is read generously by recruiters). |
| Unpaid | Deal-breakers | Only a FAIL if the user listed unpaid work as a deal-breaker; otherwise note it. |

A **FAIL** is a hard stop exactly like the Eligibility Gate: quote the wording, do not score, do not draft. A **FLAG** proceeds with the gap surfaced to the user. Report the gate as one line, e.g. `Internship gate: PASS (class of 2028 window, June-August fits availability)`. `/internships` marks a FAIL `skipped` at search time; when `/rank` scores a posting that fails this gate, its scorer reports it as a deal-breaker in `gaps` and the shortlist must not recommend it.

## Scoring adjustments (the five dimensions of `04-job-evaluation.md`)

- **Technical / experience match:** score against the **intern bar**, not a full-time bar. Course projects, personal projects, hackathons, research assistant work, TA roles, competitive programming, open-source contributions and student-society leadership all count as evidence, and the lack of full-time experience is never a gap for an intern role. A requirement like "experience with React" is met by a shipped project that used React.
- **Career alignment:** weight what the internship gives back, in this order: (1) return-offer / full-time conversion track record, (2) quality of the actual work (a real project with an owner vs. shadowing), (3) mentorship and program structure (cohort, intern events, a named mentor), (4) brand and network value for the next application, (5) pay and relocation support.
- **Urgency:** most internship programs review on a **rolling** basis and fill before the stated deadline. A program that opened more than three weeks ago is urgent even with a far deadline; say so in the verdict.

## CV rules (override `05-cv-templates.md`)

- **Exactly 1 page**, not 2. Every place `/apply` checks "exactly 2 pages" checks 1 instead: run `verify_pdf.py --pages 1` on the CV. The orphan, whitespace and ATS rules still apply. A one-page CV that leaves more than a third of the page empty is padded with the next most relevant project, not with spacing.
- **Section order:** Education → Experience (internships, part-time, research, TA) → Projects → Technical Skills → Leadership & Activities / Awards. Move Projects above Experience when the projects are the stronger evidence for this posting.
- **Education entry:** degree, institution, **"Expected <Month YYYY>"** (never just a year range - recruiters filter on it), GPA only when the candidate's GPA policy says to show it, and one line of relevant coursework picked for this posting from the coursework list.
- **Profile statement:** none, or one line naming the target role and season ("Computer Science student seeking a Summer 2027 software engineering internship"). No paragraph.
- **Project entries** carry the stack and a measurable outcome where one is true (users, latency, accuracy, grade, prize). Label course projects as course projects. Never present a class assignment as employment.
- **Links:** GitHub and portfolio URLs as literal text (the ATS rule in CLAUDE.md), because for an intern they are the main evidence.

## Cover letter rules (override `06-cover-letter-templates.md`)

- Many internship applications have no cover letter field. If the posting or form does not ask for one, ask the user before writing one, and recommend skipping it for big-company programs that do not read them.
- When written: 250-320 words, still one page, three short paragraphs - why this company (one verified, specific reason), the one or two pieces of evidence that match the role best, and availability (season, dates, graduation) stated plainly.

## Application forms

Internship forms ask the same handful of questions; answer them from the profile, never invented: expected graduation, "will you be returning to school", availability dates, GPA, "how did you hear about us", work authorization and sponsorship (from the Work authorization line), and short "Why <company>?" / "Tell us about a project" texts per `08-application-forms.md`.

## Timing reference (verify per company - these are typical, not guaranteed)

| Market | Summer internships typically open | Notes |
|---|---|---|
| US big tech & quant | July - October of the year before | Many close by November; quant and finance often earliest |
| US mid-size / startups | October - March | Often rolling, many via referral |
| UK / Europe | September - January | Spring weeks and insight programs for first-years open earlier |
| Off-cycle / co-op | Year-round | Tied to university co-op calendars |

Record every program the user cares about in `internships/watchlist.csv` via `/deadlines`, so the opening date is never missed.

## Honesty rule

Everything in `03-writing-style.md` and the verification checklist still holds: no invented coursework, grades, prizes, project metrics or team sizes. A gap in an internship application (no prior internship, a missing language) stays a visible gap with a bridge, never a fabrication.
