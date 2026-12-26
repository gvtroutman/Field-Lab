"""Fixed Sector 11 rank test. No refitting or FITS dependencies for table replay."""
import json
from pathlib import Path
from statistics import median

from discovery_replay import astronomy

ROOT = Path(__file__).resolve().parent
STUDY = ROOT/"research/validation71"


def summarize(data):
    plan = json.loads((ROOT/"discovery_protocol.json").read_bytes())["astronomy"]
    if (plan["width"], plan["minimum_phases"], plan["minimum_cycles"], plan["max_rank"]) != (100,8,3,2):
        raise ValueError("Decision rule changed")
    rows, decision = astronomy(plan, data["events"])
    paired = [r for r in rows if None not in (r["corrected_predicted"], r["corrected_control"])]
    medians = {k: round(median(r["corrected_"+k] for r in paired), 6) if paired else None
               for k in ("predicted","control")}
    return rows, dict(decision=decision, eligible=sum(r["meets"] is not None for r in rows),
                      paired=len(paired), medians_ppm=medians,
                      difference_ppm=round(medians["predicted"]-medians["control"], 6) if paired else None)


def register(registry, plugin):
    data = json.loads((STUDY/"events.json").read_bytes())
    source = json.loads((STUDY/"source.json").read_bytes())
    frozen = json.dumps(data, sort_keys=True)

    def replay(inputs):
        if json.dumps(inputs, sort_keys=True) != frozen:
            raise ValueError("This holdout requires the complete Sector 11 event table.")
        rows, result = summarize(inputs)
        return dict(result, cycles=rows)

    registry.register(plugin("holdout@1",
        "Rank phase zero in each cycle with at least eight observed phases. Count ties against the prediction.",
        "Frozen Sector 11 windows, depths in tenths of a ppm. Use the Sector 1 schedule without refitting.",
        dict(question="Does the predicted TESS dip rank in the top two across Sector 11?",
             hypothesis="Phase zero ranks first or second in every eligible cycle, with at least three eligible cycles.",
             sources="NASA TESS via MAST. TIC 261136679. "+source["url"]+" SHA-256 "+source["sha256"],
             notes="Known target. A missing prediction is unscored. Raw flux and quarter-cycle controls are descriptive.",
             credit="qwxrk lab contributors", inputs=data), replay))
