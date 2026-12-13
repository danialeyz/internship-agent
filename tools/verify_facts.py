#!/usr/bin/env python3
"""Fact gate for application documents (idea adapted from career-ops verify-cv-facts).

Usage: verify_facts.py <doc.pdf|.tex|.md> [more docs...]   exit 1 if any FAIL

Checks every candidate-facing document against the sources of truth:
  1. NUMBERS: every quantified claim (e.g. 0.710, 37%, 64K, 7x, 340, 2,400+) must
     appear in the profile or the verified handoff. Years, dates, grant ids are ignored
     if they appear in the sources too; unknown numbers FAIL.
  2. FORBIDDEN facts (never-claim list) and AI-slop phrases -> FAIL / WARN.
Sources: the candidate profile + every documents/cv/candidate_handoff_*.md.
Never-claim patterns: documents/cv/never_claim.txt (one regex per line, gitignored; personal).
"""
import glob, re, subprocess, sys, os

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCES = [f"{R}/.claude/skills/job-application-assistant/01-candidate-profile.md"] + sorted(glob.glob(f"{R}/documents/cv/candidate_handoff_*.md"))
_NC = f"{R}/documents/cv/never_claim.txt"
FORBIDDEN = [l.strip() for l in open(_NC, encoding="utf-8") if l.strip() and not l.startswith("#")] if os.path.exists(_NC) else []
SLOP = ["passionate", "leverag", "spearhead", "synerg", "cutting-edge", "seamless", "results-oriented", "proven track record",
        "fast-paced", "best practices", "robust", "innovative", "delve", "tapestry", "\u2014"]
# numbers we allow everywhere (counts in prose, list markers, page bits)
TRIVIAL = {"0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "12", "20", "24", "100"}


def text_of(p):
    if p.endswith(".pdf"):
        return subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", p, "-"], capture_output=True, text=True).stdout
    t = open(p, encoding="utf-8", errors="replace").read()
    if p.endswith(".tex"):
        t = re.sub(r"(?m)%.*$", "", t)
        t = t.split(r"\begin{document}")[-1]
        t = t.replace(r"\%", "%").replace(r"\texteuro", "EUR").replace("~", " ")
    return t


def norm_nums(t):
    t = t.replace("\u2009", "").replace("\u202f", "")
    out = set()
    for m in re.finditer(r"(?<![\w.])(\d{1,3}(?:[,.]\d{3})+|\d+(?:[.,]\d+)?)\s*(%|[kKM]\b|x\b|\+)?", t):
        n = m.group(1)
        raw = n
        if n.startswith(("0,", "0.")):
            n = n.replace(",", ".")
        elif re.fullmatch(r"\d{1,3}(?:[,.]\d{3})+", n):
            n = n.replace(",", "").replace(".", "")
        n = n.replace(",", ".")
        suf = (m.group(2) or "").lower()
        if suf == "k":
            try: n = str(int(float(n) * 1000))
            except ValueError: pass
        if suf == "m":
            try: n = str(int(float(n) * 1_000_000))
            except ValueError: pass
        out.add((n.rstrip("0").rstrip(".") if "." in n else n, raw + (m.group(2) or "")))
    return out


def main():
    src = "\n".join(open(s, encoding="utf-8").read() for s in SOURCES if os.path.exists(s))
    src_nums = {n for n, _ in norm_nums(src)}
    bad = 0
    for doc in sys.argv[1:]:
        t = text_of(doc)
        # drop contact lines / urls / dates before number checks
        body = re.sub(r"https?://\S+|\S+@\S+|\b(19|20)\d\d\b|\b\d{1,2}[./]\d{1,2}[./](\d{2}){1,2}\b", " ", t)
        body = re.sub(r"(?i)\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{1,2}\b|\b\d{1,2}\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|januar|februar|märz|juni|juli|august)", " ", body)
        body = re.sub(r"(?i)§\s*\d+\w*|\b16b\b|ISO\s*\d+|EPCIS\s*2\.0|PP-OCRv5|Qwen3|DINOv2|GPT-?\d|v\d+(\.\d+)*|\bWeek\s*\d+", " ", body)
        unknown = sorted({raw for n, raw in norm_nums(body) if n not in src_nums and n not in TRIVIAL})
        post = os.path.join(os.path.dirname(doc), "job_posting.md")
        facts = os.path.join(os.path.dirname(doc), "company_facts.md")
        company_facts = []
        if unknown and (os.path.exists(post) or os.path.exists(facts)):
            ptxt = "\n".join(open(p, encoding="utf-8", errors="replace").read() for p in (post, facts) if os.path.exists(p))
            pnums = {n for n, _ in norm_nums(ptxt)}
            company_facts = [u for u in unknown if any(n in pnums for n, raw in norm_nums(u))]
            unknown = [u for u in unknown if u not in company_facts]
        forb = [p for p in FORBIDDEN if re.search(p, t, re.I)]
        slop = [w for w in SLOP if w.lower() in t.lower()]
        status = "FAIL" if (unknown or forb) else ("WARN" if slop else "PASS")
        bad += status == "FAIL"
        print(f"{status}  {os.path.relpath(doc, R) if doc.startswith(R) else doc}")
        if unknown: print("   numbers not in sources:", ", ".join(unknown))
        if company_facts: print("   company facts (from posting/company_facts.md):", ", ".join(company_facts))
        if forb: print("   forbidden:", ", ".join(forb))
        if slop: print("   style:", ", ".join(s if s != "\u2014" else "em-dash" for s in slop))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
