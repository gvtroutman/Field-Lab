"""Bounded open-problem searches. Scores are integers, larger is better."""
from collections import Counter
from itertools import combinations, product
from math import gcd, exp
from random import Random

import numpy as np
from scipy.optimize import linprog

import relations
from conjectures import neighbors

NAMES = ('cavities', 'no3', 'heilbronn')
GRID = 75
SCALE = 100_000_000
TRIPLES = np.array(list(combinations(range(20), 3))).T


def isolated_holes(cells):
    return {q for p in cells for q in neighbors(p)
            if q not in cells and all(v in cells for v in neighbors(q))}


def prune_bridges(cells, holes, rng):
    """Protect all six walls per void and drop redundant connectors."""
    walls = {p for q in holes for p in neighbors(q)}
    if not walls <= cells or holes & cells:
        raise ValueError('Invalid cavity walls')
    # A bridge touches only wall cells because all voids share one parity.
    # Contract each bridge to the set of walls it joins.
    links = {p: set(neighbors(p)) & walls for p in sorted(cells - walls)}
    for p in rng.sample(list(links), len(links)):
        group = links.pop(p)
        reached = {min(walls)}
        pending = list(links.values())
        while pending:
            remaining = []
            for edge in pending:
                if reached.isdisjoint(edge):
                    remaining.append(edge)
                else:
                    reached.update(edge)
            if len(remaining) == len(pending):
                break
            pending = remaining
        if reached != walls:
            links[p] = group
    return walls.union(links)


def connect_walls(holes, rng):
    walls = {q for p in holes for q in neighbors(p)}
    components = {p: {p} for p in walls}
    options = {q for p in walls for q in neighbors(p)} - holes
    adjacent = {q: walls.intersection(neighbors(q)) for q in sorted(options)}
    cells = set(walls)
    while len(components[min(walls)]) < len(walls):
        def gain(q):
            return len({id(components[p]) for p in adjacent[q]})
        # Edges internal to a component cannot become useful after a merge.
        choices = [(gain(q), q) for q in adjacent]
        adjacent = {q: adjacent[q] for g,q in choices if g > 1}
        if not adjacent:
            return None
        q = max((g+rng.random()*1.6, q) for g,q in choices if g > 1)[1]
        cells.add(q)
        joined = set().union(*(components[p] for p in adjacent.pop(q)))
        for p in joined:
            components[p] = joined
    return prune_bridges(cells, holes, rng)


def cavity_search(rng, parent=None):
    # Alternate independent starts with local changes around the best layout.
    seed = isolated_holes(set(map(tuple, parent))) if parent else set()
    if len(seed) != 13 or len({sum(p)%2 for p in seed}) != 1:
        seed = set()
    best = None
    for trial in range(64):
        if seed and trial % 2:
            holes = seed.copy()
        elif trial % 4 == 2:
            holes = {p for p in product(range(1, 4), repeat=3) if sum(p)%2 == 0}
        else:
            holes = {p for p in product(range(1, 4), repeat=3) if sum(p)%2}
            holes.remove(rng.choice(sorted(neighbors((2, 2, 2)))))
        for _ in range(rng.randrange(5) if trial else 0):
            old = rng.choice(sorted(holes))
            holes.remove(old)
            walls = Counter(q for p in holes for q in neighbors(p))
            # Prefer sites sharing several existing walls, with exploration.
            candidates = {q for p in walls for q in neighbors(p)} - holes - {old}
            new = max(sorted(candidates), key=lambda p:
                      sum(v in walls for v in neighbors(p)) + rng.random()*2.5)
            holes.add(new)
        cells = connect_walls(holes, rng)
        if cells and (best is None or len(cells) < len(best)):
            best = cells
    return 64, sorted(relations.normalize(best))


