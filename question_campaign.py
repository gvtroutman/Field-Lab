"""Bounded research campaigns. Reuse one model throughout each investigation."""
import hashlib
import json
import re
from datetime import datetime, timezone

import freeform
import questions


def literature(path, query, lab):
    try:
        studies = json.loads(path.read_text(encoding="utf8"))["studies"]
        if not isinstance(studies, dict):
            raise ValueError()
    except (OSError, ValueError, KeyError, TypeError):
        return dict(status="Local literature index unavailable.", leads=[])
    terms = set(re.findall(r"[a-z]{4,}", query.lower())) - set(
        "what which will that this from does with have when would could about after more than between".split())
    found = {}
    for topic, study in studies.items():
        if not isinstance(study, dict) or not isinstance(study.get("refs"), dict):
            continue
        papers = study["refs"].get("papers")
        for paper in papers if isinstance(papers, list) else []:
            if not isinstance(paper, dict) or not isinstance(paper.get("title"), str):
                continue
            title = paper["title"]
            overlap = terms.intersection(re.findall(r"[a-z]+", title.lower()))
            score = len(overlap) + 2 * (topic == lab)
            if score and score > found.get(title, {}).get("score", 0):
                found[title] = dict(title=title, topic=topic, score=score, terms=sorted(overlap),
                                    url=paper.get("url"), doi=paper.get("doi"))
    leads = sorted(found.values(), key=lambda p: -p["score"])[:4]
    return dict(status=("Related papers from the local index." if leads else "No matching local papers."),
                leads=leads, query=query, studies=len(studies))


def threshold(spec, first):
    lab, setting = spec["lab"], spec["setting"]
    symbol = {"ge": ">=", "le": "<=", "eq": "="}[spec["op"]]
    test = f"{lab} {spec['metric']} {symbol} {spec['target']} at setting {setting}"
    runs = [dict(role="Initial", setting=setting, **first)]
    for offset in (1, 2):
        runs.append(dict(role="Repeat", setting=setting,
                         **questions.run(spec, seed=(first["seed"] + offset) % 10**9)))
    conditions = questions.SETTINGS[lab]
    i = conditions.index(setting)
    for j in (i-1, i+1):
        if 0 <= j < len(conditions):
            changed = dict(spec, setting=conditions[j])
            runs.append(dict(role="Challenge", setting=conditions[j],
                             **questions.run(changed, seed=first["seed"])))
    successes = sum(bool(r["hits"]) for r in runs[:3])
    misses = [str(r["setting"]) for r in runs[3:] if not r["hits"]]
    best = [r["best"] for r in runs[:3]]
    return dict(hypothesis="Every search batch finds at least one design meeting " + test + ".",
                finding=f"{successes} of 3 searches reached the target at the requested setting.",
                challenge=("No matches at nearby settings " + ", ".join(misses) + "." if misses else
                           "Each nearby setting tested produced a match.") +
                          " These searches can select different designs. A miss does not prove impossibility.",
                uncertainty=f"Best values across the three searches ranged from {min(best):.6g} to {max(best):.6g}. "
                            "Adaptive trials cannot estimate a population success rate.",
                runs=runs, spec=spec)


def summarize(r):
    if "shapes" not in r:
        return r
    best = r["shapes"][0]
    return dict(trials=r["trials"], valid=r["valid"], consistent=r["consistent"],
                bestDistance=best["distance"], bestParameters=best.get("parameters", {}))


