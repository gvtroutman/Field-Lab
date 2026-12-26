import csv
from io import StringIO
import unittest

import physical_study as lab


def setup(name="water"):
    return dict(study=name, team="synthetic A", condition="fixture", setup="synthetic test only",
                sensors={k: dict(id=k, reference="mock", date="2025-01-01", offset=0, bound=.01)
                         for k in lab.CHANNELS[name]})


def sample(record, delta=10):
    rows = list(csv.reader(StringIO(record["csv"])))
    for row in rows[1:]:
        gain = delta if row[1]=="B" else 0
        row[2:6] = ([50+gain,100,20,5] if record["plan"]["study"]=="water"
                    else [50-gain,20,5,1])
    out = StringIO()
    csv.writer(out).writerows(rows)
    return out.getvalue()


class Physical(unittest.TestCase):
    def test_bounds_and_replay(self):
        for name, target in (("water", .1), ("thermal", .5)):
            plan = lab.register(setup(name))
            evidence = lab.analyze(plan, sample(plan), "synthetic")
            r = lab.verify(evidence)
            self.assertAlmostEqual(r["observed"], target)
            self.assertLess(r["bounds"][0], target)
            self.assertGreater(r["bounds"][1], target)
            self.assertEqual(r["valid"], 6)
            evidence["result"]["valid"] = 5
            with self.assertRaises(ValueError):
                lab.verify(evidence)

    def test_failure_and_conditions(self):
        plan = lab.register(setup())
        raw = sample(plan).replace("20,5,", "20,5,spill", 1)
        evidence = lab.analyze(plan, raw, "lost sample")
        self.assertEqual(evidence["result"]["valid"], 5)
        self.assertEqual(evidence["result"]["failures"][0]["reason"], "spill")
        with self.assertRaises(ValueError):
            lab.register(setup(), evidence)
        raw = sample(plan).replace("20,5,", "20,8,", 1)
        self.assertEqual(lab.analyze(plan, raw, "")["result"]["valid"], 5)

    def test_replication(self):
        plan = lab.register(setup())
        prior = lab.analyze(plan, sample(plan), "")
        next_plan = lab.register(dict(setup(), team="synthetic B"), prior)
        with self.assertRaises(ValueError):
            lab.analyze(next_plan, sample(next_plan), "")
        r = lab.analyze(next_plan, sample(next_plan, 11), "")["result"]
        self.assertTrue(r["differentTeam"] and r["improved"])
        self.assertAlmostEqual(r["adjustedResidual"], .01)

    def test_invalid_and_unresolved(self):
        plan = lab.register(setup())
        self.assertIn("Unresolved", lab.analyze(plan, sample(plan, 5), "")["result"]["decision"])
        self.assertIn("Below", lab.analyze(plan, sample(plan, -3), "")["result"]["decision"])
        for raw in ("", sample(plan).replace("100", "nan", 1)):
            with self.assertRaises(ValueError):
                lab.analyze(plan, raw, "")
        plan["plan"]["prediction"] = 1
        with self.assertRaises(ValueError):
            lab.resume(plan)

    def test_offset(self):
        data = setup()
        data["sensors"]["input_g"]["offset"] = 10
        plan = lab.register(data)
        self.assertAlmostEqual(lab.analyze(plan, sample(plan), "")["result"]["observed"], 10/110)

    def test_browser_integer_offsets(self):
        plan = lab.register(setup())
        for sensor in plan["plan"]["sensors"].values():
            sensor["offset"] = 0
        self.assertEqual(lab.resume(plan), plan)
