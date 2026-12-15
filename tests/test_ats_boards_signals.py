"""Offline tests for tools/ats_boards.py filters and tools/posting_signals.py."""
import json
import sys
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import ats_boards  # noqa: E402
from posting_signals import clearance_signal, grade_signal  # noqa: E402


class AtsBoardFilterTests(unittest.TestCase):
    def test_keeps_student_tech_roles_in_germany(self):
        self.assertTrue(ats_boards.wanted({"title": "Working Student AI Engineering (m/f/d)", "location": "Berlin"}))
        self.assertTrue(ats_boards.wanted({"title": "Werkstudent Softwareentwicklung", "location": "Bremen, Germany"}))

    def test_drops_senior_thesis_nontech_and_abroad(self):
        self.assertFalse(ats_boards.wanted({"title": "Senior Software Engineer", "location": "Berlin"}))
        self.assertFalse(ats_boards.wanted({"title": "Masterarbeit KI", "location": "Berlin"}))
        self.assertFalse(ats_boards.wanted({"title": "Working Student Marketing", "location": "Hamburg"}))
        self.assertFalse(ats_boards.wanted({"title": "Software Engineering Intern", "location": "Paris, France"}))

    def test_all_roles_keeps_nontech(self):
        self.assertTrue(ats_boards.wanted({"title": "Working Student Marketing", "location": "Hamburg"}, all_roles=True))

    def test_board_list_is_valid(self):
        boards = json.loads((TOOLS / "ats_boards.json").read_text(encoding="utf-8"))
        self.assertGreater(len(boards), 100)
        for b in boards:
            self.assertEqual(set(b), {"ats", "slug"})
            self.assertIn(b["ats"], ats_boards.FETCHERS)

    def test_url_normalisation(self):
        self.assertEqual(ats_boards.norm_url("https://X.com/job/1/?utm=a"), "https://x.com/job/1")


class PostingSignalTests(unittest.TestCase):
    def test_grade_bar(self):
        self.assertEqual(grade_signal("You have excellent grades in CS.")[0], 2)
        self.assertEqual(grade_signal("Bitte sende uns deinen Notenspiegel.")[0], 1)
        self.assertEqual(grade_signal("Python, curiosity, ownership.")[0], 0)

    def test_clearance(self):
        self.assertEqual(clearance_signal("Eine Sicherheitsüberprüfung nach SÜG ist erforderlich.")[0], 2)
        self.assertEqual(clearance_signal("", "Rheinmetall")[0], 2)
        self.assertEqual(clearance_signal("", "Databricks")[0], 1)
        self.assertEqual(clearance_signal("We build RAG apps.", "Small Startup")[0], 0)


if __name__ == "__main__":
    unittest.main()
