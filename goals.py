"""Design to a real goal: a sound panel or a heat sink with physical sizes, then a printable part.

Both use published textbook models, listed beside each function. They predict; only a measurement confirms.
"""
from functools import lru_cache
import numpy as np
import trimesh

# Air near 25 C
RHO, C, MU = 1.184, 346.1, 1.849e-5
NU, ALPHA, K_AIR, G = 1.562e-5, 2.141e-5, .02551, 9.81

PITCH, CAVITY, LID, TILE = 50., 47., 2., 100.      # mm. Four cavities in a 100 mm tile.
BASE = 3.                                            # mm heat sink base
MATERIALS = {'aluminum': ('Aluminum', 200., 2.70), 'copper': ('Copper', 390., 8.96),
             'plastic': ('Printed plastic', .3, 1.25)}


def number(data, key, lo, hi):
    v = float(data[key])
    if not lo <= v <= hi:
        raise ValueError(f'{key} must be between {lo:g} and {hi:g}')
    return v


# Sound panel ---------------------------------------------------------------

def cell_impedance(f, radius, neck, cavity):
    """Normalized impedance of one hole and cavity. Maa (1975) tube losses with end corrections."""
    d = 2 * radius / 1000
    t = neck / 1000
    w = 2 * np.pi * f
    fill = np.pi * radius**2 / PITCH**2
    k = d * np.sqrt(w * RHO / (4 * MU))
    r = 32 * MU * t / (fill * RHO * C * d**2) * (np.sqrt(1 + k**2 / 32) + np.sqrt(2) / 32 * k * d / t)
    x = w * t / (fill * C) * (1 + 1 / np.sqrt(9 + k**2 / 2) + .85 * d / t)
    return r + 1j * (x - (PITCH / CAVITY)**2 / np.tan(w / C * cavity / 1000))


def absorption(f, radii, necks, depth):
    z = [cell_impedance(f, r, n, depth - LID - n) for r, n in zip(radii, necks)]
    y = np.mean([1 / v for v in z], axis=0)
    return 1 - abs((1 - y) / (1 + y))**2


@lru_cache(8)
def panel(low, high, depth):
    f = np.linspace(low, high, 61)
    radii = np.arange(1, 10.1, .25)
    necks = np.arange(2, min(20, depth - LID - 8) + .1, 1)   # Longer necks only add plastic
    r, n = (v.ravel() for v in np.meshgrid(radii, necks, indexing='ij'))
    y = 1 / cell_impedance(f[None], r[:, None], n[:, None], (depth - LID - n)[:, None])
    def score(total):
        return (1 - abs((1 - total) / (1 + total))**2).mean(-1)
    same = int(score(y).argmax())
    # Improve one cavity at a time, testing every size for it, from several starting points.
    rng = np.random.default_rng(5)
    best = (-1, None)
    for start in range(10):
        pick = [same] * 4 if not start else rng.integers(len(r), size=4).tolist()
        value = -1.
        while True:
            for i in range(4):
                rest = sum(y[pick[j]] for j in range(4) if j != i)
                pick[i] = int(score((rest + y) / 4).argmax())
            new = float(score(sum(y[j] for j in pick) / 4))
            if new <= value + 1e-9:
                break
            value = new
        if value > best[0]:
            best = value, sorted(pick, key=lambda j: (n[j], r[j]))
    pick = best[1]
    size = [r[pick].tolist(), n[pick].tolist()]
    wide = np.linspace(max(50, low * .5), min(3000, high * 1.6), 160)
    tight = [v - .1 for v in size[0]]
    peaks = []
    scan = np.linspace(40, 4000, 7921)
    for a, b in zip(*size):
        x = cell_impedance(scan, a, b, depth - LID - b).imag
        cross = np.flatnonzero((x[:-1] < 0) & (x[1:] >= 0))
        peaks.append(round(float(scan[cross[0]])) if len(cross) else None)
    return dict(kind='panel', score=best[0], baseline=float(score(y[same])),
                baselineText=f'four identical cavities ({2 * r[same]:g} mm hole, {n[same]:g} mm long)',
                narrow=float(absorption(f, tight, size[1], depth).mean()),
                holes=[2 * v for v in size[0]], necks=size[1], cavities=[depth - LID - v for v in size[1]],
                peaks=peaks, depth=depth, band=[low, high],
                curve=[[round(float(a), 1), round(float(b), 4)] for a, b in zip(wide, absorption(wide, *size, depth))])


