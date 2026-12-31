import unittest
from datetime import datetime, timedelta, timezone

from jobboard import match as m
from jobboard import render


class Titles(unittest.TestCase):
    def test_keep(self):
        for t, r in {"Senior Backend Engineer": "Backend", "Software Engineer II": "Software engineer", "Forward Deployed Engineer": "Forward deployed",
                     "Member of Technical Staff": "Software engineer", "Full-Stack Engineer": "Full stack", "Java Developer": "Backend",
                     "Lead Software Engineer - Payments": "Software engineer", "Software Engineer, Internal Tools": "Software engineer"}.items():
            self.assertEqual(m.role(t), r, t)

    def test_drop(self):
        for t in ["Software Engineer Intern", "Principal Software Engineer", "Engineering Manager", "Frontend Engineer", "Software Engineer, iOS",
                  "Account Executive", "New Grad Software Engineer", "Software Development Engineer in Test", "Embedded Software Engineer",
                  "Forward Deployed Engineer - German Speaking", "Forward Deployed Consultant",
                  "Commercial Counsel, Forward Deployed Engineering", "Software Development Engineer - Test"]:
            self.assertIsNone(m.role(t), t)

    def test_member_of_technical_staff_is_not_staff_level(self):
        self.assertFalse(m.STAFFISH.search("Member of Technical Staff"))
        self.assertTrue(m.STAFFISH.search("Staff Software Engineer"))


class Places(unittest.TestCase):
    def check(self, locs, want, remote=False):
        self.assertEqual(m.places(locs, remote), want, locs)

    def test_cities(self):
        self.check(["Bangalore, India"], ["Bengaluru"])
        self.check(["IND, TG, Hyderabad"], ["Hyderabad"])
        self.check(["San Francisco, CA; London, UK"], ["London"])
        self.check(["Zürich"], ["Zurich"])

    def test_same_name_elsewhere(self):
        self.check(["London, Ontario"], [])
        self.check(["Dublin, CA"], ["US"])
        self.check(["Melbourne, FL, United States"], ["US"])

    def test_remote(self):
        self.check(["Remote - India"], ["Remote (India)"])
        self.check(["India"], ["Remote (India)"], True)
        self.check(["Remote - EMEA"], ["Remote (Europe)"])
        self.check(["Germany"], ["Remote (Europe)"], True)
        self.check(["Home based - Worldwide"], ["Anywhere"])
        self.check(["Anywhere in France"], ["France"])
        self.check(["Remote - US"], ["US"])
        self.check(["Remote"], ["Remote (country not stated)"])
        self.check(["Remote - Canada"], [])
        self.check(["Toronto"], [], True)

    def test_other(self):
        self.check(["Mumbai, India"], [])
        self.check(["Tokyo"], [])
        self.check(["Bristol, UK"], ["UK"])
        self.check(["Cambridge, MA"], ["US"])
        self.check(["Cambridge, UK"], ["Cambridge"])
        self.check(["Kuala Lumpur, Malaysia"], ["Kuala Lumpur"])

    def test_regions(self):
        self.assertEqual(m.regions(["London", "Bengaluru", "Remote (India)", "Anywhere"]), ["India", "Europe", "Remote", "Work from anywhere"])


class Years(unittest.TestCase):
    def y(self, s):
        r = m.years(s)
        return r and r[:2]

    def test_read(self):
        self.assertEqual(self.y("5+ years of experience in backend"), (5, None))
        self.assertEqual(self.y("3-5 years of software experience"), (3, 5))
        self.assertEqual(self.y("4 to 8 yrs experience"), (4, 8))
        self.assertEqual(self.y("Minimum of five years of professional experience"), (5, None))
        self.assertEqual(self.y("8 years of experience in Go\n3 years of experience leading"), (8, None))

    def test_ignore(self):
        self.assertIsNone(self.y("For over 20 years we have been building software"))
        self.assertIsNone(self.y("Options vest over 4 years"))
        self.assertIsNone(self.y("A great team"))

    def test_preferred_section_does_not_count(self):
        d = "About us. " * 30 + "\nMinimum qualifications\n3 years of experience coding\nPreferred qualifications:\n10 years of experience"
        self.assertEqual(self.y(d), (3, None))

    def test_fit(self):
        for y, ok in [((3, None), True), ((3, 5), True), ((5, 8), True), ((6, None), False), ((2, 4), False), (None, True)]:
            self.assertEqual(m.years_ok(y and (*y, "")), ok, y)


class Language(unittest.TestCase):
    def test_required(self):
        self.assertTrue(m.other_language("Fluent German and English are required."))
        self.assertFalse(m.other_language("Fluent German is a plus."))
        self.assertFalse(m.other_language("Fluent English required."))
        self.assertTrue(m.other_language("wir suchen einen entwickler der mit uns die plattform baut und " * 10))


class Visa(unittest.TestCase):
    def test_all(self):
        self.assertEqual(m.sponsorship("We do sponsor visas! However we can't sponsor every role."), "yes")
        self.assertEqual(m.sponsorship("Visa sponsorship is available for this role."), "yes")
        self.assertEqual(m.sponsorship("We are unable to offer visa sponsorship."), "no")
        self.assertEqual(m.sponsorship("Great snacks."), "unknown")

    def test_us_needs_sponsorship(self):
        j = {"title": "Software Engineer", "locations": ["New York, NY"]}
        self.assertEqual(m.judge(j, "Great snacks.")[1], "US without sponsorship")
        self.assertIsNone(m.judge(j, "We offer visa sponsorship.")[1])


class Board(unittest.TestCase):
    def test_new(self):
        now = datetime(2027, 1, 1, tzinfo=timezone.utc)
        ago = lambda d: (now - timedelta(days=d)).isoformat()
        self.assertTrue(render.is_new({"first_seen": ago(.5), "posted": ago(1)}, now))
        self.assertFalse(render.is_new({"first_seen": ago(.5), "posted": ago(20)}, now))
        self.assertFalse(render.is_new({"first_seen": ago(3), "posted": ago(3)}, now))


if __name__ == "__main__":
    unittest.main()
