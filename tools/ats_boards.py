#!/usr/bin/env python3
"""Poll public ATS job boards for new student / intern roles. Read-only GET requests, no login.

Startups and Mittelstand companies often post only on their own applicant-tracking board
(Ashby, Personio, Greenhouse, Lever, SmartRecruiters, Recruitee, Workable, Teamtailor), never on
LinkedIn or StepStone. Every one of these ATSs has a public JSON/XML feed, so a list of company
boards can be checked daily in a few minutes, with the full posting text included.

Boards : tools/ats_boards.json (a starter list of 245 boards with tech roles in Germany) plus
         internships/ats_boards_extra.json if present (your own additions, same shape:
         [{"ats": "ashby", "slug": "company-slug"}]).
Skips  : postings already known: URLs in documents/applications/*/job_posting.md and in
         internships/ats_seen.json (written by this tool, so each run only reports new postings).
Output : internships/ats_candidates_<date>.json with title, company, location, url and the full
         description, for you or your agent to read and gate. The tool does NOT judge eligibility.

Find more boards with web searches such as
  site:jobs.ashbyhq.com "working student" Berlin
  site:jobs.personio.de Werkstudent KI
and add {"ats", "slug"} entries to internships/ats_boards_extra.json.

Usage: ats_boards.py [--ats personio,ashby] [--limit N] [--all-roles] [--country de] [--no-seen]
Pacing: requests are sequential; Personio rate-limits hard (2.5 s between boards), others 0.6 s.
"""
import argparse
import datetime
import glob
import html
import json
import os
import re
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOARDS = os.path.join(ROOT, "tools", "ats_boards.json")
OUTDIR = os.path.join(ROOT, "internships")
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
DELAY = {"personio": 2.5}

STUDENT = re.compile(r"werkstudent|working student|praktik|intern\b|internship|studentische|student assistant|student job|"
                     r"hilfskraft|hiwi|founder'?s'? associate|studierende", re.I)
NOT = re.compile(r"\b(senior|lead|head of|principal|director|abschlussarbeit|thesis|masterarbeit|bachelorarbeit|ausbildung|"
                 r"duales studium|dual study)\b", re.I)
TECH = re.compile(r"\b(ai|ki|ml|llm|genai|data|daten|software|developer|entwickl\w*|engineer\w*|full[- ]?stack|backend|frontend|"
                  r"web|python|informatik|it\b|digital\w*|automati\w*|product|produkt|analytics|analyst|machine learning|cloud|"
                  r"devops|platform|forward deployed|founder'?s'? associate|venture|innovation|research|tech\w*)", re.I)
NONTECH = re.compile(r"marketing|finance|accounting|tax\b|steuer|legal|recht|\bhr\b|people|culture|recruit|talent|sales|vertrieb|"
                     r"purchasing|einkauf|events?\b|\bpr\b|communication|kommunikation|soldering|mechanical|mechanik|"
                     r"manufacturing|office manag", re.I)
DE = re.compile(r"germany|deutschland|\bDE\b|remote|berlin|hamburg|bremen|m[üu]nchen|munich|k[öo]ln|cologne|frankfurt|stuttgart|"
                r"hannover|leipzig|dresden|d[üu]sseldorf|karlsruhe|n[üu]rnberg|essen|dortmund|bonn|mannheim|heidelberg|aachen|"
                r"potsdam|oldenburg|osnabr[üu]ck|kiel|augsburg|ulm|freiburg|w[üu]rzburg|erlangen|darmstadt|mainz|wiesbaden|jena|"
                r"regensburg|ingolstadt|walldorf|garching|bochum|m[üu]nster|bielefeld|kassel|braunschweig|wolfsburg|g[öo]ttingen|"
                r"rostock|l[üu]beck|magdeburg|chemnitz|paderborn", re.I)


