"""Continuous, replayable voxel experiments for the qwxrk lab queue."""
import json
import random
from functools import lru_cache

from check_geometry import scan, verify
from conjectures import challenge, experiment, learn, measure, neighbors, normalize, shapes

BATCH = 1024
TRAIN = 128


@lru_cache(maxsize=1)
def baseline_rules():
    return learn([(s, measure(s)) for s in shapes(5)])


def samples(batch):
    rng = random.Random(batch)
    limit = 12 + (batch - 1) % 37
    for _ in range(BATCH // 2):
        cells = {(0, 0, 0)}
        fringe = set(neighbors((0, 0, 0)))
        for _ in range(rng.randrange(4, limit) - 1):
            cell = rng.choice(sorted(fringe))
            cells.add(cell)
            fringe.update(neighbors(cell))
            fringe.difference_update(cells)
        yield normalize(cells)
        # Try to add a cube without changing any silhouette.
        views = measure(normalize(cells))['views']
        def overlap(p):
            return sum(p[:i] + p[i+1:] in views[i] for i in range(3))
        origin = tuple(map(min, zip(*cells)))
        options = sorted(tuple(a-b for a, b in zip(p, origin)) for p in fringe)
        rng.shuffle(options)
        yield normalize((*normalize(cells), max(options, key=overlap)))


def run(batch):
    if batch == 0:
        report = experiment()
        verify(report)
        return report
    rows = []
    for cells in samples(batch):
        row = measure(cells)
        if scan(cells) != row:
            raise ValueError('Independent voxel measurements disagree')
        rows.append((cells, row))
    rules = list(baseline_rules())
    for rule in learn(rows[:TRAIN]):
        if rule not in rules:
            rules.append(rule)
    results = []
    for rule in rules:
        witness = challenge(rule, rows)
        results.append(dict(rule=rule, status='refuted' if witness else 'unrefuted in sample',
                            evidence=[dict(cells=s, **scan(s)) for s in witness]))
    return dict(version=1, batch=batch, training_count=TRAIN, total=BATCH,
                limit=12 + (batch-1) % 37, results=results)


def record(db, batch, report, history):
    # Retain the first contradiction permanently. Later misses cannot undo it.
    known = {json.dumps(item['rule'], sort_keys=True): item for item in history}
    for result in report['results']:
        key = json.dumps(result['rule'], sort_keys=True)
        item = known.setdefault(key, dict(rule=result['rule'], checked=0, first=batch))
        item['checked'] += report['total']
        if result['evidence'] and 'refuted' not in item:
            item.update(refuted=batch, example=[{k: e[k] for k in ('volume','area','gaps')}
                                               for e in result['evidence']])
    db.execute("UPDATE leaders SET data=? WHERE name='conjecture'",
               (json.dumps(list(known.values())),))
    # Batch id is the seed. Keep full reports for milestones and the latest only.
    if batch > 1 and all(item.get('refuted') != batch-1 and item['first'] != batch-1
                         for item in known.values()):
        db.execute("UPDATE jobs SET results='[]' WHERE name='conjecture' AND id=?", (batch-1,))


if __name__ == '__main__':
    import argparse
    from pathlib import Path
    parser = argparse.ArgumentParser()
    parser.add_argument('batch', type=int)
    parser.add_argument('file', type=Path)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    report = run(args.batch)
    if args.verify:
        if json.loads(args.file.read_text()) != json.loads(json.dumps(report)):
            raise SystemExit('Replay mismatch')
        print('Verified', report['total'], 'shapes')
    else:
        with args.file.open('x') as out:
            json.dump(report, out, indent=2)
