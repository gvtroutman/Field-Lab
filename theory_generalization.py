"""Fixed, out-of-size challenges for supported theory revisions."""
from html import escape
from itertools import combinations
import json
import math
from pathlib import Path

import numpy as np

from cross_lab import digest
from discovery_validation import CHORDS
from theory_refinement import heat

SIZES = (8,16,24,36)
RULES = {'thermal':'runs','network':'union'}
SCOPE = {
    'thermal': 'Replace base width 12 by N in the score normalization. Keep the one-layer run temperatures and unit conductances.',
    'network': 'Use actual chord lengths and average restored pair fractions over all outage pairs on an N-site cycle. Keep the 0.01 length penalty.',
}
PROBE = {
    'thermal': 'Raise alternate occupied columns to two cells. Forecast from their one-layer footprint alone.',
    'network': 'Remove three sites. Extrapolate the two-outage recovery unchanged.',
}


def fin_prediction(v,h):
    footprint = [int(x>0) for x in v]
    n = sum(footprint)
    # Undo the parent normalization before applying the new base width.
    change = heat('runs',footprint,h)*(12+n)
    return (n*h*(1-6*h)/(1+3*h)+change)/(len(v)+n)


def fin_score(v,h):
    """Independent cell balances including vertical neighbors and exposed sides."""
    sites = ((i,j) for i,height in enumerate(v) for j in range(height))
    index = {point:k for k,point in enumerate(sites)}
    m = len(index)
    if not m:
        return h
    a = np.zeros((m,m))
    base = np.zeros(m)
    for (i,j),k in index.items():
        base[k] = j==0
        a[k,k] = base[k]
        for point in ((i-1,j),(i+1,j),(i,j+1),(i,j-1)):
            if point in index:
                a[k,index[point]] = -1
                a[k,k] += 1
            elif point[1]>=0:
                a[k,k] += h
    t = np.linalg.solve(a,base)
    return float((base@(1-t)+v.count(0)*h)/(len(v)+m))


def ring_prediction(n,edges,ratio,failed):
    # Chord lengths by the half-angle identities for an ellipse with axes 1,r.
    length = sum(2*math.sin(math.pi*abs(j-i)/n)*math.hypot(math.sin(math.pi*(i+j)/n),
                 ratio*math.cos(math.pi*(i+j)/n)) for i,j in edges)
    restored = 0
    if failed>=2:
        for a,b in combinations(range(n),2):
            if any(a not in (i,j) and b not in (i,j) and (a<i<b)!=(a<j<b) for i,j in edges):
                left = b-a-1
                restored += left*(n-2-left)
    return restored/(math.comb(n,2)*math.comb(n-2,2))-length/100


def ring_score(n,edges,ratio,failed):
    """Enumerate outages and measure connected pairs by graph traversal."""
    xy = [(math.cos(math.tau*i/n),ratio*math.sin(math.tau*i/n)) for i in range(n)]
    graph = [set() for _ in range(n)]
    length = 0.
    for i,j in [(k,(k+1)%n) for k in range(n)]+edges:
        graph[i].add(j)
        graph[j].add(i)
        length += math.dist(xy[i],xy[j])
    pairs = 0
    sites = set(range(n))
    for outage in combinations(range(n),failed):
        left = sites.difference(outage)
        while left:
            stack = [left.pop()]
            size = 0
            while stack:
                size += 1
                new = graph[stack.pop()] & left
                left -= new
                stack.extend(new)
            pairs += math.comb(size,2)
    return pairs/(math.comb(n,failed)*math.comb(n-failed,2))-length/100


def compatible(plan):
    """Require the size extension to reproduce every archived parent forecast."""
    for c in plan['cases']:
        v,x = c['design'],c['setting']
        if plan['module']=='thermal':
            y = fin_prediction(v,x)
        else:
            y = ring_prediction(12,[e for e,on in zip(CHORDS,v,strict=True) if on],1,x)
        if abs(y-c['revised'])>plan['tolerance']:
            return False
    return bool(plan['cases'])


