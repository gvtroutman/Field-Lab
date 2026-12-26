"""Portable data-only research projects and trusted local plugin registry."""
import argparse
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import evidence_log
import json
from pathlib import Path
import re
import runpy
import sys
from typing import Callable

FORMAT = "qwxrk/1"
LIMIT = 256_000
TEXT = ("question", "hypothesis", "credit", "sources", "notes")
ID = re.compile(r"[a-z][a-z0-9-]{0,47}@[1-9][0-9]{0,5}")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    obj = dict(pairs)
    require(len(pairs) == len(obj), "Duplicate JSON field.")
    return obj


def encode(value):
    raw = json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                     separators=(",", ":")).encode()
    require(len(raw) <= LIMIT, "Project exceeds 256,000 bytes.")
    return raw


def decode(raw):
    require(len(raw.encode() if isinstance(raw, str) else raw) <= LIMIT, "Project exceeds 256,000 bytes.")
    try:
        value = json.loads(raw, object_pairs_hook=unique)
        stack = [(value, 0)]
        while stack:
            item, depth = stack.pop()
            require(depth <= 32, "JSON nesting exceeds 32 levels.")
            if isinstance(item, (dict, list)):
                children = item.values() if isinstance(item, dict) else item
                stack.extend((child, depth+1) for child in children)
            elif type(item) is int:
                require(abs(item) < 2**53, "Store larger integers as strings for browser compatibility.")
        encode(value)
        return value
    except (RecursionError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("Expected valid UTF-8 JSON with limited nesting.") from exc


@dataclass(frozen=True)
class Plugin:
    id: str
    method: str
    requirements: str
    example: dict
    run: Callable[[dict], dict]

    def template(self):
        return {"format": FORMAT, "plugin": self.id, "method": self.method,
                "requirements": self.requirements, "revision": 1,
                **{key: "" for key in TEXT}, **deepcopy(self.example)}


def validate(project):
    require(type(project) is dict and project.get("format") == FORMAT, "Expected qwxrk/1.")
    fields = {"format", "plugin", "method", "requirements", "revision", "inputs", *TEXT}
    if "parent" in project:
        require(isinstance(project["parent"], str) and re.fullmatch("[0-9a-f]{64}", project["parent"]),
                "Invalid parent project fingerprint.")
        fields.add("parent")
    require(set(project) in (fields, fields | {"expected"}), "Missing or unknown project fields.")
    for name in (*TEXT, "method", "requirements", "plugin"):
        value = project[name]
        require(isinstance(value, str) and len(value) <= 4000, f"Invalid {name} text.")
        if name not in ("sources", "notes", "credit"):
            require(value.strip(), f"Enter {name}.")
    require(ID.fullmatch(project["plugin"]), "Expected a plugin name and version, e.g. cubes@1.")
    require(type(project["revision"]) is int and 1 <= project["revision"] <= 999999,
            "Revision must be an integer from 1 to 999999.")
    require(type(project["inputs"]) is dict, "Inputs must be an object.")
    if "expected" in project:
        require(type(project["expected"]) is dict, "Expected result must be an object.")
    encode(project)


class Registry:
    def __init__(self):
        self.plugins = {}
        self.sources = {}
        self.journal = None

    def register(self, plugin):
        require(isinstance(plugin, Plugin) and callable(plugin.run), "Expected a Plugin.")
        require(not set(plugin.example) - {*TEXT, "inputs"}, "Unexpected template fields.")
        validate(plugin.template())
        require(plugin.id not in self.plugins, "Duplicate plugin ID.")
        self.plugins[plugin.id] = plugin
        self.sources[plugin.id] = evidence_log.source_hashes(plugin)

    def load(self, paths):
        # Only explicit operator arguments reach run_path. Project data never does.
        for path in paths:
            entry = runpy.run_path(str(path)).get("register")
            require(callable(entry), "Plugin must define register(registry).")
            entry(self)

    def process(self, project, run=False):
        validate(project)
        plugin = self.plugins.get(project["plugin"])
        available = bool(plugin and plugin.method == project["method"]
                         and plugin.requirements == project["requirements"])
        info = dict(available=available, sha256=hashlib.sha256(encode(project)).hexdigest())
        if not run:
            return info
        require(available, "Install the matching plugin version and check its method and requirements.")
        result = plugin.run(deepcopy(project["inputs"]))
        require(type(result) is dict, "Plugin must return an object.")
        result = decode(encode(result))
        if "expected" in project:
            status = "match" if encode(result) == encode(project["expected"]) else "mismatch"
        else:
            decode(encode(dict(project, expected=result)))
            status = "computed"
        info.update(status=status, result=result)
        receipt = evidence_log.receipt(project, info, self.sources[plugin.id], encode)
        info.update(sha256=receipt["project"], receipt=receipt)
        if self.journal:
            self.journal.append(receipt)
        return info


def cubes(inputs):
    from check_geometry import scan
    require(set(inputs) == {"A", "B"}, "Supply two shapes named A and B.")
    result = {}
    for label, cells in inputs.items():
        require(type(cells) is list and 1 <= len(cells) <= 64 and all(
            type(c) is list and len(c) == 3 and all(type(x) is int and 0 <= x < len(cells)
            for x in c) for c in cells), "Each shape needs 1-64 integer coordinate triples in bounds.")
        measured = scan(cells)
        result[label] = {k: measured[k] for k in ("area", "volume")}
    result["counterexample"] = (result["A"]["area"] == result["B"]["area"]
                                and result["A"]["volume"] != result["B"]["volume"])
    return result


def paired(inputs):
    from math import fsum
    from replication import observations
    require(set(inputs) == {"pairs", "unit"} and type(inputs["unit"]) is str
            and 0 < len(inputs["unit"].strip()) <= 40, "Supply pairs and a unit.")
    rows = inputs["pairs"]
    observations(rows)
    delta = [b-a for _, _, a, b in rows]
    return dict(unit=inputs["unit"], pairs=len(rows), mean_change=fsum(delta)/len(rows),
                higher=sum(x > 0 for x in delta), lower=sum(x < 0 for x in delta),
                tied=delta.count(0))


def simulation(inputs):
    import questions
    require(set(inputs) == {"lab", "metric", "setting", "op", "target", "seed"},
            "Supply lab, metric, setting, op, target and seed.")
    lab, seed = inputs["lab"], inputs["seed"]
    require(isinstance(lab, str) and lab in questions.METRICS, "Unknown simulation lab.")
    require(type(seed) is int and 0 <= seed < 10**9, "Seed must be an integer from 0 to 999999999.")
    spec = dict(inputs)
    for option in questions.SETTINGS[lab]:
        if type(spec["setting"]) is not bool and spec["setting"] == option:
            spec["setting"] = option
            break
    else:
        raise ValueError("Unsupported simulation setting.")
    return questions.run(spec, seed=seed)


def builtins():
    registry = Registry()
    registry.register(Plugin("cubes@1", "Scan a padded grid along three axes and count surface transitions.",
        "Core lab with NumPy and SciPy. Two shapes of up to 64 connected cubes each.",
        dict(question="Can equal surface areas enclose different volumes?",
             hypothesis="Two shapes can have the same number of exposed faces but different volumes.",
             credit="qwxrk lab", sources="voxel-evidence.json, area and volume counterexample",
             inputs={"A": [[x,0,0] for x in range(5)], "B": [[x,y,0] for y in range(2) for x in range(3)]}),
        cubes))
    registry.register(Plugin("paired@1", "Average B minus A over pairs, giving each pair equal weight.",
        "Core lab. Up to 5000 rows of [site, pair ID, A, B] from up to 100 sites.",
        dict(question="Does gutter B collect more water on average?",
             hypothesis="The mean paired change is positive.", sources="Synthetic example",
             notes="Descriptive comparison only. Unequal site sizes affect the pooled mean.",
             inputs=dict(unit="mL", pairs=[["Hill","1",42,48],["Hill","2",44,46],["Lake","1",45,43]])),
        paired))
    registry.register(Plugin("simulation@1", "Search one seeded batch and count candidates meeting the target.",
        "Core lab. One local batch using the selected lab's sampling rules.",
        dict(question="Can a modeled gutter collect at least 70% at channel capacity 35?",
             hypothesis="At least one sampled design meets the target.",
             notes="Exploratory simulation. Zero hits in this batch cannot establish impossibility.",
             inputs=dict(lab="water", metric="percent", setting=35, op="ge", target=70, seed=43)),
        simulation))
    import flagship
    flagship.register(registry, Plugin)
    import study_series
    study_series.register(registry, Plugin)
    import tess_forecast
    tess_forecast.register(registry, Plugin)
    import tess_holdout
    tess_holdout.register(registry, Plugin)
    return registry


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog="For agent tools use python qwxrk.py agent --help")
    parser.add_argument("--plugin", action="append", default=[], help="Trusted local Python file (executes code)")
    parser.add_argument("--evidence-dir", type=Path, help="Store local receipts or read history here")
    parser.add_argument("action", choices=["list", "new", "inspect", "run", "history"])
    parser.add_argument("target", nargs="?")
    parser.add_argument("-o", "--output", type=Path, help="Create a new file without overwriting")
    args = parser.parse_args()
    registry = builtins()
    registry.load(args.plugin)
    if args.evidence_dir:
        registry.journal = evidence_log.Journal(args.evidence_dir)
    if args.action == "list":
        for plugin in registry.plugins.values():
            print(plugin.id, plugin.method)
        return 0
    if not args.target:
        parser.error("Supply a plugin ID for new, or a project path for inspect/run.")
    if args.action == "new":
        if args.target not in registry.plugins:
            parser.error("Unknown plugin. Use list to see installed versions.")
        project = registry.plugins[args.target].template()
        if not args.output:
            parser.error("Use -o to name the new project.")
    else:
        with Path(args.target).open("rb") as stream:
            project = decode(stream.read(LIMIT+1).decode("utf-8-sig"))
        info = registry.process(project, args.action == "run")
        if args.action == "history":
            require(registry.journal and not args.output, "History requires --evidence-dir and writes to stdout.")
            print(json.dumps(registry.journal.history(info["sha256"], full=True), indent=2))
            return 0
        if info.get("status") == "computed":
            project["expected"] = info["result"]
        print(json.dumps(dict(project=project, **info), indent=2))
        if info.get("status") == "mismatch":
            return 1
        if args.output:
            require(info.get("status") == "computed", "Record only a draft run. Original preserved.")
    if args.output:
        raw = encode(project)
        with args.output.open("xb") as stream:
            stream.write(raw)
    return 0


if __name__ == "__main__":
    # Let plugin authors import the same Plugin class when invoked as a script.
    sys.modules["qwxrk"] = sys.modules[__name__]
    try:
        if sys.argv[1:2] == ["agent"]:
            from agent_api import main as agent_main
            sys.exit(agent_main(sys.argv[2:]))
        sys.exit(main())
    except (ValueError, OSError, RecursionError) as exc:
        sys.exit(f"Project error: {exc}")
