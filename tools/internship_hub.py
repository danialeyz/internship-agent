#!/usr/bin/env python3
"""Internship Hub: a local web interface over the job-search files.

  python3 tools/internship_hub.py [--port 8765] [--open]

Serves one page on http://127.0.0.1:<port> with six views - Today (agenda,
stats, next actions), Board (tracker kanban, drag to change status), Discover
(/rank's shortlist), Deadlines (program watchlist + .ics export), Network
(referral / coffee-chat contacts) and Prep (OA and interview practice log).

It never runs Claude and never touches the network: the buttons copy the
slash command to paste into Claude Code (`/apply <url>`, `/outreach acme`...).
Writes go only through internship_data.py (the three internships/*.csv files,
and the tracker's status column).

Safety: binds to 127.0.0.1 only; rejects requests whose Host header is not
the loopback address it serves (DNS-rebinding guard); every write needs the
per-run token embedded in the page, which another site's page cannot read.
"""
from __future__ import annotations

import argparse
import json
import secrets
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import internship_calendar as cal  # noqa: E402
import internship_data as data  # noqa: E402

MAX_BODY = 64 * 1024


def state(root: Path | None = None) -> dict:
    return {
        "agenda": cal.agenda(root, days=45),
        "stats": cal.stats(root),
        "tracker": data.load_tracker(root),
        "tracker_statuses": data.TRACKER_STATUSES,
        "ranked": data.load_ranked(root),
        "watchlist": data.load("watchlist", root),
        "contacts": data.load("contacts", root),
        "prep": data.load("prep", root),
        "schemas": {k: {"fields": v["fields"], "choices": {c: list(o) for c, o in v["choices"].items()},
                        "dates": list(v["dates"]), "key": list(v["key"] or [])}
                    for k, v in data.SCHEMAS.items()},
    }


def make_handler(token: str, port: int, root: Path | None = None):
    allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        server_version = "InternshipHub/1.0"

        def log_message(self, fmt, *args):  # quiet: one line per write only
            pass

        def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                             "connect-src 'self'; img-src data:; base-uri 'none'; "
                             "frame-ancestors 'none'")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, obj):
            self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def _host_ok(self) -> bool:
            if self.headers.get("Host", "") not in allowed_hosts:
                self._send(421, b"wrong host", "text/plain")
                return False
            return True

        def do_GET(self):
            if not self._host_ok():
                return
            path = self.path.split("?", 1)[0]
            if path == "/":
                self._send(200, PAGE.replace("__TOKEN__", token).encode("utf-8"), "text/html; charset=utf-8")
            elif path == "/api/state":
                self._json(200, state(root))
            elif path == "/deadlines.ics":
                self._send(200, cal.to_ics(root).encode("utf-8"), "text/calendar; charset=utf-8",
                           {"Content-Disposition": 'attachment; filename="internship-deadlines.ics"'})
            else:
                self._send(404, b"not found", "text/plain")

        def do_POST(self):
            if not self._host_ok():
                return
            origin = self.headers.get("Origin")
            if origin and origin.split("://", 1)[-1] not in allowed_hosts:
                return self._json(403, {"error": "cross-origin request refused"})
            if not secrets.compare_digest(self.headers.get("X-Hub-Token", ""), token):
                return self._json(403, {"error": "missing or wrong token - reload the page"})
            if "application/json" not in self.headers.get("Content-Type", ""):
                return self._json(415, {"error": "send JSON"})
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = -1
            if not 0 < length <= MAX_BODY:
                return self._json(413, {"error": "body missing or too large"})
            try:
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                if not isinstance(body, dict):
                    raise data.DataError("body must be a JSON object")
                path = self.path.split("?", 1)[0]
                if path == "/api/tracker/status":
                    row = data.set_tracker_status(int(body.get("row", -1)), str(body.get("status", "")),
                                                  str(body.get("company", "")), str(body.get("role", "")), root)
                    result = {"ok": True, "row": row}
                elif path in ("/api/watchlist", "/api/contacts", "/api/prep"):
                    kind = path.rsplit("/", 1)[1]
                    record = body.get("record")
                    if not isinstance(record, dict):
                        raise data.DataError("record must be an object")
                    record = {k: v for k, v in record.items() if k in data.SCHEMAS[kind]["fields"]}
                    if body.get("delete") is not None:
                        data.delete(kind, int(body["delete"]), root)
                        result = {"ok": True, "action": "deleted"}
                    elif body.get("replace") is not None:
                        row = data.replace(kind, int(body["replace"]), record, root)
                        result = {"ok": True, "action": "updated", "row": row}
                    else:
                        action, row = data.upsert(kind, record, root)
                        result = {"ok": True, "action": action, "row": row}
                else:
                    return self._json(404, {"error": "unknown endpoint"})
            except (data.DataError, ValueError, TypeError) as exc:
                return self._json(400, {"error": str(exc)})
            print(f"hub: {self.path} -> {result.get('action', 'status')}", flush=True)
            self._json(200, result)

    return Handler


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Local Internship Hub web interface")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--open", action="store_true", help="open the hub in the default browser")
    ap.add_argument("--root", type=Path, default=None, help=argparse.SUPPRESS)  # tests / demo data
    args = ap.parse_args(argv)
    token = secrets.token_urlsafe(24)
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(token, args.port, args.root))
    except OSError as exc:
        print(f"internship_hub: cannot listen on 127.0.0.1:{args.port} ({exc}). "
              f"Is the hub already running? Try --port {args.port + 1}.", file=sys.stderr)
        return 1
    url = f"http://127.0.0.1:{args.port}/"
    print(f"Internship Hub running at {url}  (Ctrl+C to stop)", flush=True)
    if args.open:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Internship Hub</title>
