import unittest
from datetime import datetime, timezone

from jobboard import score, sheet

NOW = datetime(2027, 1, 1, tzinfo=timezone.utc)
JOB = {"company": "Acme", "title": "Backend Engineer", "url": "https://x", "tier": 1, "role": "Backend", "places": ["London", "Bengaluru"], "visa": "not needed",
       "years": "3+", "years_min": 3, "posted": "2026-12-31T20:00:00+00:00", "first_seen": "2026-12-31T21:00:00+00:00"}


class Score(unittest.TestCase):
    def test_best_job_is_100_and_reason_adds_up(self):
        self.assertEqual(score.score(JOB, NOW), 100)
        self.assertEqual(score.reason(JOB, NOW), "top-target company (+30); backend role (+25); Bengaluru (+20); no visa needed (+10); posted today (+10); asks 3+ years, a good fit (+5)")

    def test_posting_time(self):
        self.assertEqual(sheet.when("2026-12-31T20:00:00+00:00"), "2027-01-01 01:30")
        self.assertEqual(sheet.when("2026-12-31"), "2026-12-31")

    def test_rows_skip_closed_jobs(self):
        self.assertEqual([r["key"] for r in sheet.rows({"a": JOB, "b": {**JOB, "closed": "x"}}, NOW)], ["a"])


if __name__ == "__main__":
    unittest.main()
