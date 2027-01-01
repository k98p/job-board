import copy
import json
import unittest

from jobboard import pack

M = json.loads((pack.ROOT / "profile/master.json").read_text())


def tailored():
    return {"headline": "Backend Engineer | Java and Spring Boot", "skills": {"Languages": ["Java", "Scala"]},
            "experience": [{**{k: e[k] for k in ("company", "title", "dates")}, "bullets": [{"id": e["bullets"][0]["id"]}]} for e in M["experience"][:2]], "achievements": []}


class Guard(unittest.TestCase):
    def bad(self, change):
        t = copy.deepcopy(tailored())
        change(t)
        return pack.problems(t, M)

    def test_clean(self):
        self.assertEqual(self.bad(lambda t: None), [])
        self.assertEqual(self.bad(lambda t: t["experience"][0]["bullets"].append({"id": "composer", "text": "Cut storage costs by 85% by moving HDFS data to Google Cloud Storage with Cloud Composer"})), [])

    def test_invented_facts_are_refused(self):
        self.assertTrue(self.bad(lambda t: t["experience"][0]["bullets"].append({"id": "redis", "text": "Cut queue delay by 70% with Redis"})))
        self.assertTrue(self.bad(lambda t: t["experience"][0]["bullets"].append({"id": "redis", "text": "Built queues with Redis and Cassandra"})))
        self.assertTrue(self.bad(lambda t: t["experience"][0]["bullets"].append({"id": "nope"})))
        self.assertTrue(self.bad(lambda t: t["skills"]["Languages"].append("Rust")))
        self.assertTrue(self.bad(lambda t: t["experience"][0].update(title="Senior Engineer")))
        self.assertTrue(self.bad(lambda t: t["experience"].pop()))

    def test_standard_answers(self):
        a = {"sponsorship_india": "No", "sponsorship_elsewhere": "Yes", "notice_period": None}
        self.assertEqual(pack.standard("Will you require visa sponsorship?", a, True), ("No", False))
        self.assertEqual(pack.standard("Will you require visa sponsorship?", a, False), ("Yes", False))
        self.assertEqual(pack.standard("What is your notice period?", a, True), (None, True))
        self.assertIsNone(pack.standard("Describe a system you scaled", a, True))


if __name__ == "__main__":
    unittest.main()