<style>
:root{--bg:#f6f7f9;--card:#fff;--fg:#17202a;--muted:#667085;--line:#e4e7ec;--accent:#2a9d8f;--accent2:#e9c46a;
--bad:#d1495b;--warn:#f4a261;--good:#2a9d8f;--chip:#eef2f6;--shadow:0 1px 2px rgba(16,24,40,.06)}
@media (prefers-color-scheme:dark){:root{--bg:#0f1419;--card:#171d24;--fg:#e6edf3;--muted:#8b98a5;--line:#2a333d;
--chip:#222b35;--shadow:none}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
header{display:flex;align-items:center;gap:16px;padding:14px 22px;border-bottom:1px solid var(--line);background:var(--card);position:sticky;top:0;z-index:5}
header h1{font-size:17px;margin:0;white-space:nowrap}header h1 span{color:var(--accent)}
nav{display:flex;gap:4px;flex-wrap:wrap}nav button{border:0;background:none;color:var(--muted);padding:7px 12px;border-radius:8px;cursor:pointer;font:inherit}
nav button.on{background:var(--chip);color:var(--fg);font-weight:600}
main{padding:20px 22px;max-width:1400px;margin:0 auto}
.grid{display:grid;gap:14px}.g4{grid-template-columns:repeat(auto-fit,minmax(160px,1fr))}.g2{grid-template-columns:repeat(auto-fit,minmax(380px,1fr))}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;box-shadow:var(--shadow)}
.card h2{font-size:14px;margin:0 0 10px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:.04em}
.kpi b{display:block;font-size:26px}.kpi span{color:var(--muted);font-size:12px}
table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:7px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--muted);font-weight:600;font-size:12px}tr:last-child td{border-bottom:0}
.chip{display:inline-block;padding:1px 8px;border-radius:99px;background:var(--chip);font-size:12px;white-space:nowrap}
.bad{background:color-mix(in srgb,var(--bad) 18%,transparent);color:var(--bad)}.warn{background:color-mix(in srgb,var(--warn) 22%,transparent)}
.good{background:color-mix(in srgb,var(--good) 18%,transparent);color:var(--good)}
.btn{border:1px solid var(--line);background:var(--card);color:var(--fg);border-radius:8px;padding:5px 10px;cursor:pointer;font:inherit;font-size:13px}
.btn:hover{border-color:var(--accent)}.btn.pri{background:var(--accent);border-color:var(--accent);color:#fff}
.row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}.sp{flex:1}.muted{color:var(--muted)}a{color:var(--accent)}
.board{display:grid;grid-template-columns:repeat(6,minmax(180px,1fr));gap:12px;overflow-x:auto}
.col{background:var(--chip);border-radius:12px;padding:10px;min-height:300px}.col h3{margin:0 0 8px;font-size:13px;display:flex;justify-content:space-between}
.col.drop{outline:2px dashed var(--accent)}
.tile{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:9px;margin-bottom:8px;cursor:grab}
.tile b{display:block}.tile small{color:var(--muted)}
dialog{border:1px solid var(--line);border-radius:14px;background:var(--card);color:var(--fg);padding:20px;width:min(520px,92vw)}
dialog::backdrop{background:rgba(0,0,0,.35)}label{display:block;font-size:12px;color:var(--muted);margin:8px 0 3px}
input,select,textarea{width:100%;padding:7px 9px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--fg);font:inherit}
.toast{position:fixed;bottom:18px;right:18px;background:var(--fg);color:var(--bg);padding:9px 14px;border-radius:9px;opacity:0;transition:.25s;pointer-events:none}
.toast.on{opacity:1}.empty{color:var(--muted);padding:18px;text-align:center}
.heat{display:flex;gap:3px;flex-wrap:wrap}.heat i{width:13px;height:13px;border-radius:3px;background:var(--chip);display:block}
ul.tight{margin:0;padding-left:18px}
</style></head><body>
<header><h1>🐦 Internship <span>Hub</span></h1><nav id="nav"></nav><div class="sp"></div>
<button class="btn" onclick="load()">↻ Refresh</button></header>
<main id="main"></main><div class="toast" id="toast"></div>
<dialog id="dlg"><form id="dlgform" method="dialog"></form></dialog>
<script>
const TOKEN="__TOKEN__";let S=null,VIEW=location.hash.slice(1)||"today";
const VIEWS={today:"Today",board:"Board",discover:"Discover",deadlines:"Deadlines",network:"Network",prep:"Prep",commands:"Commands"};
const COLS=[["drafted","Drafted"],["applied","Applied"],["interview","Interviewing"],["offer","Offer"],["hired","Accepted"],["closed","Closed"]];
const CLOSED=["rejected","no_response","offer_declined","withdrawn"];
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const safeUrl=u=>/^https?:\/\//i.test(u||"")?u:"";
const link=(u,t)=>safeUrl(u)?`<a href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(t||"open")}</a>`:esc(t||"");
function toast(m){const t=document.getElementById("toast");t.textContent=m;t.classList.add("on");setTimeout(()=>t.classList.remove("on"),2200)}
async function copy(cmd){try{await navigator.clipboard.writeText(cmd);toast("Copied: "+cmd+"  → paste into Claude Code")}catch(e){prompt("Copy this into Claude Code:",cmd)}}
async function post(path,body){const r=await fetch(path,{method:"POST",headers:{"Content-Type":"application/json","X-Hub-Token":TOKEN},body:JSON.stringify(body)});
 const j=await r.json();if(!r.ok){toast("⚠ "+(j.error||r.status));throw new Error(j.error)}return j}
