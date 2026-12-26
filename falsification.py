"""Bounded attempts to falsify a strict score advantage over a matched control."""
import argparse
from functools import lru_cache
from hashlib import sha256
from html import escape
from itertools import combinations
import json
import math
from pathlib import Path
from statistics import fmean
from zipfile import ZipFile

import numpy as np

import reference_solvers
import research
import sensitivity
import solver_bench

EPS = 1e-8
RANGES = {'thermal':(.005,.64), 'water':(.5,65.), 'acoustic':(.05,2.)}
SCOPE = {
    'thermal':'Surface conductance from 0.005 to 0.64, plus one-cell changes to individual fin heights at nominal conductance.',
    'water':'Channel capacity from 0.5 to 65 under uniform rain, plus localized rainfall at capacities 20 and 35.',
    'network':'Every combination of one to five failed sites. Mean scores and specific outages are separate claims.',
    'acoustic':'Normalized resistance from 0.05 to 2. Frequency band and cavity geometry stay fixed.',
    'lattice':'Distributed load and each of four top sites. Linear pin-jointed truss assumptions still apply.',
    'emergence':'Existing test grids plus 32 deterministic additional grid seeds. The activity objective stays fixed.'
}


def digest(value):
    return sha256(json.dumps(value,sort_keys=True,allow_nan=False).encode()).hexdigest()


def checked(values):
    if len(values)<2 or not all(math.isfinite(x) for x in values) or max(values)-min(values)>EPS:
        raise ArithmeticError('Independent solvers disagree or returned invalid scores.')
    return values


def evaluate(setting, candidate, control):
    try:
        a,b = checked(candidate()),checked(control())
        margin = a[0]-b[0]
        low,high = min(a)-max(b),max(a)-min(b)
        status = 'win' if low>EPS else 'loss' if high < -EPS else 'tie'
        return dict(setting=setting,candidate=a,control=b,margin=margin,status=status)
    except (ArithmeticError,ValueError,np.linalg.LinAlgError) as exc:
        return dict(setting=setting,status='unresolved',reason=str(exc))


def summarize(rows):
    valid = [r for r in rows if 'margin' in r]
    counts = {s:sum(r['status']==s for r in rows) for s in ('win','tie','loss','unresolved')}
    return dict(counts=counts,worst=min(valid,key=lambda x:x['margin'],default=None),rows=rows)


def sweep(name,design,baseline,solve):
    param,_,panel,nominal,_ = sensitivity.PANELS[name]
    if name in RANGES:
        low,high = RANGES[name]
        settings = sorted(set(panel) | {low*(high/low)**(i/32) for i in range(33)})
    elif name=='emergence':
        settings = list(panel)+list(range(31200,31232))
    else:
        settings = list(panel)
    trials = {}
    def test(x):
        if x not in trials:
            trials[x] = evaluate(x,lambda:solve(name,design,x),lambda:solve(name,baseline,x))
        return trials[x]
    for x in settings:
        test(x)
    brackets = []
    if name in RANGES:
        for left,right in zip(settings,settings[1:]):
            if {test(left)['status'],test(right)['status']}!={'win','loss'}:
                continue
            for _ in range(16):
                mid = (left+right)/2
                status = test(mid)['status']
                if status in ('tie','unresolved'):
                    break
                if status==test(left)['status']:
                    left = mid
                else:
                    right = mid
            brackets.append([left,right])
    rows = list(trials.values())
    if name in RANGES:
        rows.sort(key=lambda r:r['setting'])
    return dict(summarize(rows),parameter=param,nominal=test(panel[nominal]),brackets=brackets)


def localized(design,capacity,column):
    # Preserve the nominal thirteen units per row. Vectorized vs scalar scatter.
    grid = np.array(design).reshape(10,13)
    flow = np.zeros(13)
    manual = [0.]*13
    for row in grid:
        flow[column] += 13
        flow = np.bincount((np.arange(13)+row).clip(0,12),weights=np.minimum(flow,capacity)*
                           np.where(row,.97,.99),minlength=13)
        new = [0.]*13
        for j,step in enumerate(row):
            new[max(0,min(12,j+step))] += min(capacity,manual[j]+13*(j==column))*(.97 if step else .99)
        manual = new
    return [float(flow[5:8].sum()/130),sum(manual[5:8])/130]