def model_checks(first):
    plan, seed, base = first["plan"], first["seed"], first["result"]
    surface = plan["kind"] == "surface"
    runs = [dict(role="Initial", seed=seed, **summarize(base))]

    def check(role, key, parameters):
        try:
            result = freeform.execute(dict(plan, parameters=parameters), key)
            evidence = summarize(result)
        except (ValueError, ArithmeticError, RuntimeError) as exc:
            evidence = dict(error=str(exc)[:300])
        runs.append(dict(role=role, seed=key, parameters=parameters, **evidence))

    params = plan["parameters"]
    check("Repeat", seed ^ 1, params)
    if surface:
        check("Challenge", seed ^ 2, params)
        failed = sum("error" in r for r in runs)
        return dict(hypothesis="The same equation yields a consistent closed mesh in every batch.",
                    finding=f"{3-failed} of 3 batches produced meshes that passed both grid checks.",
                    challenge=f"{failed} batches failed. Inspect the two-grid screening counts below.",
                    uncertainty="Three seeds only. Mesh consistency and reference distance cannot establish novelty.",
                    runs=runs)
    lo, _, hi = base["quantiles"]
    if any(a != b for a, b in params.values()):
        for i, role in enumerate(("All minima", "All maxima")):
            check(role, seed, {k: [v[i], v[i]] for k, v in params.items()})
    else:
        check("Challenge", seed ^ 2, params)
    outside = [r["role"] for r in runs[1:] if "mean" in r and not lo <= r["mean"] <= hi]
    failed = [r["role"] for r in runs[1:] if "error" in r]
    return dict(hypothesis="Repeat and challenge means stay inside the initial model's 5th to 95th percentiles.",
                finding=f"{plan['label']} averaged {base['mean']:.6g} in the initial simulation.",
                challenge="Means outside the range: " + (", ".join(outside) or "none") +
                          ". Failed checks: " + (", ".join(failed) or "none") + ".",
                uncertainty=f"Initial simulated range (5th to 95th percentile) {lo:.6g} to {hi:.6g}. "
                            "This describes model outputs. It excludes model error and untested parameter combinations.",
                runs=runs)


def recall(history, spec, plan):
    """Treat browser summaries only as planning hints. Never add them to fresh results."""
    model = None if spec else hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    sources, settings, probes, seen = [], {}, [], set()
    for entry in history[:24] if isinstance(history, list) else []:
        if not isinstance(entry, dict) or not isinstance(entry.get("runs"), list):
            continue
        old = entry.get("spec")
        if spec:
            if not isinstance(old, dict) or any(old.get(k) != spec[k] for k in ("lab", "metric", "op", "target")):
                continue
        elif entry.get("model") != model:
            continue
        seed = entry.get("seed")
        if type(seed) is not int or seed in seen or not 0 <= seed < 2**32:
            continue
        seen.add(seed)
        sources.append(dict(seed=seed, created=str(entry.get("created", ""))[:40]))
        for row in entry["runs"][:12]:
            if not isinstance(row, dict):
                continue
            if spec:
                s, key, hits = (row.get(k) for k in ("setting", "seed", "hits"))
                if (type(s) in (float, int) and s in questions.SETTINGS[spec["lab"]]
                        and type(key) is int and type(hits) is int and 0 <= hits <= 128):
                    settings.setdefault(s, {})[key] = bool(hits)
            elif row.get("role") == "Follow-up":
                probes.append(row)
    # Only defer optional searches after multiple distinct seeds with no matches.
    deferred = sorted(s for s, outcomes in settings.items() if len(outcomes) >= 2 and not any(outcomes.values()))
    mixed = sorted(s for s, outcomes in settings.items() if len(set(outcomes.values())) > 1)
    return dict(model=model, sources=sources, deferred=deferred, mixed=mixed, probes=probes)


def next_search(spec, runs, memory=None):
    """Use new seeds for disagreements and paired seeds for new conditions."""
    settings = questions.SETTINGS[spec["lab"]]
    anchor = spec["setting"]
    groups = {s: [r for r in runs if r["setting"] == s] for s in settings}
    hits = sum(bool(r["hits"]) for r in groups[anchor])
    if 0 < hits < len(groups[anchor]) < 5:
        return anchor, "The original searches disagree. Does another seed reach the target?"
    for s, batch in groups.items():
        if len(batch) == 1 and bool(batch[0]["hits"]) != bool(runs[0]["hits"]):
            return s, f"Setting {s} changed the original outcome. Does that change repeat?"
    memory = memory or {}
    candidates = [s for s in settings if not groups[s] and s not in memory.get("deferred", [])]
    for s in candidates:
        if s in memory.get("mixed", []):
            return s, f"Earlier campaigns disagree at setting {s}. Can a fresh search resolve the conflict?"
    if not candidates:
        return None
    # Prefer extending the frontier where the observed result may reverse.
    def priority(s):
        neighbor = min((v for v in settings if groups[v]),
                       key=lambda v: abs(settings.index(v) - settings.index(s)))
        distance = abs(settings.index(neighbor) - settings.index(s))
        return distance, abs(groups[neighbor][0]["best"] - spec["target"])
    chosen = min(candidates, key=priority)
    goal = "lose the match" if hits else "reach the target"
    return chosen, f"Can a nearby untested condition {goal}? Probe setting {chosen}."


