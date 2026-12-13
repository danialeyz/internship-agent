#!/usr/bin/env python3
"""Strategic ATS scorer for tailored CVs.

Usage:
  ats_score2.py <job_posting.md> <cv.pdf> [--profile PATH] [--json]

What it does (stdlib only, deterministic):
  1. Finds skill/domain keywords in the posting from a curated vocabulary with
     synonyms (EN + DE), weighting REQUIRED (requirements/tasks) above PREFERRED
     (nice to have / plus / von Vorteil). Also adds the posting's role title.
  2. Checks each against the CV text (pdftotext) using the same synonyms.
  3. Checks each MISSING keyword against the verified candidate profile:
       ADDABLE = evidenced in the profile -> must be added to the CV (truthfully)
       GAP     = not evidenced            -> never add; mention in strategy.md
  4. Placement checks that real ATS ranking and recruiters reward: role title in
     the headline/summary, top required keywords in the first ~60 words,
     acronym + long form for key terms.
Scores:
  achievable_score = weighted coverage of keywords the profile can support (target: 100)
  raw_score        = weighted coverage of all posting keywords (honest overall fit)
"""
import json, re, subprocess, sys

import os as _os
PROFILE = _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), ".claude/skills/job-application-assistant/01-candidate-profile.md")

# canonical keyword -> list of regex alternatives (case-insensitive). First is the display form.
V = {
 # AI / ML
 "AI": [r"\bAI\b", r"artificial intelligence", r"künstliche[rn]? intelligenz", r"\bKI\b"],
 "Machine Learning": [r"machine[- ]learning", r"\bML\b", r"maschinelle[sn]? lernen"],
 "Deep Learning": [r"deep[- ]learning"],
 "LLM": [r"\bLLMs?\b", r"large language models?"],
 "Generative AI": [r"generative ai", r"\bgenai\b", r"gen ai", r"generative ki"],
 "RAG": [r"\bRAG\b", r"retrieval[- ]augmented"],
 "AI Agents": [r"\bagents?\b", r"agentic", r"multi-agent", r"agentenbasiert"],
 "Prompt Engineering": [r"prompt(ing| engineering)"],
 "LangGraph": [r"langgraph"], "LangChain": [r"langchain"], "LangSmith": [r"langsmith"],
 "OpenAI API": [r"openai"], "Anthropic Claude": [r"anthropic", r"\bclaude\b"], "Gemini": [r"\bgemini\b"],
 "Hugging Face": [r"hugging ?face"], "PyTorch": [r"pytorch"], "TensorFlow": [r"tensorflow"], "scikit-learn": [r"scikit|sklearn"],
 "NLP": [r"\bNLP\b", r"natural language processing", r"text classification", r"textklassifizierung"],
 "Computer Vision": [r"computer vision", r"bildverarbeitung", r"\bvision\b"],
 "Embeddings": [r"embeddings?"], "Vector Search": [r"vector (search|database|db|store)", r"vektor"],
 "Semantic Search": [r"semantic search", r"hybrid search", r"information retrieval", r"\bIR\b"],
 "Evaluation": [r"\bevals?\b", r"evaluation", r"benchmark", r"evaluierung"],
 "Guardrails": [r"guardrails?"], "Fine-tuning": [r"fine[- ]?tun", r"\bLoRA\b"],
 "MLOps": [r"mlops"], "OCR": [r"\bOCR\b"], "Statistics": [r"statistic", r"statistik", r"a/b test", r"hypothes"],
 "Data Science": [r"data science", r"data scientist"], "Data Analysis": [r"data analy", r"datenanaly", r"analytics"],
 "Data Engineering": [r"data engineer", r"data pipeline", r"\bETL\b", r"datenpipeline"],
 "Automation": [r"automat"], "Workflow Automation": [r"\bn8n\b", r"zapier", r"make\.com", r"power automate", r"workflow automation"],
 "Knowledge Graph": [r"knowledge graph", r"\bRDF\b", r"\bSHACL\b", r"ontolog"],
 # Languages
 "Python": [r"\bpython\b"], "TypeScript": [r"typescript"], "JavaScript": [r"javascript|\bJS\b"], "SQL": [r"\bSQL\b"],
 "Java": [r"\bjava\b(?!script)"], "C++": [r"c\+\+"], "C#": [r"c#|\.net\b"], "Go": [r"\bgolang\b|\bGo\b(?= |,|/)"], "Rust": [r"\brust\b"],
 "Kotlin": [r"kotlin"], "Scala": [r"\bscala\b"], "R": [r"\bR\b(?= |,|/)"], "Bash": [r"\bbash\b|shell script"],
 # Web / backend
 "React": [r"\breact\b"], "Next.js": [r"next\.?js"], "Node.js": [r"node\.?js"], "Vue": [r"\bvue"], "Angular": [r"angular"],
 "FastAPI": [r"fastapi"], "Flask": [r"\bflask\b"], "Django": [r"django"], "REST APIs": [r"\bREST\b", r"restful", r"\bAPIs?\b"],
 "GraphQL": [r"graphql"], "Microservices": [r"microservice"], "Full-Stack": [r"full[- ]?stack"], "Frontend": [r"front[- ]?end"], "Backend": [r"back[- ]?end"],
 "Web Development": [r"web develop", r"webentwicklung"], "PWA": [r"\bPWA\b", r"progressive web"], "Tailwind": [r"tailwind"],
 "Authentication": [r"authenticat", r"\bOAuth\b", r"\bIAM\b", r"identity and access", r"passkey|webauthn", r"\bRBAC\b"],
 # Data stores
 "PostgreSQL": [r"postgres"], "MySQL/MariaDB": [r"mysql|mariadb"], "MongoDB": [r"mongo"], "Redis": [r"redis|valkey"], "Neo4j": [r"neo4j"],
 "Databases": [r"database|datenbank"],
 # Cloud / DevOps / quality
 "Docker": [r"docker|container"], "Kubernetes": [r"kubernetes|\bk8s\b"], "AWS": [r"\bAWS\b|amazon web services"], "Azure": [r"\bazure\b"], "GCP": [r"\bGCP\b|google cloud"],
 "Cloud": [r"\bcloud\b"], "CI/CD": [r"ci/cd|\bCI\b|continuous integration|github actions|gitlab ci"], "Git": [r"\bgit\b|github|gitlab"],
 "Linux": [r"linux"], "Testing": [r"\btest(ing|s)?\b", r"unit test", r"qa\b", r"quality assurance", r"\bTDD\b"], "Playwright": [r"playwright"],
 "Load Testing": [r"load test", r"performance test", r"\bk6\b"], "Observability": [r"observability|monitoring|opentelemetry|grafana|prometheus"],
 "Security": [r"security|sicherheit", r"\bOWASP\b"], "Spark": [r"\bspark\b"], "Databricks": [r"databricks"], "Snowflake": [r"snowflake"],
 "Power BI": [r"power ?bi"], "Tableau": [r"tableau"], "Excel": [r"\bexcel\b"], "SAP": [r"\bSAP\b"], "Salesforce": [r"salesforce"],
 # IoT / embedded
 "IoT": [r"\bIoT\b", r"internet of things"], "Embedded": [r"embedded|firmware|eingebettet"], "Raspberry Pi": [r"raspberry"], "Robotics": [r"robot", r"\bROS2?\b"],
 # Product / business / ways of working
 "Product Management": [r"product manag", r"produktmanagement", r"product owner"], "Product Development": [r"product develop", r"produktentwicklung"],
 "Agile": [r"\bagile\b|\bscrum\b|kanban|agil"], "Stakeholder Management": [r"stakeholder"], "Go-to-Market": [r"go[- ]to[- ]market|\bGTM\b"],
 "Startup": [r"start-?up|founder|gründ"], "Consulting": [r"\bconsulting\b|\bconsultant|unternehmensberatung|\bberatung\b"], "Strategy": [r"strateg"], "Business Development": [r"business development|geschäftsentwicklung"],
 "Project Management": [r"project manag|projektmanagement|projektassistenz"], "Customer-facing": [r"customer|kunde|client"], "Prototyping": [r"prototyp"],
 "Research": [r"research|forschung"], "Documentation": [r"documentation|dokumentation"], "Teaching/Workshops": [r"workshop|training|schulung"],
 "Sustainability": [r"sustainab|nachhaltig|circular|kreislauf|ESG"], "Regulation/Compliance": [r"regulat|compliance|governance|regulator"],
 "Finance": [r"\bfinanc|finanz|\bbank|trading|fintech|\brisk management"], "Healthcare": [r"healthcare|health ?tech|\bmedical\b|\bmedtech|klinik|medizin"], "E-commerce": [r"e-?commerce|online shop"],
 "English": [r"\benglish\b|englisch"], "German": [r"\bgerman\b|deutsch"],
}
PREFERRED_HDR = re.compile(r"(nice[- ]to[- ]have|bonus|a plus|plus points?|preferred|von vorteil|wünschenswert|idealerweise|optional)", re.I)
REQUIRED_HDR = re.compile(r"(requirement|qualification|what you bring|you bring|your profile|dein profil|ihr profil|must|we.?re looking for|was du mitbringst|was sie mitbringen|anforderung|voraussetzung|responsibilit|your tasks|deine aufgaben|ihre aufgaben|what you.?ll do|tasks|aufgaben)", re.I)
NOISE_TERMS = {"English", "German"}  # tracked but not scored (language handled separately)


