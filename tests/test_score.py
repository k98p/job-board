import re
import unittest
from datetime import datetime, timezone

from jobboard import score, sheet

NOW = datetime(2027, 1, 1, tzinfo=timezone.utc)
JOB = {"company": "Acme", "title": "Backend Engineer", "url": "https://x", "tier": 1, "role": "Backend", "places": ["London", "Bengaluru"], "visa": "not needed",
       "years": "3+", "years_min": 3, "posted": "2026-12-31T20:00:00+00:00", "first_seen": "2026-12-31T21:00:00+00:00"}


class Score(unittest.TestCase):
    def test_reason_adds_up(self):
        for co, tier in [("Stripe", 1), ("Amazon", 1), ("Acme", 2)]:
            j = {**JOB, "company": co, "tier": tier}
            self.assertEqual(score.score(j, NOW), sum(int(x) for x in re.findall(r"\(([+-]\d+)\)", score.reason(j, NOW))))
        self.assertIn("for pay in India (+20)", score.reason({**JOB, "company": "Stripe", "places": ["Bengaluru"]}, NOW))
        self.assertIn("not in the pay lists (+12)", score.reason(JOB, NOW))

    def test_one_company_cannot_fill_the_top(self):
        row = lambda s, c, k: [s, c, "t"] + [""] * 10 + [k]
        got = sheet.spread([row(90, "Big", "1"), row(90, "Big", "2"), row(90, "Big", "3"), row(87, "Small", "4")])
        self.assertEqual([r[-1] for r in got], ["1", "2", "4", "3"])

    def test_company_lists(self):
        for region, least in [("India", 250), ("Europe", 250), ("US", 250), ("SE Asia & Australia", 200)]:
            rows = sheet.companies({}, {}, region)
            self.assertGreaterEqual(len(rows), least)
            self.assertEqual(len({r[2] for r in rows}), len(rows))

    def test_posting_time(self):
        self.assertEqual(sheet.when("2026-12-31T20:00:00+00:00"), "2027-01-01 01:30")
        self.assertEqual(sheet.when("2026-12-31"), "2026-12-31")

    def test_tabs(self):
        t = sheet.tabs({"a": JOB, "b": {**JOB, "closed": "x"}}, {}, NOW)
        u = sheet.tabs({"a": {**JOB, "posted": None}}, {}, NOW)["India"][1]
        self.assertEqual(u[8], "2027-01-01 (found)")
        self.assertEqual([len(t["India"]), len(t["Europe"]), len(t["US"])], [2, 2, 1])


if __name__ == "__main__":
    unittest.main()