def follow_search(spec, runs, memory=None):
    decision = next_search(spec, runs, memory)
    if not decision:
        return None
    setting, why = decision
    n = sum(r["setting"] == setting for r in runs)
    seed = (runs[0]["seed"] + n) % 10**9
    row = dict(setting=setting, seed=seed, why=why)
    try:
        row.update(questions.run(dict(spec, setting=setting), seed=seed))
    except (ValueError, ArithmeticError, RuntimeError) as exc:
        row.update(error=str(exc)[:300])
    return row


def follow_numeric(plan, runs, memory=None):
    params = plan["parameters"]
    probes = (memory or {}).get("probes", [])
    lo, _, hi = runs[0]["quantiles"]

    def unusual(r):
        return "error" in r or not lo <= r["mean"] <= hi

    extremes = [r for r in runs if r["role"] in ("All minima", "All maxima")]
    shifted = [r for r in extremes if unusual(r)]
    if shifted:
        edge = max(shifted, key=lambda r: float("inf") if "error" in r else abs(r["mean"] - runs[0]["mean"]))
        # Interpolate from the original distribution to a point mass at the extreme.
        left, right = 0., 1.
        for r in runs:
            if "fraction" in r:
                if unusual(r):
                    right = r["fraction"]
                else:
                    left = r["fraction"]
        f = (left + right) / 2
        # Recheck the last successful interior point before narrowing the new interval.
        prior = [r for r in probes if r.get("edge") == edge["role"] and not r.get("error")
                 and type(r.get("fraction")) in (int, float) and 0 < r["fraction"] < 1]
        resume = prior and not any("fraction" in r for r in runs)
        if resume:
            f = prior[0]["fraction"]
        bounds = {k: [(1-f)*x + f*edge["parameters"][k][0] for x in pair] for k, pair in params.items()}
        why = (f"{edge['role']} gave an outlying mean or failed. Does moving {f:.2%} "
               "toward that extreme still produce an outlier or error?")
        if resume:
            why = "Recheck the last completed probe from a matching model. " + why
        return dict(parameters=bounds, fraction=f, edge=edge["role"], why=why, seed=runs[0]["seed"])
    # Joint changes can cancel. Isolate inputs, prioritizing the opposite end of a sensitive input.
    tested = [(r["variable"], r["end"]) for r in runs if "variable" in r]
    choices = [(k, i) for i in range(2) for k, (a, b) in params.items() if a != b and (k, i) not in tested]
    covered = [(r.get("variable"), r.get("end")) for r in probes]
    choices = [pair for pair in choices if pair not in covered]
    if not choices:
        return None
    last = runs[-1]
    key, i = choices[0]
    if unusual(last) and (last.get("variable"), 1) in choices:
        key, i = last["variable"], 1
    value = params[key][i]
    prefix = "Explore an input endpoint missing from earlier campaigns. " if covered else ""
    return dict(parameters={**params, key: [value, value]}, variable=key, end=i, seed=runs[0]["seed"],
                why=prefix + f"Joint extremes stayed in range. Does fixing only {key} at {value} change that?")


def follow_surface(plan, runs, memory=None):
    if not any(a != b for a, b in plan["parameters"].values()):
        return None
    best = max((r for r in runs if "bestDistance" in r), key=lambda r: r["bestDistance"])
    if len(runs) >= 5 and best not in runs[-2:]:
        return None
    radius = .4 if "error" in runs[-1] else .25 / (len(runs)-2)
    past = (memory or {}).get("probes", [])
    widen = len(runs) == 3 and any(r.get("error") for r in past)
    if widen:
        radius = .4
    bounds = {}
    for k, (a, b) in plan["parameters"].items():
        center = best["bestParameters"][k]
        bounds[k] = [max(a, center-radius*(b-a)), min(b, center+radius*(b-a))]
    why = "Widen the search after a failed mesh check." if "error" in runs[-1] else "Refine around the most distant consistent mesh."
    if widen:
        why = "An earlier refinement failed with this equation. Try a wider neighborhood."
    return dict(parameters=bounds, seed=runs[0]["seed"] ^ len(runs),
                why=why + f" Can a nearby mesh exceed distance {best['bestDistance']:.6g}?")


