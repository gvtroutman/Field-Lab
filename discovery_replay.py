"""Run the fixed comparisons. No network, notebook or search state is used."""
import csv
from hashlib import sha256
from io import StringIO
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def thermal(heights, h):
    import numpy as np
    from experiments import thermal as solve
    from reference_solvers import fin
    score = float(solve(None, None, np.array(heights), conductance=h)[0])
    if not math.isclose(score, fin(heights, h), rel_tol=1e-10):
        raise ValueError("Independent heat solver disagrees")
    return score


def water(arrows, rain, capacity, equal=False):
    import numpy as np
    from experiments import water as solve
    flow = [0.] * 13
    for _ in range(10):
        out = [0.] * 13
        for i, step in enumerate(arrows):
            retained = .99 if equal or not step else .97
            out[i+step] += retained * min(capacity, flow[i]+rain)
        flow = out
    score = sum(flow[5:8]) / (130*rain)
    if not equal:
        # Rescale flow to unit rainfall for the original vectorized solver.
        ref = solve(None, None, np.tile(arrows, 10), capacity=capacity/rain)[0]
        if not math.isclose(score, ref, rel_tol=1e-10):
            raise ValueError("Water balance implementations disagree")
    return score


def engineering(name, p):
    rows = []
    a, b = p["baseline"], p["candidate"]
    for stage in ("screen", "challenge"):
        for x in p[stage]:
            if name == "thermal":
                base, candidate = thermal(a, x), thermal(b, x)
                gain = candidate/base-1
                stress = thermal(b, x/2)/base-1
            else:
                def capture(layout, equal=False):
                    return water(layout, x, p["capacity"], equal)
                base, candidate = capture(a), capture(b)
                gain = candidate-base
                stress = capture(b, True)-capture(a, True)
            rows.append(dict(stage=stage, setting=x, baseline=round(base, 9),
                             candidate=round(candidate, 9), gain=round(gain, 9),
                             sensitivity_gain=round(stress, 9), meets=gain >= p["threshold"]))
    return rows, "met" if all(r["meets"] for r in rows if r["stage"] == "challenge") else "not met"


def astronomy(p, events):
    groups = {}
    for event in events:
        if event["width"] == p["width"]:
            phases = groups.setdefault(event["cycle"], {})
            if event["phase"] in phases:
                raise ValueError("Duplicate phase")
            phases[event["phase"]] = event
    rows = []
    for cycle, phases in sorted(groups.items()):
        row = dict(cycle=cycle)
        for field in ("corrected", "raw"):
            depths = {k: e[field] for k, e in phases.items() if e[field] is not None}
            row[field+"_n"] = len(depths)
            for k, label in ((0, "predicted"), (4, "control")):
                row[field+"_"+label] = depths[k]/10 if k in depths else None
            row[field+"_rank"] = (sum(d >= depths[0] for d in depths.values())
                                  if 0 in depths and len(depths) >= p["minimum_phases"] else None)
        rank = row["corrected_rank"]
        row["meets"] = None if rank is None else rank <= p["max_rank"]
        rows.append(row)
    eligible = [r["meets"] for r in rows if r["meets"] is not None]
    if len(eligible) < p["minimum_cycles"]:
        return rows, "insufficient coverage"
    return rows, "met" if all(eligible) else "not met"


def evaluate(name, plan):
    if name == "astronomy":
        data = json.loads((ROOT/"examples/forecast-events.json").read_bytes())
        return astronomy(plan, data["events"])
    return engineering(name, plan)


def table(rows):
    buf = StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode()


def verify():
    sums = json.loads((ROOT/"manifest.json").read_bytes())
    paths = {p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*")
             if p.is_file() and "__pycache__" not in p.parts and p.name != "manifest.json"}
    if set(sums) != paths:
        raise ValueError("File list differs from manifest")
    for path, expected in sums.items():
        if sha256((ROOT/path).read_bytes()).hexdigest() != expected:
            raise ValueError("Changed file: "+path)
    plans = json.loads((ROOT/"discovery_protocol.json").read_bytes())
    name, = plans
    rows, outcome = evaluate(name, plans[name])
    if table(rows) != (ROOT/"results.csv").read_bytes() or outcome != (ROOT/"decision.txt").read_text().strip():
        raise ValueError("Result or decision differs")
    print(name, outcome, "verified", len(rows), "rows")


if __name__ == "__main__":
    verify()
