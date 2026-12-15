#!/usr/bin/env python3
"""Build the local applications dashboard (one self-contained HTML file).

Reads every application folder in documents/applications/<company>_<role>/:
  job_posting.md   posting text (first "# " heading = role title; "URL:" / first link = posting URL)
  strategy.md      verdict / fit / gaps / deadline (free markdown; see parse_strategy)
  *CV*.pdf, *Cover*Letter*.pdf   the documents (page 1 is rendered to an image if pdftoppm exists)
Optional extra tabs (JSON lists, all personal and gitignored):
  internships/blue_ocean.json   rows: company,title,loc,type,verdict,fit,chance,competition,url,next,track
  internships/screened.json     rows: company,title,loc,verdict,why,src,url
  internships/watchlist.json    rows: [name, what, when, url]

Usage:
  python3 tools/build_dashboard.py                 -> internships/applications_dashboard.html
  python3 tools/build_dashboard.py --demo [-o F]   -> fictional demo data (safe to share / screenshot)
  python3 tools/build_dashboard.py --title "Summer 2027 internships"

Everything stays local. The page never submits or sends anything; statuses live in browser localStorage.
"""
import argparse, base64, glob, html as H, json, os, re, shutil, subprocess, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APPS = os.path.join(ROOT, "documents", "applications")
TEMPLATE = os.path.join(ROOT, "tools", "dashboard", "template.html")
PY = sys.executable
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from posting_signals import clearance_signal, grade_signal  # noqa: E402

# ----------------------------------------------------------------- helpers
def md(path_or_text, limit=40000, is_text=False):
    """Tiny markdown -> HTML (headings, lists, tables, bold, code, links). Escapes everything first."""
    if not is_text and not os.path.exists(path_or_text):
        return ""
    t = path_or_text if is_text else open(path_or_text, encoding="utf-8", errors="replace").read()
    t = t[:limit]
    out, in_list, in_table = [], False, False
    for raw in t.splitlines():
        line = H.escape(raw)
        line = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", line)
        line = re.sub(r"`([^`]+)`", r"<code>\1</code>", line)
        line = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2" target="_blank" rel="noopener">\1</a>', line)
        if re.match(r"^\s*\|", raw):
            if re.match(r"^\s*\|[\s:|-]+\|\s*$", raw):
                continue
            if not in_table:
                out.append("<table>"); in_table = True
            out.append("<tr>" + "".join(f"<td>{c.strip()}</td>" for c in line.strip().strip("|").split("|")) + "</tr>")
            continue
        if in_table:
            out.append("</table>"); in_table = False
        m = re.match(r"^(#{1,5})\s+(.*)", line)
        if m:
            if in_list: out.append("</ul>"); in_list = False
            lvl = min(len(m.group(1)) + 1, 5)
            out.append(f"<h{lvl}>{m.group(2)}</h{lvl}>"); continue
        m = re.match(r"^\s*[-*]\s+(.*)", line)
        if m:
            if not in_list: out.append("<ul>"); in_list = True
            out.append(f"<li>{m.group(1)}</li>"); continue
        if in_list: out.append("</ul>"); in_list = False
        if line.strip():
            out.append(f"<p>{line}</p>")
    if in_list: out.append("</ul>")
    if in_table: out.append("</table>")
    return "\n".join(out)


def jpg(pdf):
    if not pdf or not shutil.which("pdftoppm"):
        return ""
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(["pdftoppm", "-jpeg", "-jpegopt", "quality=68", "-r", "130", "-f", "1", "-l", "1", pdf, f"{d}/p"], capture_output=True)
        f = glob.glob(f"{d}/p*.jpg")
        return "data:image/jpeg;base64," + base64.b64encode(open(f[0], "rb").read()).decode() if f else ""


def b64(p):
    return base64.b64encode(open(p, "rb").read()).decode() if p and os.path.exists(p) else ""


