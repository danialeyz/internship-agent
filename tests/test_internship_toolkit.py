"""Internship toolkit: data layer, calendar CLI and the local hub server."""
import csv
import http.client
import json
import sys
import tempfile
import threading
import unittest
from datetime import date
from http.server import ThreadingHTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import internship_calendar as cal  # noqa: E402
import internship_data as data  # noqa: E402
import internship_hub as hub  # noqa: E402

TODAY = date(2027, 9, 1)


def write_tracker(root: Path, rows):
    with open(root / "job_search_tracker.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=data.TRACKER_FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({f: r.get(f, "") for f in data.TRACKER_FIELDS})


class DataLayerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_upsert_adds_then_updates_without_blanking(self):
        action, row = data.upsert("watchlist", {"company": "Acme", "program": "SWE Intern", "closes": "2027-10-15",
                                                "url": "https://acme.example/jobs/1"}, self.root)
        self.assertEqual(action, "added")
        self.assertEqual(row["status"], "watching")
        action, row = data.upsert("watchlist", {"company": "acme", "program": "swe  intern", "status": "open"}, self.root)
        self.assertEqual(action, "updated")
        self.assertEqual(row["closes"], "2027-10-15")  # kept
        self.assertEqual(row["status"], "open")
        self.assertEqual(len(data.load("watchlist", self.root)), 1)

    def test_validation_rejects_bad_values(self):
        bad = [
            ("watchlist", {"company": "A", "program": "P", "opens": "2027-13-01"}),
            ("watchlist", {"company": "A", "program": "P", "opens": "Sept"}),
            ("watchlist", {"company": "A", "program": "P", "status": "maybe"}),
            ("watchlist", {"company": "A", "program": "P", "opens": "2027-10-01", "closes": "2027-09-01"}),
            ("watchlist", {"company": "A", "program": "P", "url": "javascript:alert(1)"}),
            ("watchlist", {"company": "", "program": "P"}),
            ("prep", {"topic": "graphs", "minutes": "ten"}),
            ("prep", {}),
            ("contacts", {"name": "Ann", "company": "A", "channel": "carrier pigeon"}),
        ]
        for kind, rec in bad:
            with self.subTest(kind=kind, rec=rec), self.assertRaises(data.DataError):
                data.upsert(kind, rec, self.root)

    def test_newlines_are_flattened_so_csv_stays_one_row_per_record(self):
        data.upsert("contacts", {"name": "Ann", "company": "A", "notes": "line1\nline2"}, self.root)
        self.assertEqual(data.load("contacts", self.root)[0]["notes"], "line1 line2")

    def test_replace_refuses_duplicate_key(self):
        data.upsert("contacts", {"name": "Ann", "company": "A"}, self.root)
        data.upsert("contacts", {"name": "Bob", "company": "A"}, self.root)
        with self.assertRaises(data.DataError):
            data.replace("contacts", 1, {"name": "ann", "company": "a"}, self.root)
        data.replace("contacts", 1, {"name": "Bob", "company": "A", "status": "sent"}, self.root)
        self.assertEqual(data.load("contacts", self.root)[1]["status"], "sent")

    def test_tracker_status_checks_row_identity_and_keeps_other_columns(self):
        write_tracker(self.root, [{"date": "2027-08-01", "company": "Acme", "role": "SWE Intern", "status": "applied",
                                   "notes": "keep me"}])
        with self.assertRaises(data.DataError):
            data.set_tracker_status(0, "interview", "Other", "SWE Intern", self.root)
        with self.assertRaises(data.DataError):
            data.set_tracker_status(0, "dancing", "Acme", "SWE Intern", self.root)
        data.set_tracker_status(0, "interview", "Acme", "SWE Intern", self.root)
        row = data.load_tracker(self.root)[0]
        self.assertEqual((row["status"], row["notes"]), ("interview", "keep me"))

    def test_ranked_reads_seen_jobs(self):
        (self.root / "job_scraper").mkdir()
        (self.root / "job_scraper" / "seen_jobs.json").write_text(json.dumps({"seen": {
            "a": {"title": "Intern", "company": "A", "url": "https://a.example", "status": "ranked", "rank_score": 80},
            "b": {"title": "Intern", "company": "B", "url": "https://b.example", "status": "skipped"},
            "c": {"title": "Intern", "company": "C", "url": "https://c.example", "status": "ranked", "rank_score": 61},
        }}), encoding="utf-8")
        self.assertEqual([r["company"] for r in data.load_ranked(self.root)], ["A", "C"])


class CalendarTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        data.upsert("watchlist", {"company": "Acme", "program": "SWE", "opens": "2027-08-15", "closes": "2027-09-10",
                                  "status": "open"}, self.root)
        data.upsert("watchlist", {"company": "Beta", "program": "ML", "opens": "2027-09-20"}, self.root)
        data.upsert("watchlist", {"company": "Gone", "program": "Data", "closes": "2027-08-20"}, self.root)
        data.upsert("contacts", {"name": "Ann", "company": "Acme", "status": "sent", "next_followup": "2027-09-03"},
                    self.root)
        write_tracker(self.root, [{"company": "Delta", "role": "Intern", "status": "drafted", "deadline": "2027-08-30"}])

    def tearDown(self):
        self.tmp.cleanup()

    def test_agenda_buckets(self):
        a = cal.agenda(self.root, days=30, today=TODAY)
        self.assertEqual({(e["kind"], e["title"]) for e in a["overdue"]},
                         {("closes", "Gone - Data"), ("deadline", "Delta - Intern")})
        self.assertEqual([e["kind"] for e in a["upcoming"]], ["follow-up", "closes", "opens"])
        self.assertEqual([o["company"] for o in a["open_now"]], ["Acme"])

    def test_ics_has_events_and_alarms(self):
        ics = cal.to_ics(self.root, today=TODAY)
        self.assertTrue(ics.startswith("BEGIN:VCALENDAR\r\n"))
        self.assertEqual(ics.count("BEGIN:VEVENT"), 3)
        self.assertIn("SUMMARY:Closes: Acme - SWE", ics)
        self.assertEqual(ics.count("BEGIN:VALARM"), 1)

    def test_streak(self):
        for d in ("2027-08-30", "2027-08-31"):
            data.upsert("prep", {"date": d, "topic": "graphs", "minutes": "30"}, self.root)
        self.assertEqual(cal.stats(self.root, today=TODAY)["prep_streak_days"], 2)


class HubServerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        write_tracker(self.root, [{"company": "Acme", "role": "SWE Intern", "status": "applied"}])
        self.token = "t0ken"
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), hub.make_handler(self.token, 0, self.root))
        self.port = self.server.server_address[1]
        # Rebuild with the real port so the Host allowlist matches.
        self.server.RequestHandlerClass = hub.make_handler(self.token, self.port, self.root)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def req(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        h = {"Host": f"127.0.0.1:{self.port}"}
        h.update(headers or {})
        payload = json.dumps(body).encode() if body is not None else None
        if payload is not None:
            h.setdefault("Content-Type", "application/json")
        conn.request(method, path, body=payload, headers=h)
        r = conn.getresponse()
        out = (r.status, r.read())
        conn.close()
        return out

    def test_page_and_state(self):
        status, body = self.req("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"Internship", body)
        self.assertIn(self.token.encode(), body)
        status, body = self.req("GET", "/api/state")
        self.assertEqual(json.loads(body)["tracker"][0]["company"], "Acme")

    def test_rebinding_host_refused(self):
        status, _ = self.req("GET", "/api/state", headers={"Host": "evil.example"})
        self.assertEqual(status, 421)

    def test_write_requires_token_and_same_origin(self):
        body = {"record": {"company": "A", "program": "P"}}
        self.assertEqual(self.req("POST", "/api/watchlist", body)[0], 403)
        self.assertEqual(self.req("POST", "/api/watchlist", body,
                                  {"X-Hub-Token": self.token, "Origin": "https://evil.example"})[0], 403)
        status, out = self.req("POST", "/api/watchlist", body, {"X-Hub-Token": self.token})
        self.assertEqual((status, json.loads(out)["action"]), (200, "added"))

    def test_status_drag_writes_tracker(self):
        status, out = self.req("POST", "/api/tracker/status",
                               {"row": 0, "status": "interview", "company": "Acme", "role": "SWE Intern"},
                               {"X-Hub-Token": self.token})
        self.assertEqual(status, 200, out)
        self.assertEqual(data.load_tracker(self.root)[0]["status"], "interview")

    def test_bad_input_is_400_not_500(self):
        status, out = self.req("POST", "/api/contacts", {"record": {"name": "", "company": ""}},
                               {"X-Hub-Token": self.token})
        self.assertEqual(status, 400)
        self.assertIn("required", json.loads(out)["error"])


if __name__ == "__main__":
    unittest.main()
