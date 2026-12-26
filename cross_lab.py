"""Frozen cross-lab allocation rules. Fixed designs, one selection per matched pair."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
from html import escape
import json
import math
from pathlib import Path
import random
import sqlite3
from statistics import fmean
from zipfile import ZipFile, ZIP_DEFLATED

import numpy as np
from scipy.stats import binomtest

import external_replay
import research
import solver_bench
from sensitivity import PANELS

ROOT = Path(__file__).resolve().parent
LABS = ('network','lattice','thermal','water')
FEATURES = ('occupied sites','sum of squared loads','peak site load')
COST = dict(network='Four extra chords spanning 2, 3, 4 and 5 steps. Count endpoints per site.',
            lattice='Ten equal-length diagonal braces. Count endpoints per joint. Unstable structures score zero.',
            thermal='Twelve fin cells on twelve columns. Count cells per column.',
            water='Two left and two right bends per row, no clipped arrows. Count bends per column.')
TRAIN,TEST = 64,96
SEED = 150071
EPS = 1e-8
FILES = ('cross_lab.py','experiments.py','learning.py','research.py','solver_bench.py',
         'reference_solvers.py','replicate.py','sensitivity.py','external_replay.py')


def encode(value):
    return json.dumps(value,sort_keys=True,allow_nan=False,separators=(',',':'))


def digest(value):
    return sha256(encode(value).encode()).hexdigest()


def protocol():
    return dict(version=1,seed=SEED,trainingPairs=TRAIN,testPairs=TEST,tolerance=EPS,
                resources=COST,features=list(FEATURES),
                settings={k:[PANELS[k][2][i] for i in PANELS[k][3:]] for k in LABS},
                code={name:sha256((ROOT/name).read_bytes()).hexdigest() for name in FILES})


def draw(name,rng):
    if name=='thermal':
        v = [0]*12
        for _ in range(12):
            v[rng.choice([i for i,x in enumerate(v) if x<9])] += 1
        return v
    if name=='water':
        v = []
        for _ in range(10):
            row = [0]*13
            for j,step in zip(rng.sample(range(1,12),4),[-1,-1,1,1]):
                row[j] = step
            v.extend(row)
        return v
    if name=='network':
        edges = set()
        for length in (2,3,4,5):
            start = rng.randrange(12)
            edges.add(tuple(sorted([start,(start+length)%12])))
        return [int(e in edges) for e in research.CHORDS]
    selected = set(rng.sample(range(18),10))
    return [int(i in selected) for i in range(18)]


def edges(name,v):
    pool = research.CHORDS if name=='network' else research.DIAGONALS
    return [edge for edge,bit in zip(pool,v,strict=True) if bit]


def identity(name,v):
    if name=='network':
        graph = edges(name,v)
        return min(tuple(sorted(tuple(sorted(((sign*i+k)%12,(sign*j+k)%12))) for i,j in graph))
                   for sign in (-1,1) for k in range(12))
    if name=='lattice':
        graph = edges(name,v)
        return min(tuple(graph),tuple(sorted((i^3,j^3) for i,j in graph)))
    if name=='water':
        flip = [-x for i in range(0,130,13) for x in reversed(v[i:i+13])]
        return min(tuple(v),tuple(flip))
    return min(tuple(v),tuple(reversed(v)))


def features(name,v):
    if name=='thermal':
        loads = v
    elif name=='water':
        loads = [sum(map(abs,v[i::13])) for i in range(13)]
    else:
        loads = [0]*(12 if name=='network' else 16)
        for i,j in edges(name,v):
            loads[i] += 1
            loads[j] += 1
    return [sum(x>0 for x in loads),sum(x*x for x in loads),max(loads)]


def pairs(name,seed):
    seen = set()
    rng = random.Random(seed)
    rows = []
    for _ in range(20000):
        v = draw(name,rng)
        key = identity(name,v)
        if key not in seen:
            seen.add(key)
            rows.append(v)
        if len(rows)==2*(TRAIN+TEST):
            return [rows[i:i+2] for i in range(0,len(rows),2)]
    raise ValueError('Cannot fill distinct pairs for '+name)


def score(name,v,setting):
    methods = solver_bench.methods(name,v,setting)
    scores = [float(fn()) for fn in methods.values()]
    if not all(map(math.isfinite,scores)) or max(scores)-min(scores)>EPS:
        raise ValueError('Solver mismatch for '+name)
    return scores[0]


def sign(x):
    return int(x>EPS)-int(x< -EPS)


def learn(name,training,answers):
    votes = [0]*len(FEATURES)
    for (a,b),(x,y) in zip(training,answers,strict=True):
        for j,(left,right) in enumerate(zip(features(name,a),features(name,b))):
            votes[j] += sign(left-right)*sign(x-y)
    index = max(range(len(votes)),key=lambda i:abs(votes[i]))
    return dict(index=index,direction=sign(votes[index]),votes=votes)


def choices(name,test,rule):
    j = rule['index']
    return [rule['direction']*sign(features(name,a)[j]-features(name,b)[j]) for a,b in test]


def prepare(spec):
    sources,targets = {},{}
    for i,name in enumerate(LABS):
        pool = pairs(name,spec['seed']+i)
        train,targets[name] = pool[:TRAIN],pool[TRAIN:]
        answers = [[score(name,v,spec['settings'][name][0]) for v in pair] for pair in train]
        sources[name] = dict(train=train,answers=answers,rule=learn(name,train,answers))
    picks = {s:{t:choices(t,targets[t],sources[s]['rule']) for t in LABS} for s in LABS}
    return dict(protocol=spec,sources=sources,targets=targets,picks=picks)


def metrics(picks,answers):
    # Uniform random breaks feature ties. Its expected gain over random is zero.
    gaps = [p*(a-b) for p,(a,b) in zip(picks,answers,strict=True)]
    wins = sum(x>EPS for x in gaps)
    losses = sum(x< -EPS for x in gaps)
    n = wins+losses
    p = float(binomtest(wins,n,.5).pvalue) if n else 1.
    gain = np.asarray(gaps)*.5
    draws = np.random.default_rng(SEED).choice(gain,(2000,len(gain))).mean(axis=1)
    return dict(wins=wins,losses=losses,ties=len(gaps)-n,p=p,
                advantage=fmean(gain),interval=np.percentile(draws,[2.5,97.5]).tolist(),
                worstPair=1+min(range(len(gaps)),key=gaps.__getitem__) if losses else None)


def correct(rows):
    previous = 0.
    for i,row in enumerate(sorted(rows,key=lambda r:r['nominal']['p'])):
        m = row['nominal']
        previous = max(previous,min(1.,(len(rows)-i)*m['p']))
        row['adjustedP'] = previous
        direction = sign(m['wins']-m['losses'])
        row['verdict'] = ('Inconclusive' if previous>.05 else
                          'Reversed' if direction<0 else 'Transferred')
        stress = row['stress']
        row['stressDirection'] = sign(stress['wins']-stress['losses'])


def evaluate(plan):
    observations,rows,local = {},[],{}
    for target in LABS:
        pool = plan['targets'][target]
        observations[target] = {}
        for tag,setting in zip(('nominal','stress'),plan['protocol']['settings'][target]):
            observations[target][tag] = [[score(target,v,setting) for v in pair] for pair in pool]
        for source in LABS:
            picks = plan['picks'][source][target]
            result = {tag:metrics(picks,answers) for tag,answers in observations[target].items()}
            if source==target:
                local[target] = result
            else:
                rows.append(dict(source=source,target=target,**result))
    correct(rows)
    return dict(observations=observations,comparisons=rows,local=local)


def now():
    return datetime.now(timezone.utc).isoformat()


def run(folder):
    folder.mkdir(parents=True,exist_ok=True)
    spec = protocol()
    key = digest(spec)
    with closing(sqlite3.connect(folder/'cross_lab.sqlite',timeout=60)) as db:
        db.execute('CREATE TABLE IF NOT EXISTS transfers(id TEXT PRIMARY KEY,plan TEXT,commitment TEXT,locked TEXT,result TEXT,scored TEXT)')
        with db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT plan,commitment,locked,result,scored FROM transfers WHERE id=?',(key,)).fetchone()
            if not row:
                plan = prepare(spec)
                row = encode(plan),digest(plan),now(),None,None
                db.execute('INSERT INTO transfers VALUES(?,?,?,?,?,?)',(key,*row))
        raw,commitment,locked,result,scored = row
        plan = json.loads(raw)
        if digest(plan)!=commitment or plan['protocol']!=spec:
            raise ValueError('Changed transfer commitment.')
        if result is None:
            answer = evaluate(plan)
            with db:
                db.execute('UPDATE transfers SET result=?,scored=? WHERE id=? AND result IS NULL',
                           (encode(answer),now(),key))
            result,scored = db.execute('SELECT result,scored FROM transfers WHERE id=?',(key,)).fetchone()
    return dict(id=key,plan=plan,commitment=commitment,locked=locked,result=json.loads(result),scored=scored)


def replay(data):
    spec = protocol()
    if (digest(spec)!=data['id'] or digest(data['plan'])!=data['commitment'] or
            datetime.fromisoformat(data['locked'])>datetime.fromisoformat(data['scored'])):
        raise ValueError('Transfer protocol, commitment or chronology mismatch.')
    original = prepare(spec)
    for label,expected,actual in [('plan',data['plan'],original),('result',data['result'],evaluate(original))]:
        mismatch = next(external_replay.diff(expected,actual),None)
        if mismatch is not None:
            raise ValueError('Transfer '+label+' mismatch at '+mismatch)
    return len(data['result']['comparisons'])


def rule_name(rule):
    if not rule['direction']:
        return 'No preference'
    return ('Higher ' if rule['direction']>0 else 'Lower ')+FEATURES[rule['index']]


def panel(data):
    plan,result = data['plan'],data['result']
    items = ['<h2>Cross-disciplinary discovery</h2>',
             '<p>Can a distribution rule learned in one simulator pick the better design in another? '
             'Each rule gets one choice per matched pair. The nominal test measures how often it wins, '
             'while mean gain measures how much it wins or loses against uniform random selection.</p>']
    for target in LABS:
        local = result['local'][target]['nominal']
        local_rule = rule_name(plan['sources'][target]['rule'])
        items.append(f'<h3>Target · {target.title()}</h3><p>{escape(COST[target])}</p>'
                     f'<p>Local rule · {local_rule} · {local["wins"]} wins, {local["losses"]} losses · '
                     f'mean gain {local["advantage"]:+.5g}</p>')
        for row in result['comparisons']:
            if row['target']!=target:
                continue
            source = row['source']
            rule = rule_name(plan['sources'][source]['rule'])
            m,s = row['nominal'],row['stress']
            lo,hi = m['interval']
            items.append(f'<details><summary>{source.title()} → {target.title()} · {rule} · '
                         f'<b>{row["verdict"]}</b> · {m["wins"]} W / {m["losses"]} L / {m["ties"]} ties</summary>'
                         f'<p>Two-sided p {m["p"]:.5g} · Holm-adjusted p {row["adjustedP"]:.5g}. '
                         f'Mean gain {m["advantage"]:+.6g} in target score units. '
                         f'Descriptive 95% paired bootstrap interval [{lo:+.5g}, {hi:+.5g}].</p>'
                         f'<p>Stress retest · {PANELS[target][1]} {plan["protocol"]["settings"][target][1]} · '
                         f'{s["wins"]} wins, {s["losses"]} losses, {s["ties"]} ties · mean gain {s["advantage"]:+.5g}.</p>')
            if m['worstPair']:
                i = m['worstPair']-1
                chosen = 0 if plan['picks'][source][target][i]>0 else 1
                scores = result['observations'][target]['nominal'][i]
                items.append(f'<p>Largest miss · pair {i+1} · selected {scores[chosen]:.6g} vs alternative {scores[1-chosen]:.6g}.</p>')
            items.append('</details>')
    items.append(f'<h3>Interpretation</h3><p>Each source uses {TRAIN} training pairs. The strongest net win count '
                 'selects the feature and direction before any of the target test scores are computed. '
                 f'Each target supplies {TEST} new pairs. Equal features have no preference and receive the random expectation. '
                 'The exact sign test excludes ties and applies Holm correction over all 12 transfers. '
                 'Transferred and reversed describe significant win frequency at 5%. Check effect sizes separately.</p>'
                 '<p>Rules can coincide. Comparisons share target pairs and do not count as independent confirmations. '
                 'Retests, local comparisons and intervals are descriptive. These simulations do not establish a physical law, '
                 'novelty or external replication.</p>'
                 f'<p>Local forecast commitment · {escape(data["locked"])}<br><code>{escape(data["commitment"])}</code></p>')
    return ''.join(items)


def page(data):
    return """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Cross-disciplinary discovery | qwxrk lab</title><style>
