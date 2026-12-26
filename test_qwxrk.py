import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import qwxrk as q

ROOT = Path(__file__).resolve().parent


class Projects(unittest.TestCase):
    def setUp(self):
        self.r = q.builtins()
        self.p = self.r.plugins["cubes@1"].template()

    def test_fixture(self):
        p = q.decode((ROOT/"examples/cubes.qwxrk").read_text())
        self.assertEqual(self.r.process(p, True)["status"], "match")
        self.assertEqual(self.r.process(self.p, True)["result"], p["expected"])
        p["expected"]["B"]["volume"] = 7
        self.assertEqual(self.r.process(p, True)["status"], "mismatch")
        self.assertEqual(p["expected"]["B"]["volume"], 7)

    def test_inspect_does_not_run(self):
        def fail(_):
            self.fail("Inspection invoked plugin")
        self.r.register(q.Plugin("demo@1", "Method", "CPU", dict(
            question="Question", hypothesis="Claim", inputs={}), fail))
        self.assertTrue(self.r.process(self.r.plugins["demo@1"].template())["available"])

    def test_unknown_or_changed_plugin(self):
        for change in (dict(plugin="unknown@1"), dict(plugin="cubes@2"),
                       dict(method="Other"), dict(requirements="Other")):
            p = {**self.p, **change}
            self.assertFalse(self.r.process(p)["available"])
            with self.assertRaises(ValueError):
                self.r.process(p, True)

    def test_bad_files(self):
        for change in (dict(format="qwxrk/2"), dict(plugin="../code.py"), dict(revision=True),
                       dict(expected=None), dict(command="run"), dict(question=" ")):
            with self.assertRaises(ValueError):
                self.r.process({**self.p, **change})
        for raw in ('{"a":1,"a":2}', '{"x":NaN}', '{"x":1e999}', ' '*256001, '['*1500+']'*1500):
            with self.assertRaises(ValueError):
                q.decode(raw)

    def test_coordinates(self):
        for cells in ([], [[True,0,0]], [[0,0,0]]*2, [[0,0,0],[1,1,1]], [[10000,0,0]]):
            self.p["inputs"]["A"] = cells
            with self.assertRaises(ValueError):
                self.r.process(self.p, True)

    def test_paired(self):
        p = self.r.plugins["paired@1"].template()
        self.assertEqual(self.r.process(p, True)["result"],
                         dict(unit="mL", pairs=3, mean_change=2.0, higher=2, lower=1, tied=0))
        p["inputs"]["pairs"] *= 2
        with self.assertRaises(ValueError):
            self.r.process(p, True)

    def test_custom_plugin(self):
        self.r.load([ROOT/"examples/spread.py"])
        p = self.r.plugins["spread@1"].template()
        self.assertEqual(self.r.process(p, True)["result"], dict(range=3, count=3))
        with self.assertRaises(ValueError):
            self.r.load([ROOT/"examples/spread.py"])

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            def cli(*args):
                return subprocess.run([sys.executable, ROOT/"qwxrk.py", "--plugin",
                    ROOT/"examples/spread.py", *args], cwd=tmp, capture_output=True, text=True)
            self.assertEqual(cli("new", "spread@1", "-o", "a.qwxrk").returncode, 0)
            self.assertEqual(cli("run", "a.qwxrk", "-o", "b.qwxrk").returncode, 0)
            self.assertEqual(json.loads(cli("run", "b.qwxrk").stdout)["status"], "match")
            self.assertNotEqual(cli("new", "spread@1", "-o", "b.qwxrk").returncode, 0)
            path = Path(tmp)/"b.qwxrk"
            p = json.loads(path.read_bytes())
            p["expected"]["count"] = 2
            path.write_bytes(q.encode(p))
            result = cli("run", "b.qwxrk")
            self.assertEqual(result.returncode, 1)
            self.assertEqual(json.loads(result.stdout)["status"], "mismatch")
