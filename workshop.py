"""Shape gallery, design goals, print hand-off, measurements and saved reviews."""
import json
import time
import numpy as np
import goals
import modules
import printing

DISTINCT = .22      # Same spacing the live leader list uses
STATUSES = ('', 'Follow up', 'Known object', 'Likely artifact', 'Reviewed')


def setup(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS passes(seed INTEGER, idx INTEGER, score REAL, data TEXT, PRIMARY KEY(seed,idx));
    CREATE TABLE IF NOT EXISTS favorites(seed INTEGER, idx INTEGER, added REAL, PRIMARY KEY(seed,idx));
    CREATE TABLE IF NOT EXISTS reviews(id TEXT PRIMARY KEY, status TEXT, notes TEXT, updated REAL);
    CREATE TABLE IF NOT EXISTS measurements(id INTEGER PRIMARY KEY, created REAL, goal TEXT, readings TEXT);
    """)
    # Older databases hold passing shapes only inside their job records.
    for (data,) in db.execute("SELECT results FROM jobs WHERE name='shape' AND n IS NOT NULL AND results LIKE '%\"passed\": true%'").fetchall():
        remember(db, json.loads(data))


def remember(db, items):
    for r in items:
        if r['passed']:
            db.execute('INSERT OR IGNORE INTO passes VALUES(?,?,?,?)', (r['seed'], r['index'], r['score'], json.dumps(r)))


class Workshop:
    GET = ('/gallery.json', '/reviews.json', '/bench.json', '/bench.png', '/measurements.json')
    POST = ('/favorite', '/review', '/reviews-import', '/goal', '/goal-bench', '/shape-bench', '/bench-publish', '/measure')

    def __init__(self, db, lock, folder):
        self.db, self.lock = db, lock
        self.checks = folder / 'gallery'
        self.bench = printing.Bench(folder / 'prints')
        self.cache = (-1, [])

    def shapes(self):
        """Every geometry pass that differs clearly from a higher-scoring one."""
        with self.lock:
            total = self.db.execute('SELECT count(*) FROM passes').fetchone()[0]
            if self.cache[0] != total:
                rows = [json.loads(r[0]) for r in self.db.execute('SELECT data FROM passes ORDER BY score DESC,seed,idx')]
                rows.sort(key=lambda r:-r.get('version',1))
                keep, banks = [], {1:[],2:[]}
                self.current = sum(r.get('version')==2 for r in rows)
                for r in rows:
                    bank=banks[r.get("version",1)]
                    if not bank or np.linalg.norm(np.array(bank) - r['sig'], axis=1).min() > DISTINCT:
                        keep.append({k: r[k] for k in ('seed', 'index', 'score', 'handles', 'nearest')})
                        keep[-1].update(version=r.get('version',1),family=r.get('family','Original search'))
                        bank.append(r['sig'])
                self.cache = total, keep
            liked = [[a, b] for a, b in self.db.execute('SELECT seed,idx FROM favorites ORDER BY added')]
        return dict(total=total, current=self.current, shapes=self.cache[1], favorites=liked, bed=printing.BED,
                    thin=printing.THIN, safe=printing.SAFE)

    def reviews(self):
        with self.lock:
            return {i: dict(status=s, notes=n) for i, s, n in self.db.execute('SELECT id,status,notes FROM reviews')}

    def measurements(self):
        with self.lock:
            return [dict(id=a, created=b, goal=json.loads(c), readings=json.loads(d))
                    for a, b, c, d in self.db.execute('SELECT * FROM measurements ORDER BY id DESC')]

    def known(self, seed, index):
        with self.lock:
            if not self.db.execute('SELECT 1 FROM passes WHERE seed=? AND idx=?', (seed, index)).fetchone():
                raise ValueError('That shape is not in the gallery')

    def get(self, path):
        if path == '/gallery.json':return self.shapes(), None
        if path == '/reviews.json':return self.reviews(), None
        if path == '/measurements.json':return self.measurements(), None
        if path == '/bench.json':return self.bench.state(), None
        if path == '/bench.png':return self.bench.picture(), 'image/png'

    def shape_file(self, seed, index, kind):
        """Cached preview or facts, or an STL when kind is a size in mm."""
        self.known(seed, index)
        if kind == 'json':return printing.facts(self.checks, seed, index), None
        if kind == 'png':
            path = self.checks / f'{seed}-{index}.png'
            if not path.exists():
                self.checks.mkdir(parents=True, exist_ok=True)
                path.write_bytes(modules.preview(seed, index))
            return path.read_bytes(), 'image/png'
        return printing.sized(seed, index, float(kind)).export(file_type='stl'), 'model/stl'

    def save_review(self, key, d, replace):
        status, notes = str(d.get('status', '')), str(d.get('notes', ''))[:500]
        if status not in STATUSES or not 0 < len(key) <= 80:
            raise ValueError('Unknown review')
        self.db.execute('INSERT OR IGNORE INTO reviews VALUES(?,?,?,?)', (key, status, notes, time.time()))
        if replace:
            self.db.execute('UPDATE reviews SET status=?,notes=?,updated=? WHERE id=?', (status, notes, time.time(), key))

    def goal_file(self, d):
        r = goals.solve(d['goal'])
        part = next(p for p in goals.parts(r) if p[0] == d['part'])
        return part[2].export(file_type='stl')

    def post(self, path, d):
        if path == '/goal':return goals.solve(d)
        if path == '/bench-publish':return self.bench.publish()
        if path == '/goal-bench':
            r = goals.solve(d)
            if r['kind'] == 'panel':
                low, high = r['band']
                return self.bench.add(f'sound-tile-{low}-{high}hz-{r["depth"]}mm', 'Sound tile', f'{low} to {high} Hz · {r["depth"]} mm deep',
                    lambda: goals.parts(r), 'Predicted for sound arriving straight on. Measure it before relying on it.',
                    f'Predicted to absorb {100 * r["score"]:.0f}% on average across the chosen band.')
            return self.bench.add(f'heat-sink-{r["width"]:g}x{r["length"]:g}-{r["material"]}', 'Heat sink',
                f'{r["material"]} · {r["grams"]:.0f} g', lambda: goals.parts(r), 'Predicted for still air with the fins upright.',
                f'Predicted to move {r["score"]:.1f} W at {r["rise"]:g} °C above the room.')
        if path == '/shape-bench':
            seed, index, size = int(d['seed']), int(d['index']), float(d['size'])
            self.known(seed, index)
            m = printing.sized(seed, index, size)
            lines = ['Print in the direction shown. Turn supports on in the slicer.', 'Check thin areas in the slicer preview.']
            return self.bench.add(f'field-shape-{seed - 20700000000000}-{index}', f'Field shape {seed - 20700000000000}/{index}',
                f'{size:g} mm longest side', lambda: [('shape', 'Shape', m, m, lines)], f'Archive seed {seed}, index {index}.',
                f'Printed size {size:g} mm.')
        with self.lock, self.db:
            if path == '/favorite':
                seed, index = int(d['seed']), int(d['index'])
                if d['on']:self.db.execute('INSERT OR IGNORE INTO favorites VALUES(?,?,?)', (seed, index, time.time()))
                else:self.db.execute('DELETE FROM favorites WHERE seed=? AND idx=?', (seed, index))
            elif path == '/review':self.save_review(str(d['id']), d, True)
            elif path == '/reviews-import':
                # Notes from a browser never replace ones already saved here.
                for key, r in d['reviews'].items():self.save_review(str(key), r, False)
            elif path == '/measure':
                goal = goals.solve(d['goal'])
                if goal['kind'] != 'panel':raise ValueError('Only sound tiles can be measured here')
                readings = [None if v in (None, '') else goals.number(dict(v=v), 'v', 20, 20000) for v in d['readings']]
                if len(readings) != 4 or not any(readings):raise ValueError('Enter at least one pitch')
                self.db.execute('INSERT INTO measurements(created,goal,readings) VALUES(?,?,?)',
                    (time.time(), json.dumps({k: goal[k] for k in ('band', 'depth', 'holes', 'peaks')}), json.dumps(readings)))
            else:raise ValueError('Unknown request')
        return True
