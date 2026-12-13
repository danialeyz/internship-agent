#!/usr/bin/env python3
"""Check whether tracked postings are still open. Read-only (GET requests only), polite pacing.

Sources of URLs: every documents/applications/<company>_<role>/job_posting.md (first URL) and
internships/blue_ocean.json (PASS/FLAG rows). Writes internships/liveness.json (gitignored), which
tools/build_dashboard.py reads to badge postings open/closed:
Usage: python3 tools/check_liveness.py
  { url: {"state": "open"|"closed"|"unknown", "why": str, "checked": "YYYY-MM-DD HH:MM"} }
Never marks a posting closed on 403/429/timeouts (those stay "unknown").
Prints a short delta: newly closed postings since the previous run.
"""
import glob, json, os, re, ssl, sys, time, urllib.error, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "internships", "liveness.json")
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36"
CTX = ssl.create_default_context(); CTX.check_hostname = False; CTX.verify_mode = ssl.CERT_NONE
CLOSED = re.compile(r"no longer accepting applications|no longer available|position has been filled|this job (has been|is) (closed|expired|removed)|"
                    r"job not found|stelle ist (leider )?(nicht mehr|bereits) (verfügbar|besetzt)|nicht mehr verfügbar|"
                    r"diese stellenanzeige ist nicht mehr|derzeit nicht veröffentlicht|page you are looking for (doesn.t|does not) exist|"
                    r"job you are looking for is no longer|this posting is closed|bewerbungsfrist ist abgelaufen", re.I)


def get(url, timeout=15, limit=400_000):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en,de;q=0.8"})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
            return r.status, r.geturl(), r.read(limit).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, url, ""
    except Exception as e:  # timeouts, DNS, TLS
        return 0, url, str(e)[:80]


def check(url):
    u = url.strip()
    m = re.search(r"linkedin\.com/jobs/view/(?:[^/?]*-)?(\d{6,})", u)
    if m:
        code, _, body = get(f"https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{m.group(1)}")
        time.sleep(1.5)
        if code in (404, 410): return "closed", f"LinkedIn {code}"
        if code != 200: return "unknown", f"LinkedIn HTTP {code}"
        return ("closed", "LinkedIn: no longer accepting") if CLOSED.search(body) else ("open", "LinkedIn live")
    m = re.search(r"jobs\.ashbyhq\.com/([^/?#]+)/([0-9a-f-]+)", u)
    if m:
        code, _, body = get(f"https://api.ashbyhq.com/posting-api/job-board/{m.group(1)}", timeout=30, limit=None)
        if code == 200 and len(m.group(2)) == 36:
            return ("open", "Ashby board") if m.group(2) in body else ("closed", "not on Ashby board (may be reposted under a new id)")
        if code == 200:
            return "unknown", "malformed Ashby id in stored URL"
    m = re.search(r"greenhouse\.io/([^/]+)/jobs/(\d+)", u)
    if m:
        code, _, body = get(f"https://boards-api.greenhouse.io/v1/boards/{m.group(1)}/jobs/{m.group(2)}")
        if code == 200: return "open", "Greenhouse API"
        if code == 404: return "closed", "Greenhouse 404"
    m = re.search(r"api\.smartrecruiters\.com/v1/companies/([^/]+)/postings/(\w+)|jobs\.smartrecruiters\.com/([^/]+)/(\w+)", u)
    if m:
        co, pid = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        code, _, body = get(f"https://api.smartrecruiters.com/v1/companies/{co}/postings/{pid.split('-')[0]}")
        if code == 404 or '"active":false' in body.replace(" ", ""): return "closed", "SmartRecruiters inactive"
        if code == 200: return "open", "SmartRecruiters"
    code, final, body = get(u)
    if code in (404, 410): return "closed", f"HTTP {code}"
    if code != 200: return "unknown", f"HTTP {code or body}"
    if re.search(r"personio\.(de|com)/job/\d+", u) and not re.search(r"/job/\d+", final):
        return "closed", "Personio redirected to job list"
    visible = re.sub(r"(?is)<script\b.*?</script>|<style\b.*?</style>", " ", body[:400_000])
    rendered = re.search(r'children\\*"\s*:\s*\\*"(' + CLOSED.pattern + ')', body, re.I)  # Next.js RSC text nodes
    if CLOSED.search(visible) or rendered: return "closed", "closure text on page"
    return "open", f"HTTP 200{' (redirected)' if final.rstrip('/') != u.rstrip('/') else ''}"


def urls():
    seen = {}
    for post in sorted(glob.glob(os.path.join(ROOT, "documents", "applications", "*", "job_posting.md"))):
        if "/_" in post:
            continue
        txt = open(post, encoding="utf-8", errors="replace").read()
        m = re.search(r"(?im)^\W*(?:url|link|apply)\W{0,4}(https?://\S+)", txt) or re.search(r"https?://[^\s)>\]]+", txt)
        if m:
            seen.setdefault((m.group(1) if m.lastindex else m.group(0)).rstrip(".,"), "pack:" + os.path.basename(os.path.dirname(post)))
    f = os.path.join(ROOT, "internships", "blue_ocean.json")
    if os.path.exists(f):
        for r in json.load(open(f, encoding="utf-8")):
            if r.get("url") and r.get("verdict") in ("PASS", "FLAG") and "linkedin.com/company" not in r["url"]:
                seen.setdefault(r["url"], "blue:" + r.get("company", ""))
    return seen


def main():
    prev = json.load(open(OUT)) if os.path.exists(OUT) else {}
    now = time.strftime("%Y-%m-%d %H:%M")
    res, newly = dict(prev), []
    targets = urls()
    for i, (u, label) in enumerate(targets.items()):
        state, why = check(u)
        if state == "unknown" and prev.get(u, {}).get("state") in ("open", "closed"):
            state = prev[u]["state"]; why = f"kept previous ({why})"
        if state == "closed" and prev.get(u, {}).get("state") != "closed":
            newly.append(f"{label} -> {u} ({why})")
        res[u] = {"state": state, "why": why, "checked": now, "label": label}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(res, open(OUT, "w"), indent=1, ensure_ascii=False)
    cnt = {}
    for u in targets:
        cnt[res[u]["state"]] = cnt.get(res[u]["state"], 0) + 1
    print(f"LIVENESS {now}: checked {len(targets)} postings -> {cnt}")
    print("NEWLY CLOSED:" if newly else "NEWLY CLOSED: none")
    for n in newly:
        print("  -", n)


if __name__ == "__main__":
    main()