def direction(x, y):
    d = gcd(x, y) or 1
    if x < 0 or (x == 0 and y < 0):
        d = -d
    return (x // d, y // d)


SLOPE = [[direction(x, y) for y in range(-GRID, GRID)] for x in range(-GRID, GRID)]


def through(p, others):
    x, y = p
    counts = Counter(SLOPE[a-x+GRID][b-y+GRID] for a, b in others)
    return sum(c*(c-1)//2 for c in counts.values() if c > 1)


def conflicts(points):
    return sum(through(p, points[i+1:]) for i, p in enumerate(points))


def grid_search(rng, parent):
    if parent:
        pts = list(map(tuple, parent))
    else:
        ys = list(range(GRID))
        rng.shuffle(ys)
        shift = rng.randrange(1, GRID)
        pts = [(x, ys[(x+s) % GRID]) for x in range(GRID) for s in (0, shift)]
    score = low = conflicts(pts)
    best = pts.copy()
    count = 1
    for step in range(5000):
        if not low:
            break
        i, j = rng.sample(range(len(pts)), 2)
        (x, a), (y, b) = pts[i], pts[j]
        if x == y or a == b or (x, b) in pts or (y, a) in pts:
            continue
        rest = pts.copy()
        rest.remove((x, a))
        rest.remove((y, b))
        # Include triples through both swapped points just once.
        delta = (through((x, b), rest+[(y, a)]) + through((y, a), rest)
                 - through((x, a), rest+[(y, b)]) - through((y, b), rest))
        count += 1
        temperature = .06 + (1.35 if not parent else .5)*(1-step/5000)**2
        if delta <= 0 or rng.random() < exp(-delta/temperature):
            pts[i], pts[j] = (x, b), (y, a)
            score += delta
            if score < low:
                low, best = score, pts.copy()
    return count, best


def triangle_search(rng, parent):
    # Sequential linear programming with a shrinking trust region. Re-score
    # rounded coordinates exactly before accepting any proposed move.
    x = np.array(parent, dtype=np.int64) if parent else np.array(
        [[rng.randrange(SCALE+1) for _ in range(2)] for _ in range(20)])
    i, j, k = TRIPLES
    def areas(p):
        u, v = p[j]-p[i], p[k]-p[i]
        return u[:, 0]*v[:, 1] - u[:, 1]*v[:, 0]
    radius = .04
    count = 1
    for _ in range(60):
        signed = areas(x)
        p = x / SCALE
        constraints = np.zeros((len(i), 41))
        rows = np.arange(len(i))
        for a, b, c in ((i,j,k), (j,k,i), (k,i,j)):
            constraints[rows, 2*a] = p[c,1]-p[b,1]
            constraints[rows, 2*a+1] = p[b,0]-p[c,0]
        constraints *= np.where(signed >= 0, 1, -1)[:, None]
        constraints[:, -1] = 1
        bounds = [(max(-radius, -v), min(radius, 1-v)) for v in p.flat]
        result = linprog([0]*40+[-1], constraints, abs(signed)/SCALE**2,
                         bounds=bounds+[(0, None)], method='highs')
        if not result.success:
            break
        candidate = np.rint((p+result.x[:-1].reshape(20,2))*SCALE).astype(np.int64).clip(0,SCALE)
        count += 1
        if abs(areas(candidate)).min() > abs(signed).min():
            x = candidate
            radius = min(.05, radius*1.3)
        else:
            radius *= .5
        if radius < 1e-8:
            break
    return count, x.tolist()


def check(name, coords):
    dim, limit = (3, 150) if name == 'cavities' else (2, GRID-1 if name == 'no3' else SCALE)
    if not 1 <= len(coords) <= 150 or any(
            len(p) != dim or any(type(v) is not int or not 0 <= v <= limit for v in p)
            for p in coords):
        raise ValueError('Invalid coordinates')
    pts = list(map(tuple, coords))
    if len(set(pts)) != len(pts):
        raise ValueError('Duplicate points')
    if name == 'cavities':
        stats = relations.metrics(pts)
        relations.verify(pts, stats)
        if stats['H'] < 13:
            raise ValueError('Too few cavities')
        return dict(score=-len(pts), cubes=len(pts), holes=stats['H'])
    if len(pts) != (2*GRID if name == 'no3' else 20):
        raise ValueError('Wrong point count')
    areas = (abs((b-x)*(f-y)-(c-y)*(e-x))
             for (x,y),(b,c),(e,f) in combinations(pts,3))
    if name == 'no3':
        bad = sum(a == 0 for a in areas)
        return dict(score=-bad, conflicts=bad, grid=GRID)
    area = min(areas)
    return dict(score=area, denominator=2*SCALE**2, scale=SCALE)


def run(job):
    name, batch = job['name'], job['id']
    rng = Random(batch)
    parent = job.get('parent')
    if name == 'cavities':
        count, pts = cavity_search(rng, parent)
    elif name == 'no3':
        count, pts = grid_search(rng, parent)
    else:
        count, pts = triangle_search(rng, parent)
    return count, dict(batch=batch, coords=pts, **check(name, pts))