def text_of_pdf(p):
    return subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", p, "-"], capture_output=True, text=True).stdout


def has(term, txt):
    return any(re.search(rx, txt, re.I) for rx in V[term])


def posting_terms(job):
    lines = job.splitlines()
    mode = "neutral"; w = {}
    for ln in lines:
        s = ln.strip()
        if 0 < len(s) < 70 and PREFERRED_HDR.search(s):
            mode = "preferred"
        elif 0 < len(s) < 70 and REQUIRED_HDR.search(s):
            mode = "required"
        line_pref = bool(PREFERRED_HDR.search(s))
        for t, rxs in V.items():
            n = sum(len(re.findall(rx, s, re.I)) for rx in rxs)
            if not n:
                continue
            base = 1.0 if (mode == "preferred" or line_pref) else (3.0 if mode == "required" else 2.0)
            w[t] = w.get(t, 0) + base + 0.5 * (n - 1)
    return {t: min(round(x, 1), 8.0) for t, x in w.items() if t not in NOISE_TERMS}


def role_title(job):
    m = re.search(r"^#\s*(.+)$", job, re.M)
    t = (m.group(1) if m else job.splitlines()[0]).strip()
    t = re.split(r"\s[-|–]\s|\(", t)[0]
    return t.strip()[:80]


