from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest

from agent_api import Lab
import qwxrk as q

ROOT = Path(__file__).resolve().parent


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.lab = Lab(evidence_dir=self.folder)
        self.log = self.lab.registry.journal
        self.draft = self.lab.new_project("cubes@1")
        self.review = dict(kind="dispute", reviewer="Team A", citation="Trial 42",
                           note="Different conditions limit the conclusion.")

    def test_receipts_survive_restart_and_keep_disputes(self):
        run = self.lab.run_project(self.draft)
        p, receipt = run["project"], run["receipt"]
        self.assertNotIn("expected", self.draft)
        self.assertEqual(receipt["project"], self.lab.inspect_project(p)["sha256"])
        self.assertEqual(receipt["observed"], receipt["expected"])
        self.assertIn("check_geometry.py", receipt["sources"])
        self.log.annotate(run["sha256"], self.review)
        other = Lab(evidence_dir=self.folder)
        summary = other.review(p)
        self.assertEqual(summary["replay"], "match")
        self.assertTrue(summary["evidence"]["needsReview"])
        self.assertIn("action", summary)
        history = other.evidence_history(p)
        self.assertEqual(history["counts"], {"computed": 1, "match": 1, "dispute": 1})
        self.assertEqual(history["events"][1]["citation"], "Trial 42")
        self.assertEqual(other.evidence_history(dict(p, credit="Another team"))["total"], 0)

    def test_difference_paths_and_precision(self):
        p = self.lab.run_project(self.draft)["project"]
        p["expected"]["A"]["volume"] = 5.0
        p["expected"]["B"]["area"] = 99
        p["expected"]["a/b~"] = None
        receipt = self.lab.run_project(p)["receipt"]
        self.assertEqual(receipt["firstDifferences"], ["/A/volume", "/B/area", "/a~1b~0"])
        self.assertEqual(receipt["differenceCount"], 3)
        self.assertNotEqual(receipt["expected"], receipt["observed"])
        self.assertTrue(self.lab.evidence_history(p)["needsReview"])
        self.assertEqual(p["expected"]["B"]["area"], 99)
        self.assertEqual(list(q.evidence_log.differences([0.0], [-0.0, 3])), ["/0", "/1"])

    def test_reviews_require_attribution(self):
        run = self.lab.run_project(self.draft)
        for change in (dict(kind="match"), dict(note=" "), dict(reviewer=""), dict(citation=""),
                       dict(note="x"*2001), dict(extra=True)):
            with self.assertRaises(ValueError):
                self.log.annotate(run["sha256"], {**self.review, **change})
        self.assertEqual(self.log.history(run["sha256"])["total"], 1)

    def test_revision_and_history_window(self):
        run = self.lab.run_project(self.draft)
        for i in range(21):
            self.log.annotate(run["sha256"], dict(self.review, kind="correction", note=str(i)))
        history = self.lab.evidence_history(run["project"])
        self.assertEqual(len(history["events"]), 20)
        self.assertEqual(history["events"][0]["note"], "20")
        self.assertEqual(len(self.log.history(run["sha256"], full=True)["events"]), 22)
        revised = dict(self.draft, revision=2, parent=run["sha256"])
        new = self.lab.run_project(revised)
        self.assertEqual(new["receipt"]["parent"], run["sha256"])
        self.assertEqual(self.lab.evidence_history(new["project"])["total"], 1)
        with self.assertRaises(ValueError):
            self.lab.run_project(dict(revised, parent="untrusted label"))

    def test_cli_history(self):
        cmd = [sys.executable, ROOT/"qwxrk.py", "--evidence-dir", self.folder]
        path = ROOT/"examples/cubes.qwxrk"
        run = json.loads(subprocess.check_output(cmd+["run", path]))
        log = json.loads(subprocess.check_output(cmd+["history", path]))
        self.assertEqual(run["receipt"]["project"], log["project"])
        self.assertEqual(log["counts"], {"match": 1})
        self.assertNotIn("evidence_history", Lab().tools)