def parse_strategy(path):
    if not os.path.exists(path):
        return {}
    t = open(path, encoding="utf-8", errors="replace").read()
    v = re.search(r"(?i)verdict\W{0,6}(APPLY-IF-DATES-OK|APPLY|SKIP)", t)
    f = re.search(r"(?i)fit[^\n]{0,30}?(\d{1,2})\s*/\s*10", t)
    dl = re.search(r"(?im)^\W*deadline\W{0,4}([^\n|]{3,40})", t)
    g = re.search(r"(?im)^#+\s*(?:honest )?gaps?.*\n+((?:\s*[-*].*\n?){1,2})", t)
    gap = " ".join(re.sub(r"^\s*[-*]\s*", "", l).strip() for l in g.group(1).strip().splitlines()) if g else ""
    return {"verdict": v.group(1).upper() if v else "", "fit": int(f.group(1)) if f else None,
            "deadline": dl.group(1).strip() if dl else "", "gap": re.sub(r"[*`]", "", gap)[:240]}


def run_json(cmd):
    try:
        return json.loads(subprocess.run(cmd, capture_output=True, text=True, timeout=120).stdout)
    except Exception:
        return None


def facts(*docs):
    docs = [d for d in docs if d]
    if not docs or not os.path.exists(os.path.join(ROOT, "tools", "verify_facts.py")):
        return []
    r = subprocess.run([PY, os.path.join(ROOT, "tools", "verify_facts.py"), *docs], capture_output=True, text=True)
    out, cur = [], None
    for line in r.stdout.splitlines():
        m = re.match(r"(PASS|WARN|FAIL)\s+(\S+)", line)
        if m:
            cur = {"doc": "Cover letter" if re.search(r"(?i)cover", m.group(2)) else "CV", "status": m.group(1), "notes": []}
            out.append(cur)
        elif cur and line.strip():
            cur["notes"].append(line.strip())
    return out


def load_json(name):
    p = os.path.join(ROOT, "internships", name)
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else []


# ----------------------------------------------------------------- real data
def build_cards():
    cards = []
    lp = os.path.join(ROOT, "internships", "liveness.json")
    live_db = json.load(open(lp, encoding="utf-8")) if os.path.exists(lp) else {}
    for d in sorted(glob.glob(os.path.join(APPS, "*"))):
        if not os.path.isdir(d) or os.path.basename(d).startswith(("_", ".")):
            continue
        slug = os.path.basename(d)
        post = os.path.join(d, "job_posting.md")
        ptxt = open(post, encoding="utf-8", errors="replace").read() if os.path.exists(post) else ""
        st = parse_strategy(os.path.join(d, "strategy.md"))
        co, _, ro = slug.partition("_")
        h1 = re.search(r"(?m)^#\s+(.+)$", ptxt)
        url = re.search(r"(?im)^\W*(?:url|link|apply)\W{0,4}(https?://\S+)", ptxt) or re.search(r"https?://[^\s)>\]]+", ptxt)
        loc = re.search(r"(?im)^\W*(?:location|ort|standort)\W{0,4}([^\n]{2,60})", ptxt)
        pdfs = glob.glob(os.path.join(d, "*.pdf"))
        cl = next((p for p in pdfs if re.search(r"(?i)cover|anschreiben", os.path.basename(p)) and "draft" not in p), "")
        cv = next((p for p in pdfs if re.search(r"(?i)(^|[^a-z])(cv|lebenslauf|resume)([^a-z]|$)", os.path.basename(p)) and "draft" not in p and p != cl), "")
        a = run_json([PY, os.path.join(ROOT, "tools", "ats_score.py"), post, cv, "--json"]) if cv and ptxt else None
        verdict = st.get("verdict") or ("APPLY" if cv else "PENDING")
        purl = url.group(1) if url and url.lastindex else (url.group(0) if url else "")
        live = live_db.get(purl.rstrip(".,"), {})
        gap = st.get("gap", "")
        if live.get("state") == "closed" and verdict != "SKIP":
            verdict, gap = "SKIP", f"Posting closed (checked {live.get('checked', '')}). " + gap
        gr, nat = grade_signal(ptxt, co), clearance_signal(ptxt, co)
        cards.append({
            "gpa": gr[0], "gpa_why": gr[2], "nat": nat[0], "nat_why": nat[2],
            "slug": slug, "company": co.replace("-", " ").title(), "role": (h1.group(1).strip() if h1 else ro.replace("-", " ").title())[:120],
            "loc": loc.group(1).strip() if loc else "", "url": purl, "live": live,
            "verdict": verdict, "fit": st.get("fit"), "deadline": st.get("deadline", ""), "gap": gap,
            "ats": a["achievable_score"] if a else None, "ats_raw": a["raw_score"] if a else None,
            "kw_match": a["matched"] if a else [], "kw_add": a["ADDABLE_missing"] if a else [], "kw_gap": a["GAP_not_evidenced"] if a else [],
            "cv_img": jpg(cv), "cl_img": jpg(cl), "cv_path": cv, "cl_path": cl, "cv_pdf": b64(cv), "cl_pdf": b64(cl),
            "facts": facts(cv, cl), "built": time.strftime("%d %b", time.localtime(os.path.getmtime(cv))) if cv else "",
            "strat_html": md(os.path.join(d, "strategy.md")), "post_html": md(post, 15000),
        })
    order = {"APPLY": 0, "APPLY-IF-DATES-OK": 1, "PENDING": 2, "SKIP": 3}
    cards.sort(key=lambda c: (order.get(c["verdict"], 2), c["nat"], c["gpa"], -(c["fit"] or 0)))
    return cards