def cases(name,n):
    if name=='thermal':
        mixed = [int(i%5 in (0,1,3)) for i in range(n)]
        layouts = [('spaced',[int(i%3==1) for i in range(n)]),('mixed',mixed),('solid',[1]*n),
                   ('two layers',[v*(1+(sum(mixed[:i])%2)) for i,v in enumerate(mixed)])]
        for label,v in layouts:
            for h in (.009,.22,1.2):
                yield dict(size=n,layout=label,design=v,setting=h,probe=label=='two layers',
                           prediction=round(fin_prediction(v,h),12))
    else:
        for label,edges in [('fan',[[0,j] for j in range(2,n-1,3)]),
                            ('crossing',[[i,i+n//2] for i in range(0,n//2,2)])]:
            for ratio in (1.,.55):
                for failed in (1,2,3):
                    yield dict(size=n,layout=label,design=edges,ratio=ratio,setting=failed,probe=failed==3,
                               prediction=round(ring_prediction(n,edges,ratio,failed),12))


def control_key(c):
    return c['size'],c['setting'],c.get('ratio')


def prepare(rev):
    p = rev['plan']
    name = p['module']
    tests = [c for n in SIZES for c in cases(name,n)]
    return dict(module=name,revision=rev['id'],resultSHA256=digest(rev['result']),rule=p['selected'],
                scope=SCOPE[name],probe=PROBE[name],tolerance=p['tolerance'],cases=tests,
                cost=len(tests)+len({control_key(c) for c in tests}))


def evaluate(plan):
    controls,rows,groups = {},[],[]
    for c in plan['cases']:
        key = control_key(c)
        n,x,ratio = key
        if ratio is None:
            if key not in controls:
                controls[key] = fin_score([0]*n,x)
            score = fin_score(c['design'],x)
        else:
            if key not in controls:
                controls[key] = ring_score(n,[],ratio,x)
            score = ring_score(n,c['design'],ratio,x)
        margin = score-controls[key]
        if not math.isfinite(margin):
            raise ArithmeticError('Non-finite generalization score.')
        error = abs(margin-c['prediction'])
        rows.append(dict(score=round(score,12),control=round(controls[key],12),observed=round(margin,12),
                         error=round(error,12),matched=error<=plan['tolerance']))
    for n in SIZES:
        for probe in (False,True):
            ids = [i for i,c in enumerate(plan['cases']) if c['size']==n and c['probe']==probe]
            misses = [i for i in ids if not rows[i]['matched']]
            groups.append(dict(size=n,probe=probe,count=len(ids),misses=misses,
                               maxError=max(rows[i]['error'] for i in ids)))
    return dict(rows=rows,groups=groups,verdict='Matched sampled extensions' if
                all(not g['misses'] for g in groups if not g['probe']) else 'Extension contradicted')


def build(agenda):
    remaining = agenda['policy']['budget']-agenda['spent']-agenda['validation']['spent']-agenda['refinement']['spent']
    report = dict(spent=0,experiments=[],deferred=[])
    for rev in agenda['refinement']['revisions']:
        p = rev['plan']
        name = p['module']
        reason = None
        if digest(p)!=rev['id']:
            raise ValueError('Changed parent revision.')
        if name in agenda['policy']['disabled'] or rev['result']['verdict']!='Supported in simulation':
            reason = 'Disabled or unsupported revision.'
        elif name not in RULES or RULES[name]!=p['selected'] or not compatible(p):
            reason = 'No size extension reproduces this parent.'
        else:
            plan = prepare(rev)
            if plan['cost']>remaining-report['spent']:
                reason = 'Insufficient remaining budget.'
        if reason:
            report['deferred'].append(dict(module=name,revision=rev['id'],reason=reason))
            continue
        key = digest(plan)
        report['experiments'].append(dict(id=key,plan=plan,result=evaluate(plan)))
        report['spent'] += plan['cost']
    return report


def validate(agenda):
    if digest(build(agenda))!=digest(agenda['generalization']):
        raise ValueError('Changed generalization plan, simulation results or verdict.')


def panel(report):
    out = ['<h2>Autonomous theory generalization</h2>',
           f"<p>{report['spent']} evaluations including controls. Only sampled simulations are covered. Errors are rounded to 12 decimal places. "
           "Boundary probes are reported separately and cannot establish the full range of validity.</p>"]
    for exp in report['experiments']:
        p,r = exp['plan'],exp['result']
        out.append('<h3>'+escape(p['module'].title()+' / '+r['verdict'])+'</h3><p>'+escape(p['scope'])+
                   '</p><p>Boundary probe &middot; '+escape(p['probe'])+'</p>')
        out.append('<table><tr><th>Size</th><th>Extension matches</th><th>Largest error</th><th>Probe misses</th><th>Largest probe error</th></tr>')
        for g,b in zip(r['groups'][::2],r['groups'][1::2]):
            out.append(f"<tr><td>{g['size']}</td><td>{g['count']-len(g['misses'])}/{g['count']}</td><td>{g['maxError']:.3g}</td>"
                       f"<td>{len(b['misses'])}/{b['count']}</td><td>{b['maxError']:.5g}</td></tr>")
        out.append(f"</table><details><summary>Forecasts and counterexamples at tolerance {p['tolerance']}</summary>"
                   '<table><tr><th>Size</th><th>Layout</th><th>h or outages</th><th>Predicted</th><th>Simulated</th><th>Result</th></tr>')
        for c,row in zip(p['cases'],r['rows']):
            label = c['layout']+(' / ellipse' if c.get('ratio')==.55 else ' / circle' if 'ratio' in c else '')
            out.append(f"<tr><td>{c['size']}</td><td>{escape(label)}</td><td>{c['setting']}</td><td>{c['prediction']:.7g}</td>"
                       f"<td>{row['observed']:.7g}</td><td>"+('Probe / ' if c['probe'] else '')+
                       ('Match' if row['matched'] else 'Miss')+'</td></tr>')
        out.append('</table><p>Parent revision &middot; '+p['revision']+'</p><p>Test plan &middot; '+exp['id']+'</p></details>')
    for d in report['deferred']:
        out.append('<p>'+escape(d['module']+' / '+d['reason'])+'</p>')
    return ''.join(out)


def page(report):
    return ('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            '<title>qwxrk lab | Theory generalization</title><style>body{max-width:64rem;margin:3rem auto;padding:0 1rem;'
            'font:16px/1.55 system-ui;color:#193533;background:#f5f8f7;overflow-wrap:anywhere}details{background:white;padding:1rem;overflow:auto}'
            'summary,h3{color:#086a5e}summary{cursor:pointer}table{width:100%;border-collapse:collapse;background:white;margin-bottom:1rem}'
            'td,th{padding:.5rem;text-align:left;border-bottom:1px solid #ccc}th{background:#deeee9}'
            '@media(max-width:600px){table{font-size:.8rem}td,th{padding:.2rem}}'
            '</style>qwxrk lab &middot; Phase 34'+panel(report))


if __name__=='__main__':
    import theory_refinement
    def read(name):
        return json.loads(Path(name+'.json').read_bytes())
    agenda = read('director')
    theory_refinement.validate(agenda)
    validate(agenda)
    if digest(agenda['generalization'])!=read('challenges')['generalizationSHA256'] or read('generalization')!=agenda['generalization']:
        raise ValueError('Theory generalization commitment changed.')
    print('Reproduced',len(agenda['generalization']['experiments']),'generalization experiments.')
