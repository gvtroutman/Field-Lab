from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from investigation import brief
import prior_art
import qwxrk
from study_book import Books


class PlanningTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.registry = qwxrk.builtins()
        self.p = self.registry.plugins["paired@1"].template()

    def test_review_only(self):
        with patch.object(self.registry, "process", side_effect=AssertionError):
            info = brief(self.root, self.p)
        self.assertFalse(list(self.root.iterdir()))
        self.assertTrue(info["cycle"])
        self.assertTrue(any(x["same"] for x in info["examples"]))
        digest = info.pop("fingerprint")
        self.assertEqual(digest, sha256(qwxrk.encode(info)).hexdigest())

    def test_history_and_privacy(self):
        books = Books(self.root)
        key = books.run("new", self.registry, self.p)["book"]
        books.note(key, dict(kind="Conclusion", text="PRIVATE"))
        saved = books.read(key)
        info = brief(self.root, self.p)
        self.assertEqual(books.read(key), saved)
        self.assertEqual(info["count"], 1)
        self.assertNotIn("PRIVATE", json.dumps(info))
        self.assertNotIn("Hill", json.dumps(info))
        self.assertIn("Replays", info["follow"])
        books.run(key, self.registry, dict(self.p, expected={"value": 0}))
        info = brief(self.root, self.p)
        self.assertFalse(info["cycle"])
        self.assertIn("disagreed", info["follow"])
        self.p["inputs"]["pairs"] = self.p["inputs"]["pairs"][:1]
        info = brief(self.root, self.p)
        self.assertEqual(info["count"], 0)
        self.assertFalse(info["cycle"])

    def test_cached_sources(self):
        p = self.registry.plugins["rain@1"].template()
        p["question"] = "How much rain is captured?"
        folder = self.root / "literature"
        folder.mkdir()
        paper = dict(doi="10.1234/TEST", title="Rain capture", year=2020,
                     overlap=["rain"], terms=[], abstract=False)
        prior_art.path_for(folder, "Crossref", "water").write_text(
            json.dumps(dict(retrieved="2020", papers=[paper])))
        report = self.root / "reports" / "director.json"
        report.parent.mkdir()
        report.write_text(json.dumps(dict(review=[dict(name="water", questions=[
            dict(priority=1, action="Later"), dict(priority=3, action="Check flow")])])))
        with patch("socket.create_connection", side_effect=AssertionError):
            info = brief(self.root, p)
        self.assertEqual(info["director"], "Check flow")
        self.assertIn("rain", info["papers"][0]["overlap"])
        report.write_text("{")
        self.assertIn("Director report unavailable", brief(self.root, p)["errors"])
