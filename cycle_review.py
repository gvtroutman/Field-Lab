"""Explain a supervised cycle without running any proposed experiment."""
from hashlib import sha256
from math import log2
import sqlite3

from investigation import history, SCOPE
from qwxrk import encode


def candidate(base, choice):
    inputs = dict(base["inputs"])
    if base["plugin"] == "rain@1":
        inputs["capacity"] = choice
    else:
        inputs["pairs"] = [r for r in inputs["pairs"] if r[0] != choice]
    return dict(base, inputs=inputs)


def memory(folder, key, proposal):
    try:
        matches = history(folder, proposal, exclude=key)
    except (OSError, sqlite3.Error, KeyError, ValueError, TypeError, AttributeError):
        return dict(count=None, refs=[], warning="Notebook history unavailable. Review the risk of a repeated failure.")
    adverse = [r for r in matches if r["status"] in ("mismatch", "failed")]
    distinct = {r["result"] for r in matches if r.get("result")}
    warning = ""
    if adverse:
        warning = "Earlier identical inputs failed or disagreed. Inspect the prior record before retrying."
    elif len(distinct) > 1:
        warning = "Identical inputs produced different outputs. Check versions and data before retrying."
    return dict(count=len(matches), refs=(adverse or matches)[:3], warning=warning)


def explain(base, state, choice, prior):
    rain = base["plugin"] == "rain@1"
    trials = state["trials"]
    rows = []
    def add(label, text):
        rows.append([label, text])

    add("Evidence", SCOPE[base["plugin"]])
    add("Replication", "No independent replication established. Arithmetic checks reuse the original inputs.")
    if not trials:
        add("Open question", "The baseline is unverified. Resolve the discrepancy before interpreting follow-ups.")
        return rows
    if rain:
        target = state["target"]
        low = max([4]+[x for x,y in trials if y < target])
        high = min([51]+[x for x,y in trials if y >= target])
        add("Assumption", "Capture cannot fall as capacity rises on the same layout.")
        add("Alternative", "Routing losses may limit capture even with extra capacity.")
        add("Simulation", f"Last checked capacity {trials[-1][0]} captured {trials[-1][1]/100:.2f}%.")
        if choice is not None and not state["done"]:
            # Possible first-passing capacities are low+1 through high, including
            # sentinel 51 for no solution. A balanced split maximizes binary entropy.
            a, b = choice-low, high-choice
            p = a/(a+b)
            gain = -p*log2(p)-(1-p)*log2(1-p)
            add("Prediction", f"Capacity {choice} reaches {target/100:g}% capture.")
            add("Why this test", f"Splits {a+b} possible thresholds into {a} and {b}. "
                f"Expected information gain {gain:.3f} bits if all remaining thresholds are equally likely. "
                "No solution counts as one possibility when still feasible.")
            add("Decision rule", f"At or above target, search at or below {choice}. Otherwise exclude capacities through {choice}.")
        add("External check", "Measure delivered and collected mass on the same layout under varied inflow.")
    else:
        pairs = base["inputs"]["pairs"]
        sites = {r[0] for r in pairs}
        add("Hypothesis", "The pooled direction holds after removing any one site.")
        add("Alternative", "An unusually large site or extreme differences may determine the pooled direction.")
        add("Data summary", f"Baseline mean {trials[0][1]:.6g} {base['inputs']['unit']}. "
            f"Checked {len(trials)-1} of {len(sites)} single-site exclusions.")
        if choice is not None and not state["done"]:
            count = sum(r[0] == choice for r in pairs)
            direction = "positive" if trials[0][1] > 0 else "negative"
            add("Prediction", f"Mean B minus A stays {direction} without {choice}.")
            add("Why this test", f"{choice} contributes {count} of {len(pairs)} pairs and has the largest remaining "
                "absolute sum of deviations from the pooled mean. This is an influence heuristic, not a probability.")
            add("Decision rule", "Stop if the mean reaches zero or reverses sign. Otherwise check the next untested site.")
        add("External check", "Obtain new pairs at other sites with matched units and measurement order.")
    if prior:
        if prior["count"] is not None:
            add("Previous work", f"{prior['count']} exact matches for the proposed inputs in the last 100 entries "
                "outside this notebook. Replays do not add independent evidence.")
        for ref in prior["refs"]:
            add("Prior project", f"{ref['date']} / {ref['status']} / {ref['ref']}")
        if prior["warning"]:
            add("Review required", prior["warning"])
    return rows


def audit(state, base, action, note, choice, prior, run):
    rows = explain(base, state, choice, prior)
    return dict(format="qwxrk-decision/1", action=action, rationale=note,
                source=sha256(encode(base)).hexdigest(), run=run,
                nextInput=sha256(encode(candidate(base, choice)["inputs"])).hexdigest() if prior else None,
                prior=prior, explanation=rows, review=bool(prior and prior["warning"]))