async function load(){S=await (await fetch("/api/state")).json();render()}
function dueChip(d){if(d==null)return"";const c=d<0?"bad":d<=3?"bad":d<=10?"warn":"";return `<span class="chip ${c}">${d<0?Math.abs(d)+"d ago":d===0?"today":"in "+d+"d"}</span>`}
function cmdBtn(cmd,label){return `<button class="btn" data-cmd="${esc(cmd)}">${esc(label||cmd)}</button>`}
function nav(){document.getElementById("nav").innerHTML=Object.entries(VIEWS).map(([k,v])=>`<button class="${k===VIEW?"on":""}" data-view="${k}">${v}</button>`).join("")}
function render(){nav();document.getElementById("main").innerHTML=(R[VIEW]||R.today)();wire()}
function wire(){document.querySelectorAll("[data-view]").forEach(b=>b.onclick=()=>{VIEW=b.dataset.view;location.hash=VIEW;render()});
 document.querySelectorAll("[data-cmd]").forEach(b=>b.onclick=()=>copy(b.dataset.cmd));
 document.querySelectorAll("[data-edit]").forEach(b=>b.onclick=()=>{const[k,i]=b.dataset.edit.split(":");editor(k,i===""?null:+i)});
 document.querySelectorAll("[data-watch]").forEach(b=>b.onclick=()=>{const r=S.ranked[+b.dataset.watch];editor("watchlist",null,{company:r.company,program:r.title,url:r.url,closes:r.deadline||""})});
 if(VIEW==="board")wireBoard()}
