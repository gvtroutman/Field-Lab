"""One bounded decision at a time, using only recorded, built-in studies."""
from fractions import Fraction
from math import isclose
import cycle_review
from qwxrk import require


def checked(p, result):
    """Recalculate using scalar flow or exact ratios of the supplied measurements."""
    inputs = p["inputs"]
    if p["plugin"] == "rain@1":
        flow = [0.] * 13
        for y in range(10):
            dest = [0.] * 13
            for x, amount in enumerate(flow):
                turn = inputs["design"][13*y+x]
                dest[max(0,min(12,x+turn))] += min(amount+1,inputs["capacity"])*(.97 if turn else .99)
            flow = dest
        return result == dict(capture_basis_points=int(sum(flow[5:8])/130*10000+.5),rain_units=130)
    changes = [Fraction(b)-Fraction(a) for _,_,a,b in inputs["pairs"]]
    mean = float(sum(changes)/len(changes))
    return (isclose(mean,result["mean_change"],rel_tol=1e-12,abs_tol=1e-12)
            and (mean>0)-(mean<0) == (result["mean_change"]>0)-(result["mean_change"]<0)
            and result["pairs"] == len(changes) and result["unit"] == inputs["unit"]
            and result["higher"] == sum(v>0 for v in changes)
            and result["lower"] == sum(v<0 for v in changes)
            and result["tied"] == changes.count(0))


def propose(base, state):
    trials = state["trials"]
    if not trials:
        return None, "Replay the recorded baseline and cross-check its arithmetic."
    if base["plugin"] == "rain@1":
        target = state["target"]
        low = max([4]+[x for x,y in trials if y < target])
        high = min([51]+[x for x,y in trials if y >= target])
        if high <= low:
            return None, "Stop. Capture decreased as capacity increased. Investigate the model."
        if high == low+1:
            if high == 51:
                return None, "No capacity from 5 to 50 reaches the target on this layout."
            return None, f"The minimum modeled capacity meeting the target is {high}."
        value = (low+high)//2
        return value, f"Test capacity {value} to narrow the remaining interval {low+1}–{min(high,50)}."
    mean = trials[0][1]
    if mean == 0:
        return None, "The baseline has no direction to test."
    for site, value in trials[1:]:
        if value == 0 or (mean>0) != (value>0):
            return None, f"Omitting {site} changes the direction or removes the effect. Investigate site dependence."
    influence = {}
    for site,_,a,b in base["inputs"]["pairs"]:
        influence[site] = influence.get(site,0)+(b-a-mean)
    for site in sorted(influence,key=lambda s:(-abs(influence[s]),s)):
        if site not in [x for x,_ in trials[1:]]:
            return site, f"Omit {site}, the remaining site with the largest absolute sum of deviations from the pooled mean."
    return None, "The direction persisted across all single-site exclusions."