# ------------------------------------------------------------------ fetchers
def get(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json, text/html, */*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def strip(s):
    s = re.sub(r"<(br|/p|/li|/h\d|/div)[^>]*>", "\n", s or "", flags=re.I)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    return re.sub(r"[ \t\xa0]+", " ", re.sub(r"\n\s*\n+", "\n", s)).strip()


def greenhouse(slug):
    err = ""
    for base in ("https://boards-api.greenhouse.io", "https://boards-api.eu.greenhouse.io"):
        try:
            d = json.loads(get(f"{base}/v1/boards/{slug}/jobs?content=true"))
            return [dict(title=j["title"], location=(j.get("location") or {}).get("name", ""), url=j.get("absolute_url"),
                         desc=strip(html.unescape(j.get("content", ""))), updated=j.get("updated_at"), company=slug)
                    for j in d.get("jobs", [])]
        except Exception as e:  # try the EU host next
            err = str(e)
    raise RuntimeError(err)


def lever(slug):
    err = ""
    for base in ("https://api.lever.co", "https://api.eu.lever.co"):
        try:
            d = json.loads(get(f"{base}/v0/postings/{slug}?mode=json"))
            if isinstance(d, dict):
                raise RuntimeError("not found")
            out = []
            for j in d:
                c = j.get("categories") or {}
                desc = (j.get("descriptionPlain") or "") + "\n" + "\n".join(
                    li.get("text", "") + "\n" + strip(li.get("content", "")) for li in j.get("lists", [])) + "\n" + (j.get("additionalPlain") or "")
                out.append(dict(title=j["text"], location=c.get("location", "") + " | " + ",".join(c.get("allLocations") or []),
                                url=j.get("hostedUrl"), desc=desc, updated=j.get("createdAt"), company=slug))
            return out
        except Exception as e:
            err = str(e)
    raise RuntimeError(err)


def ashby(slug):
    d = json.loads(get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true"))
    out = []
    for j in d.get("jobs", []):
        locs = [j.get("location", "")] + [x.get("location", "") for x in j.get("secondaryLocations") or []]
        addr = (j.get("address") or {}).get("postalAddress") or {}
        out.append(dict(title=j["title"], location=" | ".join(x for x in locs if x) + " " + str(addr.get("addressCountry", "")),
                        url=j.get("jobUrl"), desc=j.get("descriptionPlain") or strip(j.get("descriptionHtml", "")),
                        updated=j.get("publishedAt"), company=slug))
    return out


def personio(slug):
    out, err = {}, ""
    for lang in ("en", "de"):
        t = None
        for tld in ("de", "com"):
            try:
                t = get(f"https://{slug}.jobs.personio.{tld}/xml?language={lang}")
                break
            except Exception as e:
                err = str(e)
        if not t:
            continue
        for p in re.findall(r"<position>(.*?)</position>", t, re.S):
            def g(tag):
                m = re.search(rf"<{tag}>(.*?)</{tag}>", p, re.S)
                return html.unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", m.group(1))) if m else ""
            pid = g("id")
            descs = re.findall(r"<name>\s*(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?\s*</name>\s*<value>\s*<!\[CDATA\[(.*?)\]\]>\s*</value>", p, re.S)
            desc = "\n".join(n + "\n" + strip(v) for n, v in descs)
            if pid in out:
                out[pid]["desc"] = out[pid]["desc"] or desc
                continue
            office = g("office") + " " + ",".join(re.findall(r"<additionalOffice>(.*?)</additionalOffice>", p))
            out[pid] = dict(title=g("name"), location=office, url=f"https://{slug}.jobs.personio.de/job/{pid}", desc=desc,
                            updated=g("createdAt"), company=g("subcompany") or slug)
    if not out and err:
        raise RuntimeError(err)
    return list(out.values())


def smartrecruiters(slug, country="de"):
    out, off = [], 0
    while True:
        d = json.loads(get(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit=100&offset={off}&country={country}"))
        for j in d.get("content", []):
            loc = j.get("location") or {}
            out.append(dict(id=j["id"], title=j["name"], location=f"{loc.get('city', '')}, {loc.get('country', '')} remote={loc.get('remote')}",
                            url=f"https://jobs.smartrecruiters.com/{slug}/{j['id']}", desc="", updated=j.get("releasedDate"),
                            company=(j.get("company") or {}).get("name", slug)))
        off += 100
        if off >= d.get("totalFound", 0) or off > 1500:
            return out


def recruitee(slug):
    d = json.loads(get(f"https://{slug}.recruitee.com/api/offers/"))
    return [dict(title=j["title"], location=f"{j.get('city', '')}, {j.get('country', '')} remote={j.get('remote')}", url=j.get("careers_url"),
                 desc=strip(j.get("description", "")) + "\n" + strip(j.get("requirements", "")), updated=j.get("published_at"),
                 company=j.get("company_name") or slug) for j in d.get("offers", [])]


def workable(slug):
    d = json.loads(get(f"https://apply.workable.com/api/v1/widget/accounts/{slug}?details=true"))
    return [dict(title=j["title"], location=f"{j.get('city', '')}, {j.get('country', '')} telecommuting={j.get('telecommuting')}",
                 url=j.get("url") or j.get("application_url"), desc=strip(j.get("description", "")), updated=j.get("published_on"),
                 company=d.get("name") or slug) for j in d.get("jobs", [])]


def teamtailor(slug):
    t = get(f"https://{slug}.teamtailor.com/jobs.rss")
    out = []
    for it in re.findall(r"<item>(.*?)</item>", t, re.S):
        def g(tag):
            m = re.search(rf"<{tag}[^>]*>(.*?)</{tag}>", it, re.S)
            return html.unescape(m.group(1).replace("<![CDATA[", "").replace("]]>", "")) if m else ""
        locs = " ".join(re.findall(r"<tt:city>(.*?)</tt:city>", it) + re.findall(r"<tt:country>(.*?)</tt:country>", it))
        out.append(dict(title=g("title"), location=locs, url=g("link"), desc=strip(g("description")), updated=g("pubDate"), company=slug))
    return out


FETCHERS = dict(greenhouse=greenhouse, lever=lever, ashby=ashby, personio=personio, smartrecruiters=smartrecruiters,
                recruitee=recruitee, workable=workable, teamtailor=teamtailor)


# ------------------------------------------------------------------ poller
def norm_url(u):
    return (u or "").split("?")[0].rstrip("/").lower()


def wanted(job, all_roles=False):
    t, loc = job.get("title") or "", job.get("location") or ""
    if not STUDENT.search(t) or NOT.search(t):
        return False
    if not all_roles and (not TECH.search(t) or (NONTECH.search(t) and not re.search(r"\b(ai|ki|data|software|automati\w*)\b", t, re.I))):
        return False
    return bool(DE.search(loc) or (not loc.strip() and DE.search((job.get("desc") or "")[:600])))


def load_boards(only=None):
    boards = json.load(open(BOARDS, encoding="utf-8"))
    extra = os.path.join(OUTDIR, "ats_boards_extra.json")
    if os.path.exists(extra):
        boards += json.load(open(extra, encoding="utf-8"))
    seen, out = set(), []
    for b in boards:
        k = (b.get("ats"), b.get("slug"))
        if k in seen or b.get("ats") not in FETCHERS or (only and b["ats"] not in only):
            continue
        seen.add(k)
        out.append(b)
    return out


def known_urls():
    urls = set()
    for jp in glob.glob(os.path.join(ROOT, "documents", "applications", "*", "job_posting.md")):
        for m in re.finditer(r"https?://[^\s)>\]]+", open(jp, encoding="utf-8", errors="replace").read()):
            urls.add(norm_url(m.group(0).rstrip(".,")))
    return urls


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ats", help="comma-separated ATS names to poll (default: all)")
    ap.add_argument("--limit", type=int, default=10 ** 6, help="poll at most N boards")
    ap.add_argument("--all-roles", action="store_true", help="keep non-tech student roles too")
    ap.add_argument("--country", default="de", help="SmartRecruiters country filter (default de)")
    ap.add_argument("--no-seen", action="store_true", help="ignore internships/ats_seen.json and report everything")
    a = ap.parse_args()
    os.makedirs(OUTDIR, exist_ok=True)
    boards = load_boards(set(a.ats.split(",")) if a.ats else None)[: a.limit]
    seen_path = os.path.join(OUTDIR, "ats_seen.json")
    seen = set() if a.no_seen or not os.path.exists(seen_path) else set(json.load(open(seen_path, encoding="utf-8")))
    skip = seen | known_urls()
    cands, stats = [], {"boards": len(boards), "ok": 0, "failed": 0, "jobs": 0, "matching": 0, "new": 0}
    for i, b in enumerate(boards):
        try:
            fn = FETCHERS[b["ats"]]
            jobs = fn(b["slug"], a.country) if b["ats"] == "smartrecruiters" else fn(b["slug"])
            stats["ok"] += 1
        except Exception as e:  # one dead board never stops the run
            print(f"  {b['ats']}/{b['slug']}: {str(e)[:80]}", file=sys.stderr)
            stats["failed"] += 1
            jobs = []
        stats["jobs"] += len(jobs)
        for j in jobs:
            if not wanted(j, a.all_roles):
                continue
            stats["matching"] += 1
            u = norm_url(j.get("url"))
            if u in skip:
                continue
            skip.add(u)
            if b["ats"] == "smartrecruiters" and j.get("id"):
                try:
                    secs = (json.loads(get(f"https://api.smartrecruiters.com/v1/companies/{b['slug']}/postings/{j['id']}")).get("jobAd") or {}).get("sections") or {}
                    j["desc"] = "\n".join(strip((v or {}).get("text", "")) for v in secs.values())
                except Exception:
                    pass
            stats["new"] += 1
            cands.append({"ats": b["ats"], "board": b["slug"], "company": j.get("company") or b["slug"], "title": j.get("title"),
                          "location": j.get("location"), "url": j.get("url"), "updated": str(j.get("updated") or ""),
                          "desc": (j.get("desc") or "")[:8000]})
        time.sleep(DELAY.get(b["ats"], 0.6))
        if (i + 1) % 25 == 0:
            print(f"{i + 1}/{len(boards)} boards, {stats['new']} new", flush=True)
    out = os.path.join(OUTDIR, f"ats_candidates_{datetime.date.today().isoformat()}.json")
    json.dump(cands, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(sorted(seen | {norm_url(c["url"]) for c in cands}), open(seen_path, "w", encoding="utf-8"), indent=0)
    print(json.dumps(stats))
    print(out)


if __name__ == "__main__":
    main()