const R={};
R.today=()=>{const s=S.stats,a=S.agenda;const k=(n,l)=>`<div class="card kpi"><b>${n}</b><span>${l}</span></div>`;
 const ev=(list,empty)=>list.length?`<table>${list.map(e=>`<tr><td>${dueChip(e.days)}</td><td><span class="chip">${esc(e.kind)}</span></td><td><b>${link(e.url,e.title)}</b><br><small class="muted">${esc(e.detail)}</small></td></tr>`).join("")}</table>`:`<div class="empty">${empty}</div>`;
 const act=[];if(!S.tracker.length&&!S.watchlist.length)act.push(["/setup","Build your profile first"]);
 act.push(["/internships","Find new internship postings"]);if(S.ranked.length)act.push(["/rank","Score the latest scrape"]);
 if(a.overdue.length||a.upcoming.length)act.push(["/deadlines","Review deadlines"]);
 if(S.contacts.some(c=>c.status==="to_contact"))act.push(["/outreach","Draft pending outreach"]);
 if(S.tracker.some(t=>t.status==="interview"))act.push(["/oa-prep","Prep for an upcoming round"]);
 if(S.tracker.some(t=>["applied","interview"].includes(t.status)))act.push(["/outcome followup","Chase quiet applications"]);
 return `<div class="grid g4">${k(s.applications,"applications")}${k((s.applications_by_status.interview||0)+(s.applications_by_status.offer||0),"interviewing / offers")}${k(S.watchlist.length,"programs watched")}${k(s.replies+" / "+s.contacts,"replies / contacts")}${k(s.referrals,"referrals")}${k(s.prep_streak_days+"🔥","day prep streak")}${k(s.prep_minutes_7d,"prep minutes (7d)")}</div>
 <div class="grid g2" style="margin-top:14px"><div class="card"><h2>Overdue</h2>${ev(a.overdue,"Nothing overdue 🎉")}</div>
 <div class="card"><h2>Next 45 days</h2>${ev(a.upcoming,"No dated events. Add programs in Deadlines.")}</div>
 <div class="card"><h2>Open right now</h2>${a.open_now.length?`<table>${a.open_now.map(o=>`<tr><td><b>${link(o.url,o.company)}</b> ${esc(o.program)}</td><td>${o.closes?dueChip(Math.round((new Date(o.closes)-new Date(a.today))/864e5)):'<span class="chip">rolling</span>'}</td><td>${o.url?cmdBtn("/apply "+o.url,"/apply"):""}</td></tr>`).join("")}</table>`:'<div class="empty">No watched program is open.</div>'}</div>
 <div class="card"><h2>Suggested next steps</h2>${act.map(([c,l])=>`<div class="row" style="margin-bottom:6px">${cmdBtn(c)}<span class="muted">${l}</span></div>`).join("")}</div></div>`};
R.board=()=>{const by={};COLS.forEach(([k])=>by[k]=[]);S.tracker.forEach(t=>{const s=(t.status||"").toLowerCase().replace(/ /g,"_");(by[CLOSED.includes(s)?"closed":(by[s]?s:"applied")]).push(t)});
 if(!S.tracker.length)return `<div class="card empty">No applications yet. Run ${cmdBtn("/apply <url>")} on a posting, or ${cmdBtn("/internships")} to find some.</div>`;
 return `<p class="muted">Drag a card to change its status (writes the status column of job_search_tracker.csv). Dropping on Closed asks why.</p><div class="board">${COLS.map(([k,l])=>`<div class="col" data-col="${k}"><h3>${l}<span class="chip">${by[k].length}</span></h3>${by[k].map(t=>`<div class="tile" draggable="true" data-row="${t._row}"><b>${esc(t.company)}</b>${esc(t.role)}<br><small>${esc(t.date)}${t.deadline?" · due "+esc(t.deadline):""}${CLOSED.includes(t.status)?" · "+esc(t.status):""}</small><div class="row" style="margin-top:6px">${t.status==="interview"?cmdBtn("/oa-prep "+t.company,"prep")+cmdBtn("/interview "+t.company,"interview"):""}${cmdBtn("/outcome "+t.company,"outcome")}</div></div>`).join("")}</div>`).join("")}</div>`};
function wireBoard(){let drag=null;document.querySelectorAll(".tile").forEach(t=>t.ondragstart=e=>{drag=+t.dataset.row;e.dataTransfer.setData("text/plain",t.dataset.row)});
 document.querySelectorAll(".col").forEach(c=>{c.ondragover=e=>{e.preventDefault();c.classList.add("drop")};c.ondragleave=()=>c.classList.remove("drop");
 c.ondrop=async e=>{e.preventDefault();c.classList.remove("drop");const t=S.tracker.find(x=>x._row===drag);if(!t)return;let st=c.dataset.col;
 if(st==="closed"){st=prompt("Closed how? rejected / no_response / offer_declined / withdrawn","rejected");if(!st)return}
 await post("/api/tracker/status",{row:t._row,status:st,company:t.company,role:t.role});toast(`${t.company} → ${st}`);
 if(["interview","offer","rejected"].includes(st))setTimeout(()=>toast("Tip: run /outcome "+t.company+" to archive the stage details"),2300);load()}})}
