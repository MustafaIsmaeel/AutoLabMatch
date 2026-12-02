"""Tests for JSON/CSV/XLSX outreach tracker, follow-ups, and throttling."""

from __future__ import annotations

import csv
import datetime as dt
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from autolabmatch.matching.scorer import score_professor
from autolabmatch.models import Paper, Professor, StudentProfile
from autolabmatch.tracker.store import OutreachTracker


class TrackerTests(unittest.TestCase):
    def test_tracker_exports_valid_csv_and_xlsx_and_enforces_throttle(self) -> None:
        profile = StudentProfile(name="Alex", research_interests=["robotics"])
        p1 = Professor(
            professor_id="oa:1",
            name="Prof. One",
            institution="MIT",
            recent_papers=[Paper(title="Robot Arm Control", year=2026)],
        )
        p2 = Professor(
            professor_id="oa:2",
            name="Prof. Two",
            institution="MIT",
            recent_papers=[Paper(title="Robot Hand Control", year=2026)],
        )
        m1 = score_professor(p1, profile, reference_year=2026)
        m2 = score_professor(p2, profile, reference_year=2026)

        with tempfile.TemporaryDirectory() as tmp:
            json_path = Path(tmp) / "outreach_tracker.json"
            tracker = OutreachTracker(json_path)
            added = tracker.upsert_matches([m1, m2], today=dt.date(2026, 10, 1))
            self.assertEqual(added, 2)

            tracker.mark_status("oa:1", "sent", email="one@mit.edu", followup_days=10, today=dt.date(2026, 10, 1))
            tracker.mark_status("oa:2", "sent", email="two@mit.edu", followup_days=10, today=dt.date(2026, 10, 2))
            tracker.save()

            # Institution throttle check (2 already sent to MIT within 7 days)
            allowed, count = tracker.check_institution_throttle("MIT", max_per_week=2, today=dt.date(2026, 10, 4))
            self.assertFalse(allowed)
            self.assertEqual(count, 2)

            # Follow-up due check
            due_early = tracker.due_followups(today=dt.date(2026, 10, 5))
            self.assertEqual(len(due_early), 0)
            due_now = tracker.due_followups(today=dt.date(2026, 10, 11))
            self.assertEqual([r.professor_id for r in due_now], ["oa:1"])

            # Verify CSV export
            csv_path = json_path.with_suffix(".csv")
            self.assertTrue(csv_path.is_file())
            with csv_path.open(encoding="utf-8") as fh:
                rows = list(csv.reader(fh))
            self.assertEqual(len(rows), 3)  # header + 2 rows

            # Verify valid OOXML .xlsx archive and well-formed sheet XML
            xlsx_path = json_path.with_suffix(".xlsx")
            self.assertTrue(xlsx_path.is_file())
            with zipfile.ZipFile(xlsx_path, "r") as zf:
                names = set(zf.namelist())
                self.assertIn("[Content_Types].xml", names)
                self.assertIn("xl/workbook.xml", names)
                self.assertIn("xl/worksheets/sheet1.xml", names)
                sheet_root = ET.fromstring(zf.read("xl/worksheets/sheet1.xml"))
                xml_dump = ET.tostring(sheet_root, encoding="unicode")
                self.assertIn("Prof. One", xml_dump)
                self.assertIn("MIT", xml_dump)


if __name__ == "__main__":
    unittest.main()
