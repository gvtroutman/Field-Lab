"""Explore recorded score/retest trade-offs without influencing parent selection."""
import json
import math
import sqlite3
from contextlib import closing


def frontier(batches):
    # For equal scores only the strongest retest can be on the frontier.
    best = {}
    checked = skipped = jobs = 0
    for (results,) in batches:
        jobs += 1
        for row in json.loads(results):
            score = row.get('score')
            test = (row.get('check') or {}).get('retest')
            if not all(isinstance(x, (float, int)) and math.isfinite(x) for x in (score, test)):
                skipped += 1
                continue
            checked += 1
            if score not in best or test > best[score]['check']['retest']:
                best[score] = row
    points = []
    for score in sorted(best, reverse=True):
        row = best[score]
        if not points or row['check']['retest'] > points[-1]['check']['retest']:
            points.append(row)
    return dict(jobs=jobs, checked=checked, skipped=skipped, points=points)


def scan(path, name, *, include_leaders=False):
    # Release the SQLite read lock before processing the saved shortlists.
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True)) as reader:
        reader.execute('BEGIN')
        if include_leaders:
            leaders = json.loads(reader.execute(
                'SELECT data FROM leaders WHERE name=?', (name,)).fetchone()[0])
        batches = reader.execute(
            'SELECT results FROM jobs WHERE name=? AND n IS NOT NULL ORDER BY id',
            (name,)).fetchall()
    data = frontier(batches)
    if include_leaders:
        data['leaders'] = leaders
    return data