R.discover=()=>S.ranked.length?`<div class="card"><h2>From /scrape and /rank (not applied yet)</h2><table><tr><th>Score</th><th>Role</th><th>Strengths / gaps</th><th>Deadline</th><th></th></tr>${S.ranked.map((r,i)=>`<tr><td>${r.score!=null?`<span class="chip ${r.score>=75?"good":r.score>=60?"":"warn"}">${r.score}</span><br><small class="muted">${esc(r.verdict)}</small>`:'<span class="chip">unranked</span>'}</td><td><b>${link(r.url,r.title)}</b><br>${esc(r.company)} <small class="muted">${esc(r.location)}</small></td><td><ul class="tight">${r.strengths.map(s=>`<li>${esc(s)}</li>`).join("")}${r.gaps.map(s=>`<li class="muted">gap: ${esc(s)}</li>`).join("")}</ul></td><td>${r.deadline?esc(r.deadline):""}</td><td class="row">${r.url?cmdBtn("/apply "+r.url,"/apply"):""}<button class="btn" data-watch="${i}">+ watch</button></td></tr>`).join("")}</table></div>`
 :`<div class="card empty">Nothing scraped yet. Run ${cmdBtn("/internships")} then ${cmdBtn("/rank")}.</div>`;
function tableOf(kind,rows,cols,extra){return `<table><tr>${cols.map(c=>`<th>${c.replace("_"," ")}</th>`).join("")}<th></th></tr>${rows.map((r,i)=>`<tr>${cols.map(c=>`<td>${c==="url"?(safeUrl(r[c])?link(r[c],"link"):""):(S.schemas[kind].dates.includes(c)&&r[c]?esc(r[c])+" "+dueChip(Math.round((new Date(r[c])-new Date(S.agenda.today))/864e5)):esc(r[c]))}</td>`).join("")}<td class="row"><button class="btn" data-edit="${kind}:${i}">edit</button>${extra?extra(r):""}</td></tr>`).join("")}</table>`}
R.deadlines=()=>`<div class="row" style="margin-bottom:12px"><button class="btn pri" data-edit="watchlist:">+ Add program</button>${cmdBtn("/deadlines","/deadlines (let Claude research dates)")}<a class="btn" href="/deadlines.ics">⬇ Calendar (.ics)</a></div>
 <div class="card">${S.watchlist.length?tableOf("watchlist",S.watchlist,["company","program","track","opens","closes","status","priority","url"],r=>r.url?cmdBtn("/apply "+r.url,"/apply"):""):'<div class="empty">Track internship programs (e.g. big-tech summer programs that open in August-October) so you apply the day they open.</div>'}</div>`;
R.network=()=>`<div class="row" style="margin-bottom:12px"><button class="btn pri" data-edit="contacts:">+ Add contact</button>${cmdBtn("/outreach","/outreach (draft messages)")}</div>
 <div class="card">${S.contacts.length?tableOf("contacts",S.contacts,["name","company","role","purpose","channel","status","next_followup","notes"],r=>cmdBtn("/outreach "+r.company+" "+r.name,"draft")):'<div class="empty">Referrals are the strongest internship channel. Log alumni, recruiters and engineers you want to reach.</div>'}</div>`;
R.prep=()=>{const days=[];const t=new Date(S.agenda.today);const by={};S.prep.forEach(p=>by[p.date]=(by[p.date]||0)+(+p.minutes||30));
 for(let i=83;i>=0;i--){const d=new Date(t-i*864e5).toISOString().slice(0,10);const m=by[d]||0;days.push(`<i title="${d}: ${m} min" style="background:${m?`color-mix(in srgb,var(--accent) ${Math.min(100,25+m)}%,transparent)`:""}"></i>`)}
 const topics={};S.prep.forEach(p=>{if(p.topic){topics[p.topic]=topics[p.topic]||{n:0,ok:0};topics[p.topic].n++;if(p.result==="solved")topics[p.topic].ok++}});
 return `<div class="row" style="margin-bottom:12px"><button class="btn pri" data-edit="prep:">+ Log practice</button>${cmdBtn("/oa-prep","/oa-prep (build a plan)")}</div>
 <div class="grid g2"><div class="card"><h2>Last 12 weeks</h2><div class="heat">${days.join("")}</div><p class="muted">${S.stats.prep_streak_days} day streak · ${S.stats.prep_minutes_7d} min this week</p></div>
 <div class="card"><h2>Topics</h2>${Object.keys(topics).length?`<table>${Object.entries(topics).sort((a,b)=>a[1].ok/a[1].n-b[1].ok/b[1].n).map(([k,v])=>`<tr><td>${esc(k)}</td><td>${v.ok}/${v.n} solved</td><td><span class="chip ${v.ok/v.n<.5?"bad":v.ok/v.n<.8?"warn":"good"}">${Math.round(100*v.ok/v.n)}%</span></td></tr>`).join("")}</table>`:'<div class="empty">Weakest topics show up here first.</div>'}</div></div>
 <div class="card" style="margin-top:14px">${S.prep.length?tableOf("prep",S.prep.slice().reverse(),["date","company","kind","topic","item","result","minutes"]).replace(/data-edit="prep:(\d+)"/g,(m,i)=>`data-edit="prep:${S.prep.length-1-i}"`):'<div class="empty">No practice logged yet.</div>'}</div>`};
