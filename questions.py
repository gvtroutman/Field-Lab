"""Fresh, bounded experiments. No database reads, leases or leaderboard writes."""
import math
import secrets
from itertools import islice

import numpy as np

import modules
import research
import sensitivity
import voxel_lab
from conjectures import measure
from experiments import EXPERIMENTS

METRICS = {
    'thermal': ('score', 'flux'), 'water': ('percent', 'collected'),
    'network': ('connected', 'length', 'score'), 'lattice': ('score', 'length'),
    'acoustic': ('percent',), 'emergence': ('score',),
    'shape': ('handles', 'distance', 'score'), 'color': ('score',),
    'conjecture': ('gaps', 'volume', 'area', 'footprint'),
}
SETTINGS = {k: v[2] for k, v in sensitivity.PANELS.items()}
SETTINGS.update(color=(.25, .5, .75, 1), shape=(1, 2), conjecture=(12, 24, 48))


def designs(lab, setting, rng, rank):
    param = sensitivity.PANELS[lab][0]
    parent = None
    best = -math.inf
    for i in range(128):
        design = None
        if parent is not None and i % 4 and lab in research.BOUNDS:
            lo, hi = map(np.array, research.BOUNDS[lab])
            design = parent.copy()
            indices = rng.choice(len(lo), max(1, len(lo)//12), replace=False)
            design[indices] = rng.integers(lo[indices], hi[indices]+1)
            if lab == 'network' and not 2 <= design.sum() <= 8:
                design = None
        result = EXPERIMENTS[lab](rng, int(rng.integers(2**18)), design, **{param: setting})
        if result is None:
            continue
        score, params, view = result
        values = dict(score=float(score), percent=float(score)*100, **params)
        if lab == 'network':
            values['connected'] = params['connected']*100
        row = dict(params=params, view=view)
        if rank(values) > best and lab in research.BOUNDS:
            best = rank(values)
            parent = research.genome(lab, row)
        yield values, dict(params=params, design=research.genome(lab, row).tolist())


def samples(lab, setting, seed, rank):
    rng = np.random.default_rng(seed)
    if lab in sensitivity.PANELS:
        yield from designs(lab, setting, rng, rank)
    elif lab == 'shape':
        for i in range(setting):
            _, rows = modules.shapes((seed+i) % 10**9)
            for r in rows:
                yield r, {k: r[k] for k in ('seed','index','family','passed','nearest')}
    elif lab == 'conjecture':
        batch = seed*37 + setting-11
        for cells in islice(voxel_lab.samples(batch), 256):
            values = measure(cells)
            yield values, dict(cells=cells)
    elif lab == 'color':
        rgb, cones, x, y, c, _ = modules.palette(33)
        a, b = rng.integers(len(c), size=(2, 4096))
        u, v = modules.xy(*(z[b]*((1-setting)+setting*.5/(.25+z[a])) for z in cones))
        scores = ((u*x[b]+v*y[b])/np.maximum(1e-15,c[b])-c[b])*np.sqrt(c[b])
        for i in np.flatnonzero(c[b] >= .12):
            yield dict(score=float(scores[i])), dict(first=rgb[a[i]].tolist(), second=rgb[b[i]].tolist())


def validate(spec):
    if not isinstance(spec, dict):
        raise ValueError('Invalid experiment')
    lab, metric, op, target, setting = (spec[k] for k in ('lab','metric','op','target','setting'))
    if (metric not in METRICS[lab] or op not in ('ge','le','eq')
            or type(target) not in (int,float) or not math.isfinite(target)
            or type(setting) not in (int,float,type(None)) or setting not in SETTINGS[lab]):
        raise ValueError('Check the measurement, target and simulation condition.')
    return lab, metric, op, target, setting


def run(spec, *, seed=None):
    lab, metric, op, target, setting = validate(spec)
    if seed is None:
        seed = secrets.randbelow(10**9)

    def rank(row):
        v = row[metric]
        return v if op == 'ge' else -v if op == 'le' else -abs(v-target)

    count = hits = 0
    best = None
    for values, example in samples(lab, setting, seed, rank):
        v = float(values[metric])
        if not math.isfinite(v):
            continue
        hits += int(v >= target if op == 'ge' else v <= target if op == 'le' else v == target)
        count += 1
        if best is None or rank(values) > rank(best):
            best, evidence = values, example
    if best is None:
        raise ValueError('No valid candidates in this batch. Run again for a new sample.')
    return dict(seed=seed, count=count, hits=hits, best=float(best[metric]), example=evidence)
