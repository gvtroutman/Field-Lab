from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import qwxrk
import research_cycle
import study_book


class CycleTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.books = study_book.Books(Path(folder.name))
        self.registry = qwxrk.builtins()

    def start(self, plugin="rain@1", budget=8, target=6000):
        base = self.registry.plugins[plugin].template()
        self.source = self.books.run("new", self.registry, base)["book"]
        return self.step(dict(book=self.source, version=1, budget=budget, target=target), "start")

    def step(self, data, action="next"):
        return research_cycle.step(self.books,self.registry,dict(data,action=action))

    def finish(self,data):
        for i in range(12):
            if data["cycle"]["done"]:
                return data["cycle"]
            data = self.step(data)
        self.fail("Cycle exceeded the run limit")

    def test_rain_matches_exhaustive_search(self):
        data = self.start()
        state = self.finish(data)
        plugin = self.registry.plugins["rain@1"]
        result = next(i for i in range(5,51) if plugin.run(dict(plugin.template()["inputs"],capacity=i))["capture_basis_points"]>=6000)
        self.assertIn(f"is {result}.", state["message"])
        self.assertLessEqual(state["used"],8)
        entries = self.books.read(data["book"])
        self.assertEqual(len(self.books.read(self.source)),1)
        for previous,current in zip(entries[::2],entries[2::2]):
            self.assertEqual(previous["receipt"]["project"],current["project"]["parent"])
            self.assertEqual(self.registry.process(current["project"],True)["status"],"match")

    def test_unreachable_and_budget(self):
        self.assertIn("No capacity", self.finish(self.start(target=10000))["message"])
        state = self.finish(self.start(budget=2))
        self.assertEqual(state["used"],2)
        self.assertIn("Budget exhausted",state["message"])
        for n in (1,13,True):
            with self.assertRaises(ValueError):
                self.start(budget=n)

    def test_site_sensitivity(self):
        state = self.finish(self.start("paired@1"))
        self.assertEqual(state["trials"],[[None,2.0],["Hill",-2.0]])
        self.assertIn("direction",state["message"])

    def test_stale_approval_and_stop(self):
        first = self.start()
        second = self.step(first)
        with self.assertRaises(ValueError):
            self.step(first)
        stopped = self.step(second,"stop")
        self.assertEqual(stopped["cycle"]["used"],2)
        with self.assertRaises(ValueError):
            self.step(stopped)

    def test_verification_halts_before_followup(self):
        with patch.object(research_cycle,"checked",return_value=False):
            state = self.start()["cycle"]
        self.assertTrue(state["done"])
        self.assertIn("Verification failed",state["message"])

    def test_unsupported_study(self):
        with self.assertRaises(ValueError):
            self.start("grid@1")