def outages(design,count):
    # Explicit pair connectivity via transitive closure and a separate union-find.
    edges = reference_solvers.decode('network',design)['view']
    length = sum(2*math.sin(math.pi*abs(i-j)/12) for i,j in edges)
    cases = list(combinations(range(12),count))
    reach = np.zeros((len(cases),12,12),bool)
    for i,j in edges:
        reach[:,i,j] = reach[:,j,i] = True
    scores = []
    for k,failed in enumerate(cases):
        reach[k,list(failed),:] = False
        reach[k,:,list(failed)] = False
        parent = list(range(12))
        def root(i):
            while i!=parent[i]:
                i = parent[i]
            return i
        for a,b in edges:
            if a not in failed and b not in failed:
                parent[root(a)] = root(b)
        sizes = [0]*12
        for i in range(12):
            if i not in failed:
                sizes[root(i)] += 1
        scores.append(sum(n*(n-1) for n in sizes))
    for i in range(12):
        reach |= reach[:,:,i,None] & reach[:,None,i,:]
    reach[:,np.arange(12),np.arange(12)] = False
    scale = (12-count)*(11-count)
    return {case:[float(x/scale-length/100),y/scale-length/100]
            for case,x,y in zip(cases,reach.sum(axis=(1,2)),scores)}


def extra(name,design,baseline,solve,panel):
    rows = []
    if name=='network':
        for aggregate in panel['rows']:
            count = aggregate['setting']
            a,b = outages(design,count),outages(baseline,count)
            for key,values in [('candidate',a),('control',b)]:
                if key in aggregate and abs(fmean(v[0] for v in values.values())-aggregate[key][0])>EPS:
                    raise ArithmeticError('Individual outages do not recover the aggregate score.')
            for case in a:
                rows.append(evaluate(list(case),lambda:a[case],lambda:b[case]))
        label = 'Failed site IDs (zero-based)'
    elif name=='water':
        for cap in (20,35):
            for col in range(13):
                rows.append(evaluate(dict(capacity=cap,rainColumn=col),
                                     lambda:localized(design,cap,col),lambda:localized(baseline,cap,col)))
        label = 'Rain column (zero-based), 13 units per row'
    elif name=='thermal':
        for i,h in enumerate(design):
            for step in (-1,1):
                if h==0 or not 0<=h+step<=9:
                    continue
                altered = list(design)
                altered[i] += step
                rows.append(evaluate(dict(column=i,height=h+step,conductance=.08),
                                     lambda:solve(name,tuple(altered),.08),lambda:solve(name,baseline,.08)))
        label = 'Single fin change (zero-based column)'
    else:
        return None
    return dict(summarize(rows),parameter=label)


def run(inputs):
    @lru_cache(maxsize=4096)
    def solve(name,design,x):
        methods = solver_bench.methods(name,design,x)
        return [float(f()) for f in methods.values()]
    modules = {}
    for name,study in sorted(inputs['studies'].items()):
        if name not in SCOPE:
            continue
        label,control,_ = research.CONTROLS[name]
        base = tuple(control)
        cases = []
        for i,row in enumerate(study['cases']):
            design = tuple(sensitivity.design(name,row).tolist())
            panel = sweep(name,design,base,solve)
            nominal = panel['nominal']
            reproduced = ('margin' in nominal and abs(nominal['candidate'][0]-row['score'])<=EPS and
                          abs(nominal['control'][0]-row['check']['baseline'])<=EPS)
            cases.append(dict(rank=i+1,design=list(design),sweep=panel,reproduced=reproduced,
                              stress=extra(name,design,base,solve,panel)))
        modules[name] = dict(scope=SCOPE[name],control=label,baseline=control,cases=cases)
    return dict(version=1,inputSHA256=digest(inputs),tolerance=EPS,modules=modules,
                scoreOrder=dict(sweep=['primary','independent','optional sparseHeat or mixedTruss'],
                                thermal=['primary','independent','sparseHeat'],
                                network=['transitive closure','union-find'],water=['vector scatter','scalar scatter']),
                skipped=sorted(set(inputs['studies'])-set(modules)))


def replay(inputs,stored):
    import external_replay
    current = run(inputs)
    mismatch = next(external_replay.diff(stored,current),None)
    if mismatch is not None:
        raise ValueError('Falsification replay mismatch at '+mismatch)
    return sum(len(m['cases']) for m in current['modules'].values())


def describe(value):
    if value is None:
        return 'distributed'
    if isinstance(value,float):
        return format(value,'.9g')
    return escape(json.dumps(value,ensure_ascii=False))