def main():
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    job = open(a[0], encoding="utf-8", errors="replace").read()
    cv = text_of_pdf(a[1])
    prof_path = PROFILE
    if "--profile" in sys.argv:
        prof_path = sys.argv[sys.argv.index("--profile") + 1]
    prof = open(prof_path, encoding="utf-8").read()
    never = prof.split("NOT evidenced (never claim):")[1].split("\n")[0] if "NOT evidenced (never claim):" in prof else ""
    prof_ok = prof.replace(never, "")
    # evidence = facts sections only (not the tailoring matrix / rules / open questions)
    prof_ok = prof_ok.split("## Tailoring matrix")[0]

    terms = posting_terms(job)
    rows = []
    for t, wt in sorted(terms.items(), key=lambda x: -x[1]):
        in_cv = has(t, cv)
        evid = has(t, prof_ok)
        rows.append({"keyword": t, "weight": wt, "in_cv": in_cv,
                     "status": "MATCHED" if in_cv else ("ADDABLE" if evid else "GAP")})
    tot = sum(r["weight"] for r in rows) or 1
    ach = sum(r["weight"] for r in rows if r["status"] != "GAP") or 1
    got = sum(r["weight"] for r in rows if r["in_cv"])
    got_ach = sum(r["weight"] for r in rows if r["in_cv"] and r["status"] != "GAP")

    # placement checks
    words = re.findall(r"\S+", cv)
    top60 = " ".join(words[:80])  # name+contact+headline+summary start
    title = role_title(job)
    title_words = [w for w in re.findall(r"[A-Za-zÄÖÜäöüß+#./-]{2,}", title) if w.lower() not in {"intern", "internship", "praktikum", "praktikant", "praktikantin", "m/w/d", "f/m/d", "w/m/d", "all", "genders", "and", "the", "for", "im", "bereich", "in", "der", "die", "und", "mit"}]
    title_hits = [w for w in title_words if re.search(re.escape(w), top60, re.I)]
    req_top = [r["keyword"] for r in rows if r["status"] == "MATCHED"][:5]
    top_in_first = [k for k in req_top if has(k, top60)]
    acro = []
    for k, long_ in (("LLM", "large language model"), ("RAG", "retrieval-augmented"), ("NLP", "natural language")):
        if k in terms and re.search(rf"\b{k}", cv) and not re.search(long_, cv, re.I) and terms[k] >= 3:
            acro.append(f"{k} -> also write the long form once ('{long_}...')")

    out = {
        "role_title": title,
        "achievable_score": round(100 * got_ach / ach, 1),
        "raw_score": round(100 * got / tot, 1),
        "matched": [r["keyword"] for r in rows if r["status"] == "MATCHED"],
        "ADDABLE_missing": [f'{r["keyword"]} (w{r["weight"]})' for r in rows if r["status"] == "ADDABLE"],
        "GAP_not_evidenced": [f'{r["keyword"]} (w{r["weight"]})' for r in rows if r["status"] == "GAP"],
        "placement": {
            "title_words_in_header_summary": f"{len(title_hits)}/{len(title_words)} {title_hits}",
            "top5_matched_in_first_80_words": f"{len(top_in_first)}/{len(req_top)} {top_in_first}",
            "acronym_long_form": acro or "ok",
        },
        "todo": [],
    }
    if out["ADDABLE_missing"]:
        out["todo"].append("Add every ADDABLE keyword truthfully (bullet Z-part, summary or Skills), highest weight first.")
    if len(title_hits) < max(1, len(title_words) // 2):
        out["todo"].append(f"Mirror the role title '{title}' in the headline line under the name or in the summary's first sentence (as a role family, not a held title).")
    if len(top_in_first) < min(3, len(req_top)):
        out["todo"].append("Move the top required matched keywords into the headline/summary (first ~80 words).")
    if acro:
        out["todo"].append("Write acronyms with their long form once: " + "; ".join(acro))
    if "--json" in sys.argv:
        print(json.dumps(out, ensure_ascii=False, indent=1))
    else:
        print(f"ROLE: {title}\nACHIEVABLE ATS: {out['achievable_score']}%   RAW ATS: {out['raw_score']}%")
        print("MATCHED:", ", ".join(out["matched"]) or "-")
        print("ADDABLE (add these):", ", ".join(out["ADDABLE_missing"]) or "-")
        print("GAP (never add):", ", ".join(out["GAP_not_evidenced"]) or "-")
        for k, v in out["placement"].items():
            print(f"PLACEMENT {k}: {v}")
        for t in out["todo"]:
            print("TODO:", t)


if __name__ == "__main__":
    main()
