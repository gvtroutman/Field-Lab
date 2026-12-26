import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch
from urllib.request import Request, urlopen

import field
import freeform
import question_campaign as campaign
import questions


class CampaignTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.index = Path(folder.name) / "summary.json"
        self.plan = dict(kind="numeric", title="Distance", label="metres", assumptions="Constant speed",
                         steps=1, parameters={"speed": [0, 10]}, initial={}, update={}, output="speed*2")

    def test_fixed_model_and_counterexamples(self):
        with patch.object(freeform, "propose", return_value=(self.plan, "test")) as propose:
            result = campaign.run(dict(question="Distance in two seconds?"), self.index)
        propose.assert_called_once()
        report = result["campaign"]
        self.assertIn("unavailable", report["literature"]["status"])
        self.assertEqual([r["mean"] for r in report["runs"][2:]], [0, 20])
        self.assertIn("All minima, All maxima", report["challenge"])
        self.assertEqual(result["plan"]["parameters"]["speed"], [0, 10])
        json.dumps(result, allow_nan=False)

    def test_invalid_endpoint_preserved(self):
        plan = dict(self.plan, output="1/speed")
        with patch.object(freeform, "propose", return_value=(plan, "test")):
            report = campaign.run(dict(question="Inverse speed?"), self.index)["campaign"]
        self.assertIn("error", report["runs"][2])
        self.assertAlmostEqual(report["runs"][3]["mean"], .1)

    def test_unsupported(self):
        with patch.object(freeform, "propose", return_value=({"kind":"unsupported","reason":"Need units"}, "test")):
            self.assertEqual(campaign.run(dict(question="How far?"), self.index), dict(reason="Need units"))
        with self.assertRaises(ValueError):
            campaign.run(dict(question=" "), self.index)

    def test_surface_failure_is_recorded(self):
        first = dict(seed=9, plan=dict(kind="surface", parameters={}),
                     result=dict(trials=32, valid=5, consistent=2, shapes=[dict(distance=2)]))
        with patch.object(freeform, "execute", side_effect=[ValueError("No mesh"), first["result"]]):
            report = campaign.model_checks(first)
        self.assertIn("2 of 3", report["finding"])
        self.assertEqual(report["runs"][1]["error"], "No mesh")

    def test_campaign_api_and_replay(self):
        self.index.write_text(json.dumps(dict(studies=dict(water=dict(refs=dict(
            papers=[dict(title="Rain collection"), dict(title="Rain collection")]))))))
        spec = dict(lab="water", metric="percent", target=101, op="ge", setting=10)
        with field.ThreadingHTTPServer(("127.0.0.1", 0), field.Handler) as server, patch.object(
                field, "port", server.server_port, create=True), patch.object(field.Handler, "campaign_index", self.index):
            base = f"http://127.0.0.1:{server.server_port}"
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                req = Request(base+"/question-campaign", json.dumps(dict(
                    question="Collect rain?", spec=spec)).encode(), {"Content-Type":"application/json","Origin":base})
                with urlopen(req, timeout=20) as response:
                    report = json.load(response)["result"]["campaign"]
            finally:
                server.shutdown()
        runs = report["runs"]
        self.assertEqual([r["setting"] for r in runs], [10, 10, 10, 15])
        self.assertEqual(len({r["seed"] for r in runs}), 3)
        self.assertEqual(runs[-1]["seed"], runs[0]["seed"])
        self.assertIn("0 of 3", report["finding"])
        self.assertEqual(len(report["literature"]["leads"]), 1)
        for r in runs:
            replay = questions.run(dict(spec, setting=r["setting"]), seed=r["seed"])
            self.assertEqual(replay["best"], r["best"])

    def test_budget_enforced_before_work(self):
        with patch.object(freeform, "build") as build:
            for budget in (-1, 7, 1.2, True, None, "3"):
                with self.assertRaises(ValueError):
                    campaign.run(dict(question="Test", budget=budget), self.index)
            build.assert_not_called()

    def test_threshold_selects_by_outcome_and_stops(self):
        spec = dict(lab="water", metric="percent", target=70, op="ge", setting=35)
        runs = [dict(setting=35, hits=n, best=72, seed=i) for i, n in enumerate([1, 0, 1])]
        self.assertEqual(campaign.next_search(spec, runs)[0], 35)
        runs[1]["hits"] = 1
        runs.append(dict(setting=25, hits=0, best=60, seed=0))
        self.assertEqual(campaign.next_search(spec, runs)[0], 25)
        result = campaign.run(dict(question="Collect rain?", spec=dict(spec, target=0), budget=6), self.index)
        report = result["campaign"]
        self.assertEqual(report["adaptive"]["used"], 3)
        self.assertIn("No further", report["adaptive"]["stop"])
        self.assertEqual(set(r["setting"] for r in report["runs"]), set(questions.SETTINGS["water"]))

    def test_adaptive_interval_uses_previous_evidence(self):
        with patch.object(freeform, "propose", return_value=(self.plan, "test")) as propose:
            result = campaign.run(dict(question="Distance?", budget=3), self.index)
        propose.assert_called_once()
        report = result["campaign"]
        self.assertEqual(report["adaptive"]["used"], 3)
        follow = report["runs"][4:]
        left, right = 0, 1
        lo, _, hi = report["runs"][0]["quantiles"]
        for r in follow:
            self.assertEqual(r["fraction"], (left + right) / 2)
            if lo <= r["mean"] <= hi:
                left = r["fraction"]
            else:
                right = r["fraction"]
        for r in follow:
            replay = freeform.execute(dict(self.plan, parameters=r["parameters"]), r["seed"])
            self.assertEqual(r["mean"], replay["mean"])
        self.assertIn("budget reached", report["adaptive"]["stop"])
        self.assertIn(f"{(left+right)/2:.2%}", report["adaptive"]["openQuestion"])

    def test_fixed_parameters_stop_and_failure_costs_budget(self):
        fixed = dict(self.plan, parameters={"speed":[2, 2]})
        with patch.object(freeform, "propose", return_value=(fixed, "test")):
            report = campaign.run(dict(question="Distance?", budget=3), self.index)["campaign"]
        self.assertEqual(report["adaptive"]["used"], 0)
        spec = dict(lab="network", setting=2, target=90, metric="connected", op="ge")
        report = dict(spec=spec, runs=[dict(setting=2, best=80, seed=i, hits=0) for i in range(3)])
        with patch.object(questions, "run", side_effect=ValueError("No candidates")):
            campaign.adapt({}, report, 3)
        self.assertEqual(report["adaptive"]["used"], 1)
        self.assertEqual(report["runs"][-1]["error"], "No candidates")

    def test_mesh_refinement_stops_on_plateau(self):
        plan = dict(kind="surface", parameters={"size":[0, 1]})
        best = dict(bestParameters={"size":.9}, bestDistance=2, seed=50)
        runs = [best, dict(best, bestDistance=1), dict(best, bestDistance=1)]
        check = campaign.follow_surface(plan, runs)
        self.assertEqual(check["parameters"]["size"], [.65, 1])
        self.assertIsNone(campaign.follow_surface(plan, runs+runs[1:]))

    def test_memory_defers_misses_without_changing_fresh_data(self):
        spec = dict(lab="water", metric="percent", op="ge", target=100, setting=45)
        history = [dict(seed=30, spec=dict(spec, setting=10),
                        runs=[dict(seed=n, setting=10, hits=0) for n in (30, 31)])]
        result = campaign.run(dict(question="All rain?", spec=spec, history=history, budget=6), self.index)
        c = result["campaign"]
        self.assertEqual(c["memory"]["deferred"], [10])
        self.assertEqual([r["setting"] for r in c["runs"][:3]], [45]*3)
        self.assertNotIn(10, [r["setting"] for r in c["runs"]])
        spec["setting"] = 10
        c = campaign.run(dict(question="All rain?", spec=spec, history=history, budget=0), self.index)["campaign"]
        self.assertEqual([r["setting"] for r in c["runs"][:3]], [10]*3)

    def test_conflicts_and_duplicate_seeds(self):
        spec = dict(lab="network", metric="connected", op="ge", target=90, setting=1)
        row = dict(seed=7, setting=5, hits=0)
        old = dict(spec=spec, seed=7, runs=[row, row])
        self.assertEqual(campaign.recall([old, old], spec, None)["deferred"], [])
        old["runs"].append(dict(row, seed=8, hits=1))
        memory = campaign.recall([old], spec, None)
        self.assertEqual(memory["mixed"], [5])
        runs = [dict(setting=1, hits=1, seed=1, best=95)]
        self.assertEqual(campaign.next_search(spec, runs, memory)[0], 5)
        for change in (dict(target=80), dict(op="le"), dict(metric="length"), dict(lab="water")):
            self.assertFalse(campaign.recall([old], dict(spec, **change), None)["sources"])

    def test_custom_memory_requires_same_model_and_rechecks_probe(self):
        key = campaign.recall([], None, self.plan)["model"]
        probe = dict(role="Follow-up", edge="All maxima", fraction=.75, error=False)
        history = [dict(seed=7, model=key, runs=[probe])]
        altered = dict(self.plan, output="speed*3")
        self.assertFalse(campaign.recall(history, None, altered)["sources"])
        runs = [dict(role="Initial", quantiles=[1, 10, 19], mean=10, seed=77),
                dict(role="All maxima", parameters={"speed":[10,10]}, mean=20)]
        memory = campaign.recall(history, None, self.plan)
        check = campaign.follow_numeric(self.plan, runs, memory)
        self.assertEqual(check["fraction"], .75)
        self.assertEqual(check["seed"], 77)
        probe["fraction"] = 12
        self.assertEqual(campaign.follow_numeric(self.plan, runs, memory)["fraction"], .5)

    def test_failed_endpoint_is_skipped_for_identical_plan(self):
        runs = [dict(role="Initial", seed=12, mean=10, quantiles=[0,10,20])]
        memory = dict(probes=[dict(variable="speed", end=0, error=True)])
        self.assertEqual(campaign.follow_numeric(self.plan, runs, memory)["end"], 1)
        memory["probes"].append(dict(variable="speed", end=1))
        self.assertIsNone(campaign.follow_numeric(self.plan, runs, memory))
