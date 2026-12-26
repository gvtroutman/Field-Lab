"""Print checks for archived shapes, STL files, and the hand-off to Model Bench."""
from datetime import datetime
from functools import lru_cache
import itertools
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import numpy as np
import trimesh
import modules
from modules import geo

BENCH = Path(os.environ.get('MODEL_BENCH') or Path.home() / 'Documents' / 'Codex' / 'model-viewer')
NOZZLE = .4
BED = 300.          # mm, inside the Bambu Lab H2D plate and height
THIN, SAFE = 2 * NOZZLE, 3 * NOZZLE
SIZES = 20., BED


def wall(seed, index, mesh, count=3000):
    """Wall thickness in model units: march inward from the surface until the material ends."""
    rng = np.random.default_rng(1)
    area = mesh.area_faces
    f = rng.choice(len(area), count, p=area / area.sum())
    a = np.sqrt(rng.random(count))
    b = rng.random(count)
    t = mesh.triangles[f]
    points = t[:, 0] * (1 - a)[:, None] + t[:, 1] * (a * (1 - b))[:, None] + t[:, 2] * (a * b)[:, None]
    normals = mesh.face_normals[f]
    genes = geo.parameters(seed, index)
    depth = np.arange(.02, 1.6, .008)
    result = np.full(count, depth[-1])
    left = np.arange(count)
    for d in depth:
        p = points[left] - normals[left] * d
        out = geo.field(p[:, 0], p[:, 1], p[:, 2], genes) >= 0
        result[left[out]] = d
        left = left[~out]
        if not len(left):
            break
    # The very thinnest readings are grazing hits near sharp edges.
    return float(np.percentile(result, 2))


def orient(mesh):
    """Try 26 directions. Prefer little steep overhang and a flat area on the plate."""
    normals, area, centers = mesh.face_normals, mesh.area_faces, mesh.triangles_center
    best = None
    for v in itertools.product((-1, 0, 1), repeat=3):
        if not any(v):
            continue
        up = np.array(v) / np.linalg.norm(v)
        height = centers @ up
        lifted = height > height.min() + .02 * np.ptp(height)
        steep = float(area[(normals @ up < -np.sqrt(.5)) & lifted].sum() / area.sum())
        flat = float(area[(normals @ up < -.98) & ~lifted].sum() / area.sum())
        if best is None or steep - .5 * flat < best[0] - 1e-9:
            best = steep - .5 * flat, steep, up
    return best[1:]


@lru_cache(16)
def oriented(seed, index):
    mesh = modules.model(seed, index)
    if mesh is None:
        raise ValueError('That shape does not form a closed solid')
    steep, up = orient(mesh)
    m = mesh.copy()
    m.apply_transform(trimesh.geometry.align_vectors(up, [0, 0, 1]))
    return m, steep


def facts(folder, seed, index):
    """Everything about a shape that does not depend on its printed size."""
    path = folder / f'{seed}-{index}.json'
    if path.exists():
        return json.loads(path.read_text())
    m, steep = oriented(seed, index)
    longest = float(m.extents.max())
    out = dict(seed=seed, index=index, wall=wall(seed, index, modules.model(seed, index)) / longest,
               extents=(m.extents / longest).round(4).tolist(), volume=float(m.volume / longest**3), overhang=steep)
    folder.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f'.{threading.get_ident()}.tmp')
    tmp.write_text(json.dumps(out))
    tmp.replace(path)
    return out


def sized(seed, index, size):
    """Printable copy: longest side in mm, best direction up, resting on the plate."""
    if not SIZES[0] <= size <= SIZES[1]:
        raise ValueError(f'Size must be between {SIZES[0]:g} and {SIZES[1]:g} mm')
    m = oriented(seed, index)[0].copy()
    m.apply_scale(size / m.extents.max())
    low, high = m.bounds
    m.apply_translation([-(low[0] + high[0]) / 2, -(low[1] + high[1]) / 2, -low[2]])
    return m


