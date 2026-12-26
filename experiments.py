"""Small deterministic screening experiments. Higher scores rank first."""
import numpy as np
from functools import partial
from itertools import combinations

BATCH = 32
LIMIT = 4608
CLIMBS = 16      # Hill-climbing jobs that follow the broad search
TRIES = 4096     # Designs tested by each climbing job


def thermal(rng, _, design=None, test=False, *, conductance=None):
    # Unit base temperature, zero ambient, unit conductance per shared face.
    h = conductance if conductance is not None else (.04 if test else .08)
    heights = rng.integers(0, 10, 12) if design is None else design
    cells = [(x, y) for x, h in enumerate(heights) for y in range(1, h+1)]
    index = {p: i for i, p in enumerate(cells)}
    a = np.zeros((len(cells), len(cells)))
    b = np.zeros(len(cells))
    for i, (x, y) in enumerate(cells):
        for p in ((x-1,y), (x+1,y), (x,y-1), (x,y+1)):
            if p in index:
                a[i,index[p]] = -1
                a[i,i] += 1
            elif p[1] == 0:
                b[i] = 1
                a[i,i] += 1
            else:
                a[i,i] += h
    t = np.linalg.solve(a,b)
    flux = b @ (1-t) + h*np.sum(heights == 0)
    grid = np.zeros((10,12))
    grid[-1] = 1
    for (x,y), value in zip(cells,t):
        grid[-1-y,x] = value
    return flux/(12+len(cells)), dict(heights=heights.tolist(), flux=round(float(flux),5)), grid


def water(rng, _, design=None, test=False, *, capacity=None):
    # Uniform rainfall. Each row routes one step downhill with limited capacity.
    if capacity is None: capacity = 20 if test else 35
    width = 13
    arrows = rng.integers(-1,2,(10,width)) if design is None else design.reshape(10,width)
    x = np.arange(width)
    flow = np.zeros(width)
    for row in arrows:
        flow = np.bincount((x+row).clip(0,width-1),
                           weights=np.minimum(flow+1,capacity)*np.where(row, .97, .99),
                           minlength=width)
    collected = flow[5:8].sum()
    return collected/arrows.size, dict(collected=round(float(collected),3), rain=arrows.size), arrows


def lattice(rng, _, design=None, test=False, *, load_site=None):
    # Pin-jointed planar truss with a fixed bottom row and two unit load cases.
    points = np.array([(x,y) for y in range(4) for x in range(4)])
    k = np.zeros((32,32))
    edges = []
    length = 0
    diagonals = iter(design) if design is not None else None
    for i,j in combinations(range(16),2):
        d = points[i]-points[j]
        size = np.linalg.norm(d)
        if j<4 or size>1.5 or (size>1 and (rng.random()<.45 if diagonals is None else not next(diagonals))):
            continue
        edges.append([i,j])
        length += size
        v = np.r_[d,-d]/size
        ix = [2*i,2*i+1,2*j,2*j+1]
        k[np.ix_(ix,ix)] += np.outer(v,v)/size
    loads = np.zeros((24,2))
    loads[-8:] = np.tile(np.eye(2),(4,1)) / 4
    if test or load_site is not None:
        start = 16 + 2*(3 if load_site is None else load_site)
        loads[-8:] = 0
        loads[start:start+2] = np.eye(2)
    a = k[8:,8:]
    if np.linalg.eigvalsh(a)[0] < 1e-9:
        return None
    compliance = np.diag(loads.T @ np.linalg.solve(a,loads))
    return 1/(length*max(compliance)), dict(length=round(length,3),
        compliance=compliance.round(4).tolist()), edges


