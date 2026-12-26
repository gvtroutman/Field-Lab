"""Prospective, fixed-roster thermal accuracy studies. Private coordinator only."""
import base64
import json
from pathlib import Path
import secrets
import statistics

import thermal_exchange as ex
from thermal_exchange import require

ROOT = Path(__file__).resolve().parent


def validate(groups, tolerance, rationale):
    require(isinstance(groups, list) and 2 <= len(groups) <= 10 and
            all(isinstance(g, list) and 2 <= len(g) <= 20 for g in groups),
            'Enter 2–10 rounds of 2–20 teams each.')
    names = sum(groups, [])
    require(all(isinstance(n, str) and n == n.strip() and 0 < len(n.encode('utf-16-le')) <= 100
                and n.isprintable() for n in names), 'Use team names of 1–50 characters.')
    require(len({n.casefold() for n in names}) == len(names), 'Use distinct teams across all rounds.')
    require(type(tolerance) in (float, int) and 0 < tolerance < ex.fixed()['predictedPct'],
            'Tolerance must be positive and smaller than the forecast.')
    require(isinstance(rationale, str) and 15 <= len(rationale.strip()) <= 2000,
            'Explain the practical accuracy requirement in 15–2000 characters.')


def register(db, body):
    groups, tolerance, rationale = (body.get(k) for k in ('groups','tolerance','rationale'))
    validate(groups, tolerance, rationale)
    plan = dict(version=1, created=ex.pilot.now(), protocol=ex.protocol(),
                prediction=ex.fixed()['predictedPct'], tolerance=tolerance, rationale=rationale,
                scoring=ex.digest(Path(__file__).read_bytes()), rounds=[])
    for names in groups:
        rid = secrets.token_hex(12)
        plan['rounds'].append(dict(id=rid, teams=names))
        db.execute('INSERT INTO rounds VALUES(?,?,?,NULL)', (rid,json.dumps(plan['protocol']),plan['created']))
        db.executemany('INSERT INTO teams(token,round_id,name) VALUES(?,?,?)',
                       [(secrets.token_urlsafe(32),rid,n) for n in names])
    key = ex.digest(ex.encode(plan))
    db.execute('INSERT INTO accuracy VALUES(?,?)', (key,json.dumps(plan)))
    return key


def verify_plan(key, plan):
    require(ex.digest(ex.encode(plan)) == key, 'Changed registration.')
    require(plan['version']==1 and plan['protocol']==ex.protocol() and
            plan['prediction']==ex.fixed()['predictedPct'] and
            plan['scoring']==ex.digest(Path(__file__).read_bytes()), 'Use the original protocol and scoring code.')
    validate([r['teams'] for r in plan['rounds']],plan['tolerance'],plan['rationale'])


def score(key, plan, records):
    verify_plan(key, plan)
    expected = sum((r['teams'] for r in plan['rounds']), [])
    require(set(expected)==set(records), 'Roster mismatch.')
    seen, studies, rows, errors = set(), set(), [], []
    for name in expected:
        record = records[name]
        row = dict(team=name, outcome='Missing')
        rows.append(row)
        if record is None:
            continue
        result = ex.verify_record(record, plan['created'])
        study, fingerprint = record['plan']['id'], ex.fingerprint(record)
        require(study not in studies and fingerprint not in seen, 'Reused study or measurements.')
        studies.add(study)
        seen.add(fingerprint)
        delta = result['meanPct']-plan['prediction']
        lo, hi = result['interval95']
        band = plan['tolerance']
        if result['issues'] or hi <= lo:
            outcome = 'Quality review'
        else:
            errors.append(delta)
            if lo >= plan['prediction']-band and hi <= plan['prediction']+band:
                outcome = 'Within tolerance'
            elif hi < plan['prediction']-band or lo > plan['prediction']+band:
                outcome = 'Outside tolerance'
            else:
                outcome = 'Inconclusive'
        row.update(outcome=outcome, gain=result['meanPct'], interval=[lo,hi],
                   error=delta, issues=result['issues'], verdict=result['verdict'])
    outcomes = {r['outcome'] for r in rows}
    verdict = ('Outside tolerance' if 'Outside tolerance' in outcomes else
               'All teams within tolerance' if outcomes=={'Within tolerance'} else 'Inconclusive')
    return dict(rows=rows, verdict=verdict, valid=len(errors),
                mae=statistics.mean(map(abs,errors)) if errors else None,
                bias=statistics.mean(errors) if errors else None)


def request(db, body):
    db.execute('CREATE TABLE IF NOT EXISTS accuracy(id TEXT PRIMARY KEY, plan TEXT NOT NULL)')
    op = body['op']
    if op=='accuracy-create':
        return register(db, body)
    if op=='accuracy-list':
        return dict(prediction=ex.fixed()['predictedPct'], studies=[dict(id=k,created=json.loads(p)['created']) for k,p in
                db.execute('SELECT id,plan FROM accuracy ORDER BY rowid DESC')])
    key = body.get('id')
    require(isinstance(key,str), 'Choose a registration.')
    row = db.execute('SELECT plan FROM accuracy WHERE id=?',(key,)).fetchone()
    require(row, 'Registration not found.')
    plan = json.loads(row[0])
    verify_plan(key,plan)
    status, records = [], {}
    for r in plan['rounds']:
        rid = r['id']
        current = db.execute('SELECT * FROM rounds WHERE id=?',(rid,)).fetchone()
        require(current and current['created']==plan['created'] and json.loads(current['plan'])==plan['protocol'],
                'Round mismatch.')
        teams = db.execute('SELECT name,submitted,token FROM teams WHERE round_id=? ORDER BY rowid',(rid,)).fetchall()
        require([t['name'] for t in teams]==r['teams'], 'Roster mismatch.')
        status.append(dict(closed=current['closed'], received=sum(bool(t['submitted']) for t in teams)))
        if current['closed']:
            for t in teams:
                raw = db.execute('SELECT record FROM thermal_returns WHERE token=?',(t['token'],)).fetchone()
                require(bool(raw)==bool(t['submitted']), 'Missing contribution.')
                records[t['name']] = json.loads(raw[0]) if raw else None
    view = dict(id=key, plan=plan, status=status)
    if all(s['closed'] for s in status):
        view['result'] = score(key,plan,records)
    if op=='accuracy-view':
        return view
    require('result' in view, 'Close all rounds first.')
    files = ex.common()
    files['thermal_accuracy.py'] = Path(__file__).read_bytes()
    files['private.json'] = ex.encode(dict(view,records=records))
    files['README.txt'] = (b'PRIVATE. Includes names, notes and raw observations. Do not publish. '
                           b'With Python 3.12 and SciPy run python thermal_accuracy.py to replay. '
                           b'Compare the printed ID against your saved registration. '
                           b'Team independence and instrument calibration require separate verification.')
    return base64.b64encode(ex.bundle(files)).decode()


def replay(root):
    for name,digest in json.loads((root/'SHA256.json').read_bytes()).items():
        path = (root/name).resolve()
        require(path.is_relative_to(root.resolve()) and ex.digest(path.read_bytes())==digest,'File changed.')
    data = json.loads((root/'private.json').read_bytes())
    result = score(data['id'],data['plan'],data['records'])
    require(ex.same(result,data['result']), 'Score mismatch.')
    print(data['id'],result['verdict'])


if __name__=='__main__':
    replay(ROOT)