body{font:16px/1.55 system-ui;background:#f4f5f1;color:#162e33;max-width:960px;margin:40px auto;padding:0 5%;overflow-wrap:anywhere}
details{background:white;padding:15px;border:1px solid #cfded9;border-radius:10px;margin:8px 0}summary{cursor:pointer;color:#086a5e}
h2{font:normal clamp(30px,5vw,46px) Georgia;margin:18px 0}h3{margin:32px 0 4px;border-top:1px solid #c8d6d2;padding-top:16px}p{margin:6px 0 14px}code{font-size:12px}</style>
<b>qwxrk lab · Phase 15</b>""" + panel(data) + '</html>'


def export(folder,data):
    files = {name:(ROOT/name).read_bytes() for name in FILES}
    files['cross_lab.json'] = encode(data).encode()
    files['cross_lab.html'] = page(data).encode()
    files['requirements.txt'] = b'numpy==2.3.5\nscipy==1.17.0\n'
    files['README.txt'] = (b'Extract all files. With Python 3.12 install requirements.txt and run '
                           b'python cross_lab.py --replay cross_lab.json. Open cross_lab.html. '
                           b'Picks use +1 for the first candidate, -1 for the second and zero for a random tie. '
                           b'All case indices in the report are one-based. This archive contains simulations only.')
    for name in ('cross_lab.html','cross_lab.json'):
        (folder/name).write_bytes(files[name])
    with ZipFile(folder/'cross_lab.zip','w',ZIP_DEFLATED) as z:
        for name,raw in files.items():
            z.writestr(name,raw)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,default=Path('cross-lab-output'))
    parser.add_argument('--replay',type=Path)
    args = parser.parse_args()
    if args.replay:
        print('Verified',replay(json.loads(args.replay.read_bytes())),'directed comparisons.')
    else:
        archive = run(args.out)
        export(args.out,archive)
        for item in archive['result']['comparisons']:
            print(item['source'],item['target'],item['verdict'],item['adjustedP'])