def adapt(first, report, budget, memory=None):
    runs = report["runs"]
    initial = len(runs)
    spec = report.get("spec")
    plan = first.get("plan")
    stop = "Follow-up budget reached." if budget else "Follow-ups disabled."
    for _ in range(budget):
        if spec:
            row = follow_search(spec, runs, memory)
        else:
            planner = follow_surface if plan["kind"] == "surface" else follow_numeric
            row = planner(plan, runs, memory)
            if row:
                try:
                    result = freeform.execute(dict(plan, parameters=row["parameters"]), row["seed"])
                    row.update(summarize(result))
                except (ValueError, ArithmeticError, RuntimeError) as exc:
                    row.update(error=str(exc)[:300])
        if not row:
            stop = "No further distinct checks selected by this plan."
            break
        row["role"] = "Follow-up"
        runs.append(row)
        if "error" in row and (spec or "error" in runs[-2]):
            stop = "Stopped after simulation errors. Review the failed checks."
            break
    extra = runs[initial:]
    valid = [r for r in extra if "error" not in r]
    finding = ""
    if valid:
        if spec:
            matched = sum(bool(r["hits"]) for r in valid)
            finding = f"{matched} of {len(valid)} completed follow-ups reached the target across tested settings."
        elif plan["kind"] == "surface":
            before = max(r["bestDistance"] for r in runs[:initial] if "bestDistance" in r)
            after = max(r["bestDistance"] for r in valid)
            finding = f"Best follow-up distance {after:.6g} compared with {before:.6g} before refinement."
        else:
            lo, _, hi = runs[0]["quantiles"]
            count = sum(not lo <= r["mean"] <= hi for r in valid)
            finding = f"{count} of {len(valid)} completed follow-up means fell outside the initial range."
    if len(extra) > len(valid):
        finding += f" Failed checks: {len(extra)-len(valid)}."
    pending = None
    if len(extra) == budget and (not extra or "error" not in extra[-1]):
        if spec:
            decision = next_search(spec, runs, memory)
            pending = decision[1] if decision else None
        else:
            planner = follow_surface if plan["kind"] == "surface" else follow_numeric
            pending = (planner(plan, runs, memory) or {}).get("why")
    report["adaptive"] = dict(budget=budget, used=len(extra), stop=stop, finding=finding.strip(),
                              openQuestion=pending)


def run(data, index):
    budget = data.get("budget", 0) if isinstance(data, dict) else None
    if type(budget) is not int or not 0 <= budget <= 6:
        raise ValueError("Choose a follow-up budget from 0 to 6.")
    question = data["question"]
    if not isinstance(question, str) or not 1 <= len(question.strip()) <= 1000:
        raise ValueError("Enter a question of up to 1,000 characters.")
    spec = data.get("spec")
    if spec is not None:
        if not isinstance(spec, dict) or spec.get("lab") not in ("network", "water", "acoustic"):
            raise ValueError("Unsupported campaign settings.")
        first = questions.run(spec)
        report = threshold(spec, first)
        lab = spec["lab"]
    else:
        first = freeform.build(question)
        if "reason" in first:
            return first
        report = model_checks(first)
        lab = "shape" if first["plan"]["kind"] == "surface" else None
    memory = recall(data.get("history"), spec, first.get("plan"))
    adapt(first, report, budget, memory)
    memory.pop("probes")
    report["memory"] = memory
    report.update(question=question, created=datetime.now(timezone.utc).isoformat(),
                  literature=literature(index, question, lab),
                  limits="Exploratory simulation only. No independent validation, physical measurements or originality determination.")
    return dict(first, campaign=report)
