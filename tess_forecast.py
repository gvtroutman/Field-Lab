"""Replay the frozen TIC 261136679 Sector 8 event table without a FITS stack."""
from itertools import product
import json
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent


def difference(rows):
    return (median(x for x,y in rows)-median(y for x,y in rows))/10


def matched(rows):
    if len(rows) < 2:
        return None
    draws = sorted(difference(sample) for sample in product(rows,repeat=len(rows)))
    def quantile(p):
        k = p*(len(draws)-1)
        i = int(k)
        return round(draws[i]+(draws[i+1]-draws[i])*(k-i), 6)
    return dict(n=len(rows),difference=difference(rows),resamples=len(draws),
                percentiles=[quantile(.025),quantile(.975)],
                omissions=[difference(rows[:i]+rows[i+1:]) for i in range(len(rows))])


def summarize(data):
    def group(phase,width=100,field="corrected"):
        return {r["cycle"]:r[field] for r in data["events"] if r["phase"]==phase and
                r["width"]==width and r[field] is not None}

    def compare(width=100,field="corrected"):
        a,b = group(0,width,field),group(4,width,field)
        result=dict(counts=[len(a),len(b)])
        if a and b:
            x,y = median(a.values()),median(b.values())
            result.update(predicted=x/10,control=y/10,difference=(x-y)/10)
        return result
    primary=compare()
    outcome="insufficient coverage"
    if min(primary["counts"])>=3:
        outcome="pass" if min(primary["predicted"],primary["difference"])>0 else "fail"
    a,b=group(0),group(4)
    cycles=sorted(a.keys() & b.keys())
    phases=[dict(step=k,n=len(g),median=median(g.values())/10 if g else None)
            for k in range(16) for g in [group(k)]]
    return dict(outcome=outcome,primary=primary,raw=compare(field="raw"),
                narrow=compare(80),wide=compare(120),phases=phases,cycles=cycles,
                matched=matched([(a[k],b[k]) for k in cycles]))


def register(registry,plugin):
    data=json.loads((ROOT/"examples/forecast-events.json").read_bytes())
    def replay(inputs):
        if json.dumps(inputs,sort_keys=True)!=json.dumps(data,sort_keys=True):
            raise ValueError("This forecast requires the original archived measurements.")
        return summarize(data)
    registry.register(plugin("forecast@1","Compare Sector 8 median depths on the Sector 1 schedule and a quarter cycle later.",
        "Frozen TESS event table. Flux depths in tenths of a part per million.",
        dict(question="Does the Sector 1 schedule recover dimming in Sector 8?",
             hypothesis="Predicted median depth is positive and exceeds the shifted control, with at least three events per group.",
             credit="qwxrk lab",sources="NASA TESS via MAST. TIC 261136679. FITS hashes and links in inputs.",
             notes="Known target. The phase scan and bootstrap are descriptive. Timing alone cannot identify a planet.",
             inputs=data),replay))