def lines(section):
    counts = section['counts']
    text = [f"<p><b>{escape(section['parameter'])}</b> · {counts['win']} wins · {counts['tie']} near ties · "
            f"{counts['loss']} losses · {counts['unresolved']} unresolved</p>"]
    if section['worst']:
        r = section['worst']
        text.append(f"<p>Lowest margin at {describe(r['setting'])} · candidate {r['candidate'][0]:.8g} "
                    f"vs control {r['control'][0]:.8g} · difference {r['margin']:+.8g}</p>")
    for left,right in section.get('brackets',[]):
        text.append(f'<p>Opposite outcomes bracketed between {left:.9g} and {right:.9g}.</p>')
    # Compact the enumerated outage records by outage count in the human report.
    if section['rows'] and isinstance(section['rows'][0]['setting'],list):
        for n in range(1,6):
            rows = [r for r in section['rows'] if len(r['setting'])==n]
            lost = [r for r in rows if r['status']=='loss']
            example = ' · example '+describe(lost[0]['setting']) if lost else ''
            text.append(f'<div>{n} failed sites · {len(lost)} losses in {len(rows)} patterns{example}</div>')
    else:
        for status in ('loss','tie','unresolved'):
            settings = [describe(r['setting']) for r in section['rows'] if r['status']==status]
            if settings:
                text.append('<p>'+status.title()+' settings · '+', '.join(settings)+'</p>')
    return ''.join(text)


def panel(report):
    parts = ['<h2>Falsification search</h2><p>Does the archived design strictly beat its control at every tested setting? '
             'A loss refutes that broader claim. Near ties show no clear advantage within 10⁻⁸. '
             'Adaptive samples are not probabilities. A clean sweep covers only the conditions tested.</p>']
    for name,mod in report['modules'].items():
        parts.append('<h3>'+escape(name.title())+' · '+escape(mod['control'])+'</h3><p>'+escape(mod['scope'])+'</p>')
        for case in mod['cases']:
            rows = [case['sweep']]+([case['stress']] if case['stress'] else [])
            counts = {k:sum(r['counts'][k] for r in rows) for k in ('loss','tie','unresolved')}
            verdict = ('Nominal mismatch' if not case['reproduced'] else 'Counterexample found' if counts['loss']
                       else 'Incomplete' if counts['unresolved'] else 'Near tie found' if counts['tie']
                       else 'No counterexample found')
            parts.append(f"<details><summary>Rank {case['rank']} · {verdict}</summary>")
            nominal = case['sweep']['nominal']
            if 'margin' in nominal:
                parts.append(f"<p>Nominal {escape(case['sweep']['parameter'])} {describe(nominal['setting'])} · "
                             f"candidate {nominal['candidate'][0]:.8g} vs control {nominal['control'][0]:.8g}</p>")
            if not case['reproduced']:
                parts.append('<p>Archived nominal scores did not reproduce. Resolve this before interpreting results.</p>')
            parts.append('<h4>Parameter sweep</h4>'+lines(case['sweep']))
            if case['stress']:
                parts.append('<h4>Individual stress conditions</h4>'+lines(case['stress']))
            parts.append('</details>')
    parts.append('<p>Excluded without matched simulation controls · '+escape(', '.join(report['skipped']) or 'none')+
                 '.</p><p>Full paired solver scores and designs are in falsification.json. '
                 'These model tests do not establish physical performance. The search does not change the ranking or maturity.</p>')
    return ''.join(parts)


def page(report):
    return """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Falsification | qwxrk lab</title><style>
body{font:16px/1.55 system-ui;background:#f4f5f1;color:#162e33;max-width:940px;margin:40px auto;padding:0 5%;overflow-wrap:anywhere}
details{background:white;padding:16px;border:1px solid #cfded9;border-radius:10px;margin:8px 0}summary{cursor:pointer;color:#086a5e;font-weight:600}
h2{font-size:32px}h3{margin-top:32px}</style><b>qwxrk lab</b>""" + panel(report) + '<p>Input SHA-256 · '+report['inputSHA256']+'</p></html>'


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path,help='Evidence ZIP or extracted inputs.json')
    parser.add_argument('--out',type=Path,default=Path('falsification-output'))
    parser.add_argument('--verify',type=Path,help='Compare a saved result without overwriting it')
    args = parser.parse_args()
    if args.source.suffix.lower()=='.zip':
        with ZipFile(args.source) as archive:
            raw = archive.read('inputs.json')
            if sha256(raw).hexdigest()!=json.loads(archive.read('SHA256.json'))['inputs.json']:
                raise ValueError('Changed input file.')
            inputs = json.loads(raw)
    else:
        inputs = json.loads(args.source.read_bytes())
    if args.verify:
        print('Replayed',replay(inputs,json.loads(args.verify.read_bytes())),'designs.')
    else:
        result = run(inputs)
        args.out.mkdir(exist_ok=True,parents=True)
        for name,content in [('falsification.json',json.dumps(result,allow_nan=False)),
                             ('falsification.html',page(result))]:
            (args.out/name).write_text(content,encoding='utf8')
        print('Tested',len(result['modules']),'modules.')
