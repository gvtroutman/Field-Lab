"""Bounded checks shared by the three public experiments."""
from itertools import combinations
import json
from pathlib import Path
from statistics import median


def rain(inputs):
    import numpy as np
    from experiments import water
    design = inputs.get("design")
    capacity = inputs.get("capacity")
    if (set(inputs) != {"capacity", "design"} or type(capacity) is not int or not 5 <= capacity <= 50
            or type(design) is not list or len(design) != 130
            or not all(type(x) is int and x in (-1, 0, 1) for x in design)):
        raise ValueError("Supply capacity 5-50 and 130 directions (-1, 0 or 1).")
    score, _, _ = water(None, 0, np.array(design), capacity=capacity)
    return {"capture_basis_points": int(score*10000+.5), "rain_units": 130}


def grid(inputs):
    points = inputs.get("points")
    if (set(inputs) != {"points"} or not isinstance(points, list) or len(points)>36
            or not all(type(p) is list and len(p)==2 and all(type(x) is int and 0<=x<6 for x in p)
                       for p in points) or len(set(map(tuple, points))) != len(points)):
        raise ValueError("Supply distinct [x,y] pairs with integer coordinates 0-5.")
    count = sum((b[0]-a[0])*(c[1]-a[1]) == (b[1]-a[1])*(c[0]-a[0])
                for a,b,c in combinations(points, 3))
    return dict(points=len(points), triples=count, solved=len(points)==12 and count==0)


def transit(inputs):
    points, width = inputs.get("points"), inputs.get("minutes")
    if (set(inputs) != {"points","minutes"} or type(width) is not int or not 20<=width<=110
            or type(points) is not list or not 2<=len(points)<=1000
            or not all(type(p) is list and len(p)==2 and all(type(x) is int and abs(x)<=10**8 for x in p)
                       for p in points)):
        raise ValueError("Supply integer bins and a half-window of 20-110 minutes.")
    inside = [v for t,v in points if abs(t)*60<=width*1000]
    outside = [v for t,v in points if abs(t)>=2000]
    if not inside or not outside:
        raise ValueError("Need bins inside and outside the event.")
    return dict(depth_hundredths_ppm=int(10*(median(outside)-median(inside))),
                inside_bins=len(inside), baseline_bins=len(outside))


def register(registry, plugin):
    for name, fn in (("rain",rain), ("grid",grid), ("transit",transit)):
        p = json.loads((Path(__file__).parent/"examples"/(name+".qwxrk")).read_bytes())
        if p["plugin"] != name+"@1":
            raise ValueError("Unexpected example plugin")
        registry.register(plugin(p["plugin"], p["method"], p["requirements"],
                                 {k:p[k] for k in ("question","hypothesis","sources","credit","notes","inputs")},fn))
