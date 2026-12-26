from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import cycle_review
import qwxrk
import research_cycle
import study_book


class ReviewTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.books = study_book.Books(Path(folder.name))
        self.registry = qwxrk.builtins()
        self.base = self.registry.plugins["rain@1"].template()
        self.source = self.books.run("new", self.registry, self.base)["book"]

    def step(self, data=None, action="next", **options):
        return research_cycle.step(self.books, self.registry,
            dict(data or dict(book=self.source, version=1, budget=8, target=6000),
                 action=action, **options))

    def conflict(self):
        inputs = self.base["inputs"]
        capture = self.registry.plugins["rain@1"].run(inputs)["capture_basis_points"]
        choice, _ = research_cycle.propose(self.base, dict(target=6000, trials=[[inputs["capacity"], capture]]))
        project = cycle_review.candidate(self.base, choice)
        project.update(expected={"wrong": 0}, notes="private note")
        self.assertEqual(self.books.run("new", self.registry, project)["status"], "mismatch")

    def test_review_before_retry(self):
        self.conflict()
        data = self.step(action="start", automatic=True)
        decision = data["cycle"]["decision"]
        self.assertTrue(decision["review"])
        self.assertNotIn("private note", json.dumps(decision))
        self.assertIn("bits", dict(decision["explanation"])["Why this test"])
        for options in [dict(automatic=True, rationale="retry"), {}, dict(rationale=" "), dict(rationale="x"*601)]:
            with self.assertRaises(ValueError):
                self.step(data, **options)
        self.assertEqual(len(self.books.read(data["book"])), 2)
        result = self.step(data, rationale="Earlier expected value used the wrong field.")
        self.assertEqual(result["cycle"]["used"], 2)
        self.assertEqual(result["cycle"]["approval"], "manual")

    def test_late_conflict_does_not_spend_budget(self):
        first = self.step(action="start")
        self.assertFalse(first["cycle"]["decision"]["review"])
        self.conflict()
        paused = self.step(first, automatic=True)
        self.assertEqual(paused["cycle"]["decision"]["action"], "pause")
        self.assertEqual(paused["cycle"]["used"], 1)
        resumed = self.step(paused, rationale="Check against the corrected schema.")
        entries = self.books.read(resumed["book"])
        self.assertEqual(entries[3]["project"]["parent"], entries[0]["receipt"]["project"])
        self.assertEqual(entries[3]["receipt"]["project"], resumed["cycle"]["decision"]["run"])

    def test_rejected_arithmetic_warns_later_cycles(self):
        first = self.step(action="start")
        with patch.object(research_cycle, "checked", lambda *args: False):
            self.assertIn("Verification failed", self.step(first)["cycle"]["message"])
        decision = self.step(action="start")["cycle"]["decision"]
        self.assertTrue(decision["review"])
        self.assertEqual(decision["prior"]["refs"][0]["status"], "failed")

    def test_stop_export(self):
        first = self.step(action="start")
        reason = "Collect measurements before narrowing the range."
        stopped = self.step(first, "stop", rationale=reason)
        self.assertEqual(stopped["cycle"]["used"], 1)
        with ZipFile(BytesIO(study_book.package(self.books.read(stopped["book"])))) as archive:
            log = json.loads(archive.read("entries.json"))["entries"]
            decision = log[-1]["cycle"]["decision"]
            self.assertEqual(decision["action"], "stop")
            self.assertEqual(decision["rationale"], reason)
            self.assertIsNone(decision["nextInput"])
            self.assertIn(reason, archive.read("notebook.md").decode())
            self.assertEqual(log[0]["receipt"]["project"], decision["source"])