def ring(cx, cy, half, count=64):
    """Points on a square, at even angles so neighboring squares share their edge points."""
    a = np.arange(count) * 2 * np.pi / count
    u = np.c_[np.cos(a), np.sin(a)]
    return np.round(u / abs(u).max(1)[:, None] * half + [cx, cy], 6)


def circle(cx, cy, radius, count=64):
    a = np.arange(count) * 2 * np.pi / count
    return np.c_[np.cos(a), np.sin(a)] * radius + [cx, cy]


def panel_mesh(radii, necks, height):
    """Open-backed tile. Front face, with the holes, lies on z=0 so it prints without supports."""
    tris = []
    def band(a, za, b, zb, flip=False):
        a = np.c_[a, np.full(len(a), za)]
        b = np.c_[b, np.full(len(b), zb)]
        a2, b2 = np.roll(a, -1, 0), np.roll(b, -1, 0)
        t = np.concatenate([np.stack([a, a2, b2], 1), np.stack([a, b2, b], 1)])
        tris.append(t[:, ::-1] if flip else t)
    for (cx, cy), r, n in zip([(-25, -25), (25, -25), (-25, 25), (25, 25)], radii, necks):
        edge, wall, hole = ring(cx, cy, 25), ring(cx, cy, CAVITY / 2), circle(cx, cy, r)
        band(edge, 0, hole, 0, True)
        band(hole, 0, hole, n, True)
        band(hole, n, wall, n, True)
        band(wall, n, wall, height, True)
        band(wall, height, edge, height, True)
        # Outer sides only where this cell touches the outside of the tile.
        a, b = edge, np.roll(edge, -1, 0)
        side = ((abs(a) > 49.999) & (abs(b) > 49.999) & (np.sign(a) == np.sign(b))).any(1)
        a, b = a[side], b[side]
        low = np.zeros(len(a))
        A, B = np.c_[a, low], np.c_[b, low]
        A2, B2 = A + [0, 0, height], B + [0, 0, height]
        tris.append(np.concatenate([np.stack([A, B, B2], 1), np.stack([A, B2, A2], 1)]))
    t = np.concatenate(tris)
    return solid(t)


def solid(triangles):
    v, inverse = np.unique(np.round(triangles.reshape(-1, 3), 5), axis=0, return_inverse=True)
    m = trimesh.Trimesh(v, inverse.reshape(-1, 3), process=False)
    m.update_faces(m.nondegenerate_faces())
    m.fix_normals()
    if not m.is_volume:
        raise ValueError('The part is not a closed solid')
    return m


# Heat sink -----------------------------------------------------------------

def fins(width, length, height, dT, k, n, t):
    """Vertical plate fins in still air. Bar-Cohen and Rohsenow (1984) channel flow with fin efficiency."""
    s = (width - n * t) / np.maximum(n - 1, 1) / 1000
    L, H, th = length / 1000, (height - BASE) / 1000, t / 1000
    ok = s > .001
    s = np.where(ok, s, 1)
    beta = 1 / (298.15 + dT / 2)
    el = G * beta * dT * s**4 / (NU * ALPHA * L)
    h = K_AIR / s * (576 / el**2 + 2.873 / np.sqrt(el))**-.5
    m = np.sqrt(2 * h / (k * th))
    reach = H + th / 2
    eff = np.tanh(m * reach) / (m * reach)
    return np.where(ok, h * dT * L * (2 * n * reach * eff + (n - 1) * s), 0)