R.commands=()=>{const C=[["Profile","/setup","Build your profile from documents/ (put your CV PDF in documents/cv/)"],["Discover","/internships","Internship-tuned search: curated lists + career pages + WebSearch, eligibility-filtered"],["Discover","/scrape","General job search via installed portals / WebSearch"],["Discover","/rank","Score scraped postings into a shortlist"],["Plan","/deadlines","Research & track when programs open/close; export to calendar"],["Apply","/apply <url>","Fit check → tailored 1-page student CV + cover letter"],["Network","/outreach <company>","Referral / coffee-chat / recruiter messages (drafts only)"],["Prep","/oa-prep <company>","OA format research + practice plan"],["Prep","/interview <company>","Interview prep pack + mock interview"],["Track","/outcome <company>","Record stages, rejections, offers; /outcome followup"],["Track","/html-report","Static dashboard of applications"],["Grow","/upskill","Skill-gap heatmap and learning plan"],["Grow","/expand","Pull competencies from GitHub / portfolio"]];
 return `<div class="card"><h2>Paste these into Claude Code (run <code>claude</code> in the repo)</h2><table>${C.map(([g,c,d])=>`<tr><td><span class="chip">${g}</span></td><td>${cmdBtn(c)}</td><td class="muted">${d}</td></tr>`).join("")}</table></div>`};
function editor(kind,idx,prefill){const sc=S.schemas[kind];const rec=idx!=null?(kind==="prep"?S.prep[idx]:S[kind][idx]):Object.assign({},prefill||{});
 const f=document.getElementById("dlgform");const today=S.agenda.today;
 f.innerHTML=`<h3 style="margin-top:0">${idx!=null?"Edit":"Add"} ${kind}</h3>`+sc.fields.map(k=>{const v=rec[k]??"";
  if(sc.choices[k])return `<label>${k}</label><select name="${k}">${sc.choices[k].map(o=>`<option ${o===v?"selected":""}>${o}</option>`).join("")}</select>`;
  if(sc.dates.includes(k))return `<label>${k}</label><input type="date" name="${k}" value="${esc(v||(k==="date"?today:""))}">`;
  if(k==="notes")return `<label>${k}</label><textarea name="${k}" rows="2">${esc(v)}</textarea>`;
  return `<label>${k}${sc.key.includes(k)?" *":""}</label><input name="${k}" value="${esc(v)}" ${k==="minutes"?'inputmode="numeric"':""}>`}).join("")+
  `<div class="row" style="margin-top:14px">${idx!=null?'<button class="btn" value="delete" style="color:var(--bad)">Delete</button>':""}<span class="sp"></span><button class="btn" value="cancel">Cancel</button><button class="btn pri" value="save">Save</button></div>`;
 const dlg=document.getElementById("dlg");f.onsubmit=async ev=>{ev.preventDefault();const rv=ev.submitter&&ev.submitter.value;dlg.close();if(rv==="cancel"||!rv)return;
  const record=Object.fromEntries(new FormData(f).entries());
  try{if(rv==="delete"){if(!confirm("Delete this row?"))return;await post("/api/"+kind,{record:{},delete:idx})}
   else{const j=await post("/api/"+kind,idx!=null?{record,replace:idx}:{record});toast(kind+" "+j.action)}load()}catch(e){}};dlg.showModal()}
window.onhashchange=()=>{VIEW=location.hash.slice(1)||"today";render()};
load();setInterval(()=>{if(!document.querySelector("dialog[open]"))load()},30000);
</script></body></html>"""


if __name__ == "__main__":
    sys.exit(main())