class Bench:
    """Adds finished parts to Model Bench as new builds. Earlier builds are never touched."""
    def __init__(self, folder):
        self.folder = folder
        self.lock = threading.Lock()
        self.job = dict(running=False)

    def state(self):
        return dict(self.job, available=(BENCH / 'export_codex.py').exists())

    def begin(self, work, label):
        if not self.lock.acquire(blocking=False):
            raise ValueError('Model Bench is still working on the last request')
        self.job = dict(running=True, label=label)
        def run():
            try:
                self.job = dict(running=False, **work())
            except Exception as exc:
                self.job = dict(running=False, error=str(exc)[-300:] or type(exc).__name__)
            finally:
                self.lock.release()
        threading.Thread(target=run, daemon=True).start()
        return True

    def add(self, base, title, spec, parts, footnote, printed):
        return self.begin(lambda: self._add(base, title, spec, parts(), footnote, printed), 'Adding to Model Bench')

    def _add(self, base, title, spec, parts, footnote, printed):
        builds = BENCH / 'builds'
        if not builds.is_dir():
            raise ValueError('Model Bench is not installed on this computer')
        base = re.sub('[^a-z0-9]+', '-', base.lower()).strip('-')
        taken = [int(m[1]) for p in builds.glob(base + '-r*.json') if (m := re.fullmatch(re.escape(base) + r'-r(\d+)', p.stem))]
        revision = max(taken, default=0) + 1
        name = f'{base}-r{revision}'
        home = self.folder / name
        (home / 'assembled').mkdir(parents=True)
        (home / 'print').mkdir()
        colors = [[62, 70, 79], [181, 163, 255]]
        groups = []
        for i, (key, label, flat, placed, lines) in enumerate(parts):
            flat.export(home / 'print' / (key + '.stl'))
            placed.export(home / 'assembled' / (key + '.stl'))
            groups.append(dict(id=key, title=label, num=f'{i + 1:02}', lines=lines, meshes=[key + '.stl'],
                               color=colors[(i + (len(parts) == 1)) % 2]))
        build = dict(id=name, title=title, variant=f'R{revision}', spec=spec, groups=groups, footnote=footnote,
                     built=datetime.now().strftime('%Y-%m-%dT%H:%M'), src=str((home / 'assembled').resolve()),
                     source='qwxrk lab', changes=printed)
        if taken:
            build['after'] = f'{base}-r{revision - 1}'
        with (builds / (name + '.json')).open('x', encoding='utf-8') as f:
            json.dump(build, f, ensure_ascii=False, indent=1)
        self.command([sys.executable, 'export_codex.py', name], 120)
        shot = None
        try:
            self.command(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', 'preview.ps1', '-Shot', name], 90)
            shot = name if (BENCH / 'shots' / (name + '.png')).exists() else None
        except (OSError, subprocess.SubprocessError, ValueError):
            pass    # The build is registered. Only its picture is missing.
        return dict(id=name, shot=shot, files=str((home / 'print').resolve()))

    def command(self, args, timeout):
        r = subprocess.run(args, cwd=BENCH, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout,
                           env=dict(os.environ, PYTHONIOENCODING='utf-8'))
        if r.returncode:
            raise ValueError((r.stderr or r.stdout).strip()[-300:] or 'Model Bench command failed')
        return r.stdout

    def publish(self):
        last = dict(self.job)
        if not last.get('id'):
            raise ValueError('Add a part to Model Bench first')
        def work():
            keep = {k: last[k] for k in ('id', 'shot', 'files') if k in last}
            try:
                out = self.command(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', 'publish.ps1'], 400)
                if 'Live:' not in out:
                    raise ValueError('Publishing did not finish')
            except Exception as exc:
                return dict(keep, error='Publishing failed. ' + str(exc)[-250:])
            return dict(keep, live='https://blueprint.qwxrk.com/#' + last['id'])
        return self.begin(work, 'Publishing')

    def picture(self):
        shot = self.job.get('shot')
        return (BENCH / 'shots' / (shot + '.png')).read_bytes() if shot else None