def step(books, registry, data):
    key = data.get("book")
    require(isinstance(key,str), "Select a notebook.")
    entries = books.read(key)
    require(data.get("version") == len(entries), "Notebook changed. Resume it before continuing.")
    action = data.get("action")
    note = data.get("rationale", "")
    require(isinstance(note, str) and len(note) <= 600, "Use up to 600 characters for the decision.")
    note = note.strip()
    if action == "start":
        last = next(e for e in reversed(entries) if "project" in e)
        base = last["project"]
        require(last["kind"] in ("match","computed") and base["plugin"] in ("rain@1","paired@1"),
                "Start from a successful rain or paired study.")
        budget = data.get("budget")
        require(type(budget) is int and 2 <= budget <= 12, "Choose 2–12 total runs.")
        target = data.get("target")
        rain = base["plugin"] == "rain@1"
        if rain:
            require(type(target) is int and 1 <= target <= 10000, "Choose a capture target from 0.01 to 100%.")
        else:
            require(len({r[0] for r in base["inputs"]["pairs"]}) >= 2, "At least two sites are needed.")
        require(base["revision"]+budget-1 <= 999999, "Not enough project revisions left.")
        state = dict(budget=budget, target=target if rain else None, trials=[], done=False,
                     goal=(f"Find the lowest capacity capturing at least {target/100:g}% in this fixed model."
                           if rain else "Does the direction of mean B minus A survive every single-site exclusion?"))
        key = "new"
        version = 0
    else:
        records = [e for e in entries if "cycle" in e or "project" in e]
        state = records[-1].get("cycle")
        require(action in ("next","stop") and state and not state["done"], "No pending proposal.")
        base = entries[0]["project"]
        version = len(entries)
    trials = state["trials"]
    choice, reason = propose(base,state)
    rain = base["plugin"] == "rain@1"
    text = [state["goal"]]
    info = {}
    pause = False
    if action == "next":
        require(choice is not None and state["used"] < state["budget"], "No approved runs remaining.")
        current = cycle_review.memory(books.path.parent, key, cycle_review.candidate(base, choice))
        previous = state.get("decision", {}).get("prior")
        pause = bool(current["warning"] and current != previous)
        if not pause and (current["warning"] or state.get("decision", {}).get("review")):
            require(data.get("automatic") is not True and note,
                    "Review the earlier runs and explain why to retry, or stop the cycle.")
    if pause:
        outcome = reason
    elif action == "stop":
        state["done"] = True
        outcome = "Stopped by researcher before the next experiment."
    else:
        p = base
        if trials:
            parent = next(e["receipt"]["project"] for e in reversed(records) if "project" in e)
            p = dict(cycle_review.candidate(base, choice), revision=base["revision"]+len(trials),
                     parent=parent,question=state["goal"],
                     hypothesis=(f"Capture at capacity {choice} meets the target." if rain else
                                 f"The direction persists without {choice}."),
                     notes=reason)
            del p["expected"]
        info = books.run(key,registry,p)
        key = info["book"]
        version += 1
        text.append(reason)
        if info.get("error") or info["status"] == "mismatch" or not checked(p,info["result"]):
            state["done"] = True
            # The stored run may still read "computed". Flag it for later cycles.
            state["rejected"] = info.get("receipt", {}).get("project")
            outcome = "Verification failed. Inspect the run before drawing conclusions."
        else:
            r = info["result"]
            if rain:
                x,y = p["inputs"]["capacity"],r["capture_basis_points"]
                label = f"Capacity {x} → {y/100:.2f}% captured"
            else:
                x,y = choice,r["mean_change"]
                label = ("All sites" if x is None else f"Without {x}")+f" → {y:.6g} {p['inputs']['unit']}"
            trials.append([x,y])
            text.append(label+" · Arithmetic cross-check passed.")
            next_choice,outcome = propose(base,state)
            if next_choice is None:
                state["done"] = True
            elif len(trials) >= state["budget"]:
                state["done"] = True
                outcome = "Budget exhausted. The question remains open. Suggested follow-up — "+outcome
    state["message"] = outcome
    state["used"] = state.get("used",0)+int(action != "stop" and not pause)
    state["approval"] = "paused" if pause else "automatic" if action != "stop" and data.get("automatic") is True else "manual"
    choice = None if state["done"] else propose(base, state)[0]
    prior = cycle_review.memory(books.path.parent, key, cycle_review.candidate(base, choice)) if choice is not None else None
    state["decision"] = cycle_review.audit(state, base, "pause" if pause else action, note,
                                           choice, prior, info.get("receipt", {}).get("project"))
    if note:
        text.append("Researcher rationale — "+note)
    text.extend(f"{label} — {value}" for label,value in state["decision"]["explanation"])
    text.append(f"Runs used — {state['used']} of {state['budget']} · Approval mode — {state['approval']}")
    text.append(("Decision — " if state["done"] else "Proposal — ")+outcome)
    if state["done"]:
        if rain:
            text.append("Checked capture by capacity\n"+"\n".join(
                f"{x} units — {y/100:.2f}%" for x,y in sorted(trials)))
            text.append("Search assumes nondecreasing capture on a fixed layout. "
                        "A scalar flow calculation checks the rounded simulation result.")
        else:
            text.append("Checked mean changes\n"+"\n".join(
                ("All sites" if x is None else f"Without {x}")+f" — {y:.6g} {base['inputs']['unit']}"
                for x,y in trials))
            text.append("Each exclusion starts from the full dataset. An exact-ratio calculation "
                        "checks the mean and sign. Pair weighting may favor larger sites.")
        text.append("This checks a model or existing observations. Independent field data are still needed.")
    books.append(key,dict(kind="Cycle report" if state["done"] else "Cycle proposal",
                          text="\n".join(text),cycle=state))
    return dict(book=key,version=version+1,cycle=state)