# ----------------------------------------------------------------- demo data
def svg_page(name, title, lines, accent="#7c3aed"):
    """A fake A4 page (SVG) so the demo shows documents without any real CV."""
    y, rows = 150, []
    for kind, txt in lines:
        if kind == "h":
            y += 14
            rows.append(f'<text x="48" y="{y}" font-size="15" font-weight="700" fill="{accent}">{H.escape(txt)}</text>'
                        f'<rect x="48" y="{y + 6}" width="499" height="1.2" fill="{accent}" opacity=".35"/>'); y += 24
        elif kind == "b":
            rows.append(f'<circle cx="54" cy="{y - 4}" r="2" fill="#444"/><text x="62" y="{y}" font-size="11" fill="#333">{H.escape(txt)}</text>'); y += 17
        else:
            rows.append(f'<text x="48" y="{y}" font-size="11" fill="#555">{H.escape(txt)}</text>'); y += 17
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="595" height="842" viewBox="0 0 595 842" font-family="Helvetica,Arial,sans-serif">'
           f'<rect width="595" height="842" fill="#fff"/><rect width="595" height="6" fill="{accent}"/>'
           f'<text x="48" y="78" font-size="26" font-weight="700" fill="#1d1b3a">{H.escape(name)}</text>'
           f'<text x="48" y="104" font-size="12.5" fill="{accent}">{H.escape(title)}</text>'
           f'<text x="48" y="124" font-size="10.5" fill="#777">Berlin, Germany  ·  alex@example.com  ·  github.com/alex-demo</text>{"".join(rows)}</svg>')
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def demo():
    cv_lines = [("h", "Summary"), ("t", "AI engineer who ships LLM products: 40k users, p95 180 ms, evals in CI."),
                ("h", "Experience"), ("b", "Cut support resolution time 38% by building a RAG assistant (LangGraph, pgvector)."),
                ("b", "Raised retrieval Recall@5 from 0.52 to 0.71 on 600 labelled queries with hybrid search."),
                ("b", "Load-tested to 10k sessions; fixed a pool bottleneck, errors 21% -> 0%."),
                ("h", "Projects"), ("b", "Open-source eval harness for agent tool calls (1.2k GitHub stars)."),
                ("b", "Hackathon winner: document-understanding agent for public-sector letters."),
                ("h", "Education"), ("t", "BSc Computer Science, Example University, 2025 - 2028"),
                ("h", "Skills"), ("t", "Python, TypeScript, FastAPI, Next.js, PostgreSQL, Docker, LangGraph, RAG, evals")]
    cl_lines = [("t", "Dear Nordlicht AI team,"), ("t", ""), ("t", "Your agents team needs evaluation that catches regressions before customers do."),
                ("t", "That is the work I have shipped: an eval suite gating every release of a 40k-user LLM app."), ("t", ""),
                ("t", "In the first weeks I would extend your tool-call tests and wire them into CI ..."), ("t", ""),
                ("t", "Available 1 June - 31 August. Kind regards, Alex Demo")]
    cos = [("Nordlicht AI", "AI Engineering Intern (Agents)", "Berlin", "APPLY", 9, "Closes 31 Dec", 100, 92, "#8b5cf6"),
           ("Hafenwerk Robotics", "Working Student ML Platform", "Hamburg", "APPLY", 8, "", 100, 85, "#ec4899"),
           ("Fjord Data", "Data Science Intern", "Remote (Germany)", "APPLY", 8, "", 97, 81, "#06b6d4"),
           ("Klarwerk Labs", "Founder's Associate Intern", "Munich", "APPLY-IF-DATES-OK", 7, "", 100, 74, "#f59e0b"),
           ("Polaris Grid", "Software Engineer Intern (Energy)", "Bremen", "APPLY-IF-DATES-OK", 7, "", 94, 70, "#10b981"),
           ("Atlas Insurance Tech", "GenAI Consulting Intern", "Cologne", "APPLY-IF-DATES-OK", 6, "", 100, 66, "#8b5cf6"),
           ("Vela Mobility", "Frontend Intern (React)", "Berlin", "APPLY", 6, "Closes 15 Jan", 100, 78, "#ec4899"),
           ("Orbit Quantum", "Research Intern, Quantum ML", "Munich", "SKIP", 4, "", None, None, "#888")]
    cards = []
    for i, (co, ro, loc, v, fit, dl, ats, raw, acc) in enumerate(cos):
        slug = re.sub(r"\W+", "-", co.lower()) + "_" + re.sub(r"\W+", "-", ro.lower())
        skip = v == "SKIP"
        strat = f"""## Verdict: {v} · fit {fit}/10
### Why this role
- The team's stated problem (agent reliability) matches shipped evals work.
- Small team, niche stack: fewer applicants with production LLM experience.
### Honest gaps
- {'Requires a 6-month full-time internship.' if skip else 'No Kubernetes in production yet; mentioned as learning goal.'}
### ATS (strategic scorer)
| | before | after |
|---|---|---|
| Achievable | 82% | {ats or '-'}% |
| Raw | 61% | {raw or '-'}% |
### Interview stories
- **Eval suite**: regression caught before release (STAR).
- **Load test**: 10k sessions, pool fix."""
        cards.append({
            "slug": slug, "company": co, "role": ro, "loc": loc, "url": "https://example.com/jobs/" + slug, "verdict": v, "fit": fit,
            "gpa": [0, 0, 1, 0, 2, 1, 0, 0][i], "gpa_why": ["posting never mentions grades or transcripts", "posting never mentions grades or transcripts", 'asks for "transcript of records"', "posting never mentions grades or transcripts", 'asks for "excellent grades"', 'asks for "Notenspiegel"', "posting never mentions grades or transcripts", "posting never mentions grades or transcripts"][i],
            "nat": 1 if co == "Orbit Quantum" else 0, "nat_why": "dual-use / aerospace / semiconductor work: export-control screening is likely" if co == "Orbit Quantum" else "no citizenship, clearance or export-control signal found",
            "deadline": dl, "gap": "Requires 6 months full time" if skip else ("Kubernetes not yet in production" if i % 2 else ""),
            "ats": ats, "ats_raw": raw,
            "kw_match": [] if skip else ["Python", "LLM", "RAG", "AI Agents", "Evaluation", "FastAPI", "PostgreSQL", "Docker"][: 5 + i % 4],
            "kw_add": [] if skip or ats == 100 else ["Observability (w2.0)"], "kw_gap": [] if skip else ["Kubernetes (w3.0)", "Go (w1.0)"][: 1 + i % 2],
            "cv_img": "" if skip else svg_page("Alex Demo", f"{ro} candidate  |  LLM agents · RAG · Evals", cv_lines, acc),
            "cl_img": "" if skip or i == 2 else svg_page("Alex Demo", f"Application: {ro} at {co}", cl_lines, acc),
            "cv_path": f"/path/to/documents/applications/{slug}/CV_{co.replace(' ', '')}.pdf", "cl_path": "",
            "cv_pdf": "", "cl_pdf": "", "built": "13 Dec",
            "facts": [] if skip else [{"doc": "CV", "status": "PASS", "notes": []}, {"doc": "Cover letter", "status": "PASS", "notes": []}],
            "strat_html": md(strat, is_text=True),
            "post_html": md(f"# {ro}\n\n**Location:** {loc}\n\n## What you'll do\n- Build and evaluate LLM agents\n- Ship features end to end\n\n## What you bring\n- Python, TypeScript\n- Curiosity and ownership", is_text=True),
        })
    blue = [
        {"track": "Research", "company": "Institute for Applied Knowledge Graphs", "title": "Student assistant, RAG over ontologies", "loc": "Bremen", "type": "hiwi", "verdict": "PASS", "fit": 9, "chance": "high: own job page only", "competition": "low: not on big boards", "url": "https://example.com", "next": "apply via portal"},
        {"track": "Startups", "company": "Seedling Labs", "title": "Founding AI Engineer Intern", "loc": "Remote (DE)", "type": "internship", "verdict": "PASS", "fit": 9, "chance": "high: 4-person team", "competition": "low: Wellfound only", "url": "https://example.com", "next": "email CV + GitHub"},
        {"track": "Mittelstand", "company": "Weser Logistik", "title": "Werkstudent KI & Software", "loc": "Bremen", "type": "working_student", "verdict": "PASS", "fit": 8, "chance": "medium: B2 German accepted", "competition": "low: Arbeitsagentur only", "url": "https://example.com", "next": "apply via Personio"},
        {"track": "Circular economy", "company": "Loop Textiles", "title": "(speculative)", "loc": "Hamburg", "type": "speculative", "verdict": "SPECULATIVE", "fit": 8, "chance": "medium: warm intro possible", "competition": "low: no posting", "url": "https://example.com", "next": "pitch: product-passport data pipeline"},
        {"track": "Climate", "company": "CarbonLedger", "title": "Working Student Data Engineering", "loc": "Berlin", "type": "working_student", "verdict": "FLAG", "fit": 7, "chance": "medium", "competition": "medium", "url": "https://example.com", "next": "ask about remote"},
    ]
    screened = [{"company": c[0], "title": c[1], "loc": c[2], "verdict": "PASS" if c[3] != "SKIP" else "FAIL", "why": "fits dates, paid, English" if c[3] != "SKIP" else "6 months minimum", "src": "demo", "url": ""} for c in cos]
    screened += [{"company": f"Example Corp {i}", "title": "Intern", "loc": "Germany", "verdict": ["FAIL", "FLAG", "CLOSED"][i % 3], "why": ["C1 German required", "start date unclear", "posting closed"][i % 3], "src": "demo", "url": ""} for i in range(1, 25)]
    watch = [["Big Tech Summer 2028", "Opens for applications in autumn", "Sep 2027", ""], ["Research Summer School", "Max 20 students, stipend", "Applications Nov", ""]]
    meta = {"title": "Summer internships", "subtitle": "Demo data · 8 roles · 32 screened · nothing submitted",
            "blue_hint": "Low-competition roles where your skill mix is rare. Ranked by fit × chance. (Demo data.)"}
    return {"cards": cards, "screened": screened, "watch": watch, "blue": blue, "meta": meta}


# ----------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--demo", action="store_true", help="render fictional demo data")
    ap.add_argument("-o", "--out", help="output HTML path")
    ap.add_argument("--title", default="Applications")
    args = ap.parse_args()
    if args.demo:
        data = demo()
        out = args.out or os.path.join(ROOT, "assets", "readme", "dashboard-demo.html")
    else:
        cards = build_cards()
        data = {"cards": cards, "screened": load_json("screened.json"), "watch": load_json("watchlist.json"),
                "blue": [r for r in load_json("blue_ocean.json") if r.get("verdict") != "FAIL"],
                "meta": {"title": args.title, "subtitle": f"Updated {time.strftime('%d %b %H:%M')} · nothing submitted"}}
        out = args.out or os.path.join(ROOT, "internships", "applications_dashboard.html")
    page = open(TEMPLATE, encoding="utf-8").read()
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, "w", encoding="utf-8").write(page.replace("__DATA__", json.dumps(data).replace("</", "<\\/")))
    print(f"{out}  ({os.path.getsize(out) // 1024} KB, {len(data['cards'])} roles)")


if __name__ == "__main__":
    main()