def acoustic(rng, _, design=None, test=False, *, resistance=None):
    # Equal-area parallel resonators, normalized impedance and normal incidence.
    f = np.linspace(200,800,61)
    if design is None:
        radius = rng.integers(2,9,4)
        depth = rng.integers(20,101,4)
        neck = rng.integers(3,31,4)
    else:
        radius, depth, neck = design.reshape(3,4)
    porosity = np.pi*radius**2/2500
    wave = 2*np.pi*f[:,None]/343000
    if resistance is None: resistance = .35 if test else .5
    z = resistance + 1j*(wave*(neck+1.7*radius)/porosity - 1/np.tan(wave*depth))
    y = (1/z).mean(axis=1)
    absorption = 1-abs((1-y)/(1+y))**2
    return absorption.mean(), dict(radius=radius.tolist(),depth=depth.tolist(),
        neck=neck.tolist()), absorption


def network(rng, _, design=None, test=False, *, outages=None):
    # Twelve sites on a circle. Evaluate every pair of failed sites.
    n = 12
    edges = [[i,(i+1)%n] for i in range(n)]
    chords = [(i,j) for i,j in combinations(range(n),2) if 1<j-i<n-1]
    picks = rng.choice(len(chords),size=rng.integers(2,9),replace=False) if design is None else np.flatnonzero(design)
    edges.extend(chords[i] for i in picks)
    a = np.zeros((n,n),bool)
    for i,j in edges:
        a[i,j] = a[j,i] = True
    failures = outages if outages is not None else (3 if test else 2)
    cases = list(combinations(range(n), failures))
    reach = np.repeat(a[None],len(cases),axis=0)
    for matrix,pair in zip(reach,cases):
        matrix[list(pair),:] = False
        matrix[:,list(pair)] = False
    for k in range(n):
        reach |= reach[:,:,k,None] & reach[:,None,k,:]
    reach[:,np.arange(n),np.arange(n)] = False
    fraction = reach.sum()/(len(cases)*(n-failures)*(n-failures-1))
    length = sum(2*np.sin(np.pi*abs(i-j)/n) for i,j in edges)
    return fraction-.01*length, dict(connected=round(float(fraction),5),
        length=round(float(length),3)), edges


def emergence(rng, number, design=None, test=False, *, grid_seed=None):
    # Permute all 18-bit outer-totalistic rules, starting from the same three grids.
    rule = (number*104729+7919) % 2**18
    bits = (rule >> np.arange(18)) & 1 if design is None else design
    if grid_seed is None: grid_seed = 913 if test else 42
    grid = (np.random.default_rng(grid_seed).random((3,20,20)) < .3).astype(int)
    scores = []
    for step in range(48):
        rows = grid + np.roll(grid,1,1) + np.roll(grid,-1,1)
        neighbors = rows + np.roll(rows,1,2) + np.roll(rows,-1,2) - grid
        nxt = bits[neighbors+9*grid]
        if step >= 32:
            change = (nxt != grid).mean((1,2))
            boundary = sum((nxt != np.roll(nxt,1,i)).mean((1,2)) for i in (1,2))/2
            scores.append(np.exp(-40*((change-.18)**2+(boundary-.28)**2)))
        grid = nxt
    return np.mean(scores), dict(birth=np.flatnonzero(bits[:9]).tolist(),
        survival=np.flatnonzero(bits[9:]).tolist()), grid[0]


EXPERIMENTS = {fn.__name__:fn for fn in (thermal,water,lattice,acoustic,network,emergence)}


def run(name, job, *, samples=None):
    seed = 320000000 + job
    rng = np.random.default_rng(seed)
    rows = []
    for index in range(BATCH):
        result = EXPERIMENTS[name](rng,job*BATCH+index)
        if result is None:
            continue
        score, params, view = result
        if samples is not None and name=='emergence':
            from learning import rule_features
            samples.append([*rule_features(job*BATCH+index).tolist(),float(score)])
        rows.append(dict(seed=seed,index=index,score=float(score),params=params,
                         view=np.asarray(view).round(4).tolist()))
    return BATCH, sorted(rows,key=lambda r:-r['score'])[:3]


MODULES = {name:(partial(run,name), 2**18//BATCH if name=='emergence' else LIMIT+CLIMBS)
           for name in EXPERIMENTS}
