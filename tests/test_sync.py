import re
import unittest

from jobboard import sync
from jobboard.match import REGIONS

row = lambda k, posted="2026-12-31 10:00": [90, "Co", "Job", "https://x", "Backend", "London", "5+", "Sponsors", posted, "", "why", "", "", k]


class Sync(unittest.TestCase):
    def setUp(self):
        self.state = {"sheet_ids": {r: i for i, r in enumerate(REGIONS)}, "tabs": {r: [] for r in REGIONS}}
        self.tabs = {r: [["head"]] for r in REGIONS}

    def test_no_change(self):
        self.state["tabs"]["Europe"] = ["a:b:1"]
        self.tabs["Europe"].append(row("a:b:1"))
        self.assertEqual(sync.plan(self.tabs, self.state)[0], [])

    def test_add_and_close(self):
        self.state["tabs"]["Europe"] = ["workday:x.wd1/x/Y:Job-(A)_1", "a:b:1"]
        self.tabs["Europe"] += [row("a:b:1"), row("a:b:2")]
        (reqs,), new = sync.plan(self.tabs, self.state)
        self.assertEqual([next(iter(r)) for r in reqs], ["findReplace", "insertDimension", "updateCells", "sortRange"])
        self.assertTrue(re.match(reqs[0]["findReplace"]["find"], "workday:x.wd1/x/Y:Job-(A)_1"))
        self.assertFalse(re.match(reqs[0]["findReplace"]["find"], "a:b:1"))
        self.assertEqual(new["tabs"]["Europe"], ["a:b:1", "a:b:2"])

    def test_limit_carries_over(self):
        self.tabs["Europe"] += [row(f"a:b:{i}") for i in range(100)]
        _, new = sync.plan(self.tabs, self.state)
        self.assertEqual(len(new["tabs"]["Europe"]), sync.MAX_ROWS)
        _, new = sync.plan(self.tabs, new)
        self.assertEqual(len(new["tabs"]["Europe"]), 2 * sync.MAX_ROWS)


if __name__ == "__main__":
    unittest.main()