def sink(width, length, height, grams, dT, material):
    name, k, density = MATERIALS[material]
    base = width * length * BASE / 1000 * density
    if grams < base * 1.05:
        raise ValueError(f'The 3 mm base alone weighs {base:.0f} g. Raise the material limit or make the base smaller.')
    n, t, top = np.meshgrid(np.arange(2, 81), np.arange(1, 6.01, .1), np.linspace(BASE + 3, height, 40), indexing='ij')
    mass = base + n * t * (top - BASE) * length / 1000 * density
    q = np.where(mass <= grams, fins(width, length, top, dT, k, n, t), 0)
    i = np.unravel_index(q.argmax(), q.shape)
    if q[i] <= 0:
        raise ValueError('No fins fit within that limit. Try more material or a larger base.')
    ra = G / (298.15 + dT / 2) * dT * (length / 1000)**3 / (NU * ALPHA)
    flat = .59 * ra**.25 * K_AIR / (length / 1000) * width * length / 1e6 * dT
    count, thick, tall = int(n[i]), float(t[i]), float(top[i])
    trend = [[c, round(float(q[c - 2].max()), 3)] for c in range(2, 81) if q[c - 2].max() > 0]
    return dict(kind='sink', score=float(q[i]), baseline=float(flat), baselineText='a flat plate the same size',
                fins=count, thickness=round(thick, 2), height=round(tall, 1), gap=round((width - count * thick) / (count - 1), 2),
                grams=float(mass[i]), width=width, length=length, material=name, rise=dT, curve=trend)


def sink_mesh(width, length, height, count, thick):
    xs = [0.]
    step = (width - thick) / (count - 1)
    for i in range(count):
        xs += [i * step, i * step + thick]
    xs = np.array(sorted({round(v, 5) for v in xs}))
    profile = []
    for i, (a, b) in enumerate(zip(xs[:-1], xs[1:])):
        profile.append((a, b, BASE))
        if i % 2 == 0:
            profile.append((a, b, height))
    tris = []
    def quad(a, b, c, d):
        tris.extend([[a, b, c], [a, c, d]])
    for a, b, top in profile:
        low = 0. if top == BASE else BASE
        for y in (0., length):
            quad((a, y, low), (b, y, low), (b, y, top), (a, y, top))
        if top == height:
            for x in (a, b):
                quad((x, 0., low), (x, length, low), (x, length, top), (x, 0., top))
            quad((a, 0., top), (b, 0., top), (b, length, top), (a, length, top))
        else:
            quad((a, 0., 0.), (b, 0., 0.), (b, length, 0.), (a, length, 0.))
    gaps = [(a, b) for i, (a, b) in enumerate(zip(xs[:-1], xs[1:])) if i % 2]
    for a, b in gaps:
        quad((a, 0., BASE), (b, 0., BASE), (b, length, BASE), (a, length, BASE))
    for x in (0., xs[-1]):
        quad((x, 0., 0.), (x, length, 0.), (x, length, BASE), (x, 0., BASE))
    return solid(np.array(tris, float))


# Shared --------------------------------------------------------------------

def solve(data):
    if data['kind'] == 'panel':
        low, high = number(data, 'low', 80, 3000), number(data, 'high', 100, 4000)
        if high < low * 1.1:
            raise ValueError('The highest pitch must be above the lowest pitch')
        return panel(round(low), round(high), round(number(data, 'depth', 15, 150)))
    if data['kind'] == 'sink':
        if data['material'] not in MATERIALS:
            raise ValueError('Pick a listed material')
        return sink(number(data, 'width', 20, 300), number(data, 'length', 20, 300), number(data, 'height', 8, 150),
                    number(data, 'grams', 1, 20000), number(data, 'rise', 5, 120), data['material'])
    raise ValueError('Unknown goal')


def parts(r):
    """Printable parts in mm: (id, title, mesh as printed, mesh as assembled, notes)."""
    if r['kind'] == 'panel':
        body = panel_mesh([v / 2 for v in r['holes']], r['necks'], r['depth'] - LID)
        lid = trimesh.creation.box((TILE, TILE, LID))
        lid.apply_translation([0, 0, LID / 2])
        front = body.copy()
        front.apply_transform(trimesh.transformations.rotation_matrix(np.pi, [1, 0, 0]))
        front.apply_translation([0, 0, r['depth']])
        return [('lid', 'Back plate', lid, lid, ['Print flat.', 'Glue all the way around every cavity edge. Any air leak changes the result.']),
                ('tile', 'Front tile', body, front, ['Print with the four holes on the bed. No supports.',
                 'Holes: ' + ', '.join(f'{v:g}' for v in r['holes']) + ' mm across. Check them with a drill bit and clear any strings.'])]
    m = sink_mesh(r['width'], r['length'], r['height'], r['fins'], r['thickness'])
    return [('sink', 'Heat sink', m, m, [f"{r['fins']} fins, {r['thickness']:g} mm thick with {r['gap']:g} mm gaps.",
             'Mount with the fins running up and down so warm air can rise.'])]
