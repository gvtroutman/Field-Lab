"""Fixed, replayable protocols for the first three comparative studies."""
from itertools import combinations
import json
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent


def water(data):
    def capture(layout, rain):
        flow = [0.0]*13
        for y in range(10):
            following = [0.0]*13
            for x,value in enumerate(flow):
                turn = layout[13*y+x]
                following[min(12,max(0,x+turn))] += min(20,value+rain[x])*(.97 if turn else .99)
            flow = following
        return round(100*sum(flow[5:8])/(10*sum(rain)),4)

    training = [[v]*13 for v in (.5,1,2)]
    inward = [1]*6+[0]+[-1]*6
    choices = []
    for rows in combinations(range(10),4):
        layout = [v for y in range(10) for v in (inward if y in rows else [0]*13)]
        choices.append((min(capture(layout,r) for r in training),rows,layout))
    score,rows,best = max(choices,key=lambda c:c[0])
    tests = training+[[2]*6+[1]+[0]*6,[0]*6+[1]+[2]*6]
    return dict(candidates=len(choices),inward_rows_from_top=[i+1 for i in rows],
                tied_at_four_decimals=sum(c[0]==score for c in choices),
                conditions=["half","nominal","double","left","right"],
                capture_pct={name:[capture(layout,r) for r in tests] for name,layout in
                             (("straight",[0]*130),("original",data["design"]),("selected",best))})


def sky(data):
    result = {}
    for sector in ("1","4"):
        result[sector] = {}
        for group in ("predicted","control"):
            depths = [row["depth_tenths_ppm"] for row in data[sector][group]]
            raw = [row["sap_tenths_ppm"] for row in data[sector][group]]
            result[sector][group] = dict(events=len(depths),positive=sum(x>0 for x in depths),
                sap_median_ppm=median(raw)/10,sap_range_ppm=[min(raw)/10,max(raw)/10],
                median_ppm=median(depths)/10,range_ppm=[min(depths)/10,max(depths)/10])
    return result


def cooling(data):
    import numpy as np
    from experiments import thermal
    layouts = [np.array([int(i in ribs) for i in range(12)]) for ribs in combinations(range(12),6)]
    result = {}
    for h in (.04,.08,.16,.24,.40):
        def score(layout):
            return thermal(None,0,layout,conductance=h)[0]
        flat = score(np.array(data["flat"]))
        frozen = score(np.array(data["finned"]))
        scores = [round(score(layout),12) for layout in layouts]
        # Isolated ribs have three exposed faces and one connection to the base.
        analytical = (6*h+6*3*h/(1+3*h))/18
        if abs(frozen-analytical)>1e-10 or abs(flat-h)>1e-10:
            raise ValueError("Thermal balance check failed.")
        result[str(h)] = dict(flat=round(flat,8),finned=round(frozen,8),
            gain_pct=round(100*(frozen/flat-1),3),best=round(max(scores),8),
            ties=scores.count(max(scores)),layouts=len(scores))
    return result


SPECS = {
    "catchment": (water, "Can four inward routing rows improve worst-case simulated capture?",
        "The selected layout beats straight channels at each training inflow.",
        "Maximize minimum capture over three uniform rain rates, then test two uneven patterns.",
        "Fixed capacity 20. Four rows constrain turns, a proxy for complexity. Material use is unmeasured.",
        "qwxrk lab rain example and routing model"),
    "sector": (sky, "Does the Sector 1 timing predict a dip in TESS Sector 4?",
        "Sector 4 has positive median depth exceeding the quarter-period control.",
        "Compare median event depths and ranges at predicted and shifted times using fixed Sector 1 timing.",
        "Only three eligible events in the follow-up. Selection and correlated noise limit inference.",
        "NASA TESS via MAST, TIC 261136679, Sectors 1 and 4. URLs and FITS hashes in inputs."),
    "ribs": (cooling, "Do six fixed ribs improve heat transfer per nominal volume?",
        "The frozen finned design scores above flat across all five conductance settings.",
        "Compare the R1 pair against all 924 six-rib placements and an isolated-rib heat balance.",
        "Dimensionless model only. Physical measurements pending. No calibrated device performance claim.",
        "qwxrk lab thermal pilot R1, thermal_lab/design.json and experiments.py"),
}


def inputs(name):
    if name == "sector":
        return json.loads((ROOT/"examples/tess-events.json").read_bytes())
    if name == "catchment":
        return dict(design=json.loads((ROOT/"examples/rain.qwxrk").read_bytes())["inputs"]["design"])
    parts = json.loads((ROOT/"thermal_lab/design.json").read_bytes())["parts"]
    return {k:v["heights"] for k,v in parts.items()}


def register(registry, plugin):
    for name,(fn,question,hypothesis,method,notes,sources) in SPECS.items():
        def run(data, name=name, fn=fn):
            if json.dumps(data,sort_keys=True) != json.dumps(inputs(name),sort_keys=True):
                raise ValueError("This protocol requires the original bundled inputs.")
            return fn(data)
        registry.register(plugin(name+"@1",method,"Core lab with the frozen study inputs.",
            dict(question=question,hypothesis=hypothesis,notes=notes,sources=sources,
                 credit="qwxrk lab",inputs=inputs(name)),run))
