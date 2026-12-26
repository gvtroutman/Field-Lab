"""Select extensions on Phase 34 misses, then test on disjoint sizes."""
from html import escape
from itertools import combinations
import json
import math
from pathlib import Path
from statistics import fmean

import numpy as np

from cross_lab import digest
import theory_generalization as parent

RULES = {
    'thermal': {
        'uniform': 'Use a common temperature for every occupied cell.',
        'columns': 'Retain vertical heat transfer but ignore lateral flow between columns.',
        'layers': 'Eliminate layers from the top down. Subtract the inverse upper-layer balance matrix '
                  'at its supporting columns, then solve the bottom layer for base flux.',
    },
    'network': {
        'additive': 'Count the restored pairs for each surviving chord separately.',
        'direct': 'Count each directly bridged pair of surviving arcs once.',
        'components': 'Merge arcs linked by surviving chords. Each merge restores the product of the '
                      'two component sizes in pairs. Average the recovered fraction over all outage sets '
                      'and subtract 0.01 times extra length.',
    },
}


def thermal(v,h,rule,trace=None):
    """Temperature balance with one unit link below each cell."""
    if not any(v):
        return 0.
    # For weak cooling, use exposed-face losses instead of subtracting nearly equal temperatures.
    losses = [] if rule=="layers" and h<1e-6 else None
    upper = []
    exposed = 0
    for level in reversed(range(max(v))):
        cols = [i for i,height in enumerate(v) if height>level]
        pos = {col:i for i,col in enumerate(cols)}
        a = np.zeros((len(cols),len(cols)))
        exposure = []
        for i,col in enumerate(cols):
            faces = int(col not in upper)
            a[i,i] = 1+int(col in upper)
            for other in (col-1,col+1):
                if other not in pos:
                    faces += 1
                elif rule=='layers':
                    a[i,i] += 1
                    a[i,pos[other]] = -1
            exposure.append(faces)
            exposed += faces
            a[i,i] += h*faces
        if upper and rule!='uniform':
            ids = [pos[j] for j in upper]
            a[np.ix_(ids,ids)] -= np.linalg.solve(previous,np.eye(len(ids)))
        if trace is not None:
            trace.append(dict(level=level,columns=cols,matrix=a.tolist()))
        if losses is not None:
            losses.append((a,cols,exposure))
        previous,upper = a,cols
    k = len(upper)
    if rule=='uniform':
        flux = k*h*exposed/(k+h*exposed)
    else:
        temperatures = np.linalg.solve(previous,np.ones(k))
        if trace is not None:
            trace.append(dict(bottom=temperatures.tolist()))
        if losses is not None:
            # Recover upper temperatures from the stored reduced systems.
            terms = [-k,-sum(v)]
            below = None
            for block,columns,faces in reversed(losses):
                if below is not None:
                    temperatures = np.linalg.solve(block,[below[j] for j in columns])
                below = dict(zip(columns,temperatures))
                terms.extend(x*f for x,f in zip(temperatures,faces))
            return h*math.fsum(terms)/(len(v)+sum(v))
        flux = k-float(temperatures.sum())
    return (flux+h*v.count(0))/(len(v)+sum(v))-h


def network(n,edges,ratio,failed,rule,trace=None):
    """Contract each surviving cyclic run before counting cross-run pairs."""
    restored = 0
    for cuts in combinations(range(n),failed):
        labels = [-1]*n
        sizes = []
        for a,b in zip(cuts,cuts[1:]+(cuts[0]+n,)):
            for i in range(a+1,b):
                labels[i%n] = len(sizes)
            sizes.append(b-a-1)
        if trace is not None:
            merges = []
            initial = [list(cuts),labels.copy(),sizes.copy(),merges]
            before = restored
        seen = set()
        for index,(u,v) in enumerate(edges):
            i,j = labels[u],labels[v]
            if i<0 or j<0 or i==j:
                continue
            if rule=='direct':
                pair = min(i,j),max(i,j)
                if pair in seen:
                    continue
                seen.add(pair)
            restored += sizes[i]*sizes[j]
            if rule=='components':
                if trace is not None:
                    merges.append([index,i,j,sizes[i],sizes[j]])
                sizes[i] += sizes[j]
                labels = [i if x==j else x for x in labels]
        if trace is not None:
            trace.append(initial+[labels,restored-before])
    cost = parent.ring_prediction(n,edges,ratio,1)
    if trace is not None:
        trace.append(dict(restored=restored,cost=cost))
    return cost+restored/(math.comb(n,failed)*math.comb(n-failed,2))


def predict(c,rule):
    if 'ratio' in c:
        y = network(c['size'],c['design'],c['ratio'],c['setting'],rule)
    else:
        y = thermal(c['design'],c['setting'],rule)
    return round(y,12)


def designs(name):
    for n in (10,15,20):
        if name=='thermal':
            for pattern in ([1,1,0,1],[2,1,2,0],[0,3,2,1,0],[5,4,0,2,3,1]):
                v = [pattern[i%len(pattern)] for i in range(n)]
                for h in (.025,.41):
                    yield dict(size=n,design=v,setting=h,original=max(v)==1,
                               baseline=round(parent.fin_prediction(v,h),12))
        else:
            for edges in ([[i,i+3] for i in range(n-3) if i%2==0],
                          [[0,n//2],[1,n-2],[2,n//2+1],[3,n-1]]):
                for x in (2,3,4,5):
                    yield dict(size=n,design=edges,ratio=.72,setting=x,original=x==2,
                               baseline=round(parent.ring_prediction(n,edges,.72,x),12))


def prepare(exp):
    p,r = exp['plan'],exp['result']
    name = p['module']
    pairs = list(zip(p['cases'],r['rows'],strict=True))
    failed = [i for i,(c,row) in enumerate(pairs) if c['probe'] and not row['matched']]
    if not failed:
        return None
    candidates = []
    for rule,description in RULES[name].items():
        forecasts = [predict(pairs[i][0],rule) for i in failed]
        mae = fmean(abs(y-pairs[i][1]['observed']) for y,i in zip(forecasts,failed))
        candidates.append(dict(rule=rule,description=description,forecasts=forecasts,mae=round(mae,12)))
    selected = min(candidates,key=lambda c:c['mae'])['rule']
    # Do not use compatibility or test errors to reselect a rule.
    checks = []
    for i,(c,row) in enumerate(pairs):
        y = predict(c,selected)
        checks.append(dict(index=i,training=i in failed,observed=row['observed'],prediction=y,
                           error=round(abs(y-row['observed']),12)))
    cases = list(designs(name))
    if {c['size'] for c in cases} & {c['size'] for c in p['cases']}:
        raise ValueError('Expansion test sizes overlap the parent experiment.')
    for c in cases:
        c['prediction'] = predict(c,selected)
    return dict(module=name,parent=exp['id'],parentResult=digest(r),training=failed,candidates=candidates,
                selected=selected,checks=checks,cases=cases,tolerance=p['tolerance'],
                cost=len(cases)+len({parent.control_key(c) for c in cases}))


def evaluate(plan):
    controls,rows = {},[]
    tol = plan['tolerance']
    for c in plan['cases']:
        key = parent.control_key(c)
        n,x,ratio = key
        if ratio is None:
            if key not in controls:
                controls[key] = parent.fin_score([0]*n,x)
            score = parent.fin_score(c['design'],x)
        else:
            if key not in controls:
                controls[key] = parent.ring_score(n,[],ratio,x)
            score = parent.ring_score(n,c['design'],ratio,x)
        y = score-controls[key]
        if not math.isfinite(y):
            raise ArithmeticError('Invalid reference score.')
        rows.append(dict(score=round(score,12),control=round(controls[key],12),observed=round(y,12),
                         error=round(abs(y-c['prediction']),12),baselineError=round(abs(y-c['baseline']),12)))
    new = [r for c,r in zip(plan['cases'],rows) if not c['original']]
    old_mae = fmean(r['baselineError'] for r in new)
    mae = fmean(r['error'] for r in new)
    prior_misses = [c['index'] for c in plan['checks'] if c['error']>tol]
    misses = [i for i,r in enumerate(rows) if r['error']>tol]
    passed = not prior_misses and not misses and old_mae-mae>tol
    return dict(rows=rows,priorMisses=prior_misses,misses=misses,expandedCount=len(new),
                baselineMAE=old_mae,expandedMAE=mae,
                verdict='Supported on sampled simulations' if passed else 'Expansion unsuccessful')


def build(agenda):
    remaining = agenda['policy']['budget']-agenda['spent']-sum(
        agenda[k]['spent'] for k in ('validation','refinement','generalization'))
    report = dict(spent=0,experiments=[],deferred=[])
    for exp in agenda['generalization']['experiments']:
        p = exp['plan']
        name = p['module']
        if digest(p)!=exp['id']:
            raise ValueError('Changed generalization plan.')
        reason = None
        if (name not in RULES or name in agenda['policy']['disabled']
                or exp['result']['verdict']!='Matched sampled extensions'):
            reason = 'Disabled or unsupported parent.'
        else:
            plan = prepare(exp)
            if plan is None:
                reason = 'No failed boundary probes.'
            elif plan['cost']>remaining-report['spent']:
                reason = 'Insufficient remaining budget.'
        if reason:
            report['deferred'].append(dict(module=name,parent=exp['id'],reason=reason))
            continue
        key = digest(plan)
        result = evaluate(plan)
        report['experiments'].append(dict(id=key,plan=plan,result=result))
        report['spent'] += plan['cost']
    return report


def validate(agenda):
    if digest(build(agenda))!=digest(agenda['expansion']):
        raise ValueError('Changed expansion lineage, selection or scores.')


def panel(report):
    out = ['<h2>Autonomous theory expansion</h2>',
           f"<p>{report['spent']} evaluations including controls. Earlier misses select the rule. "
           "Only the new sizes are held out. These are simulations with the same underlying assumptions.</p>"]
    for exp in report['experiments']:
        p,r = exp['plan'],exp['result']
        out.append('<h3>'+escape(p['module'].title()+' / '+r['verdict'])+'</h3><p>'+
                   escape(RULES[p['module']][p['selected']])+'</p>')
        out.append(f"<p>{len(p['training'])} training failures. {len(r['priorMisses'])} remaining misses across "
                   f"{len(p['checks'])} earlier cases. {len(r['misses'])} misses across {len(r['rows'])} new cases.</p>"
                   f"<p>Mean absolute error on {r['expandedCount']} new extended cases &middot; "
                   f"{r['baselineMAE']:.6g} to {r['expandedMAE']:.6g}. Absolute tolerance {p['tolerance']}.</p>")
        out.append('<details><summary>Alternative explanations and test predictions</summary>')
        for candidate in p['candidates']:
            out.append('<p>'+escape(candidate['description'])+f" Training error {candidate['mae']:.6g}.</p>")
        out.append('<table><tr><th>Size</th><th>Heights or chords</th><th>h or outages</th><th>Parent</th>'
                   '<th>Expansion</th><th>Simulation</th><th>Error</th></tr>')
        for c,row in zip(p['cases'],r['rows']):
            out.append(f"<tr><td>{c['size']}</td><td>"+('Original / ' if c['original'] else '')+escape(str(c['design']))+
                       f"</td><td>{c['setting']}</td><td>{c['baseline']:.6g}</td><td>{c['prediction']:.6g}</td>"
                       f"<td>{row['observed']:.6g}</td><td>{row['error']:.4g}</td></tr>")
        out.append('</table><p>Parent plan &middot; '+p['parent']+'</p><p>Expansion plan &middot; '+exp['id']+'</p></details>')
    for d in report['deferred']:
        out.append('<p>'+escape(d['module']+' / '+d['reason'])+'</p>')
    return ''.join(out)


def page(report):
    return ('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            '<title>qwxrk lab | Theory expansion</title><style>body{max-width:64rem;margin:3rem auto;padding:0 1rem;'
            'font:16px/1.55 system-ui;color:#193533;background:#f5f8f7;overflow-wrap:anywhere}details{background:white;padding:1rem;overflow:auto}'
            'summary,h3{color:#086a5e}summary{cursor:pointer}table{width:100%;border-collapse:collapse;background:white;margin-bottom:1rem}'
            'td,th{padding:.5rem;text-align:left;border-bottom:1px solid #ccc}th{background:#deeee9}'
            '</style>qwxrk lab &middot; Phase 35'+panel(report))


if __name__=='__main__':
    def read(name):
        return json.loads(Path(name+'.json').read_bytes())
    agenda = read('director')
    parent.validate(agenda)
    validate(agenda)
    if digest(agenda['expansion'])!=read('challenges')['expansionSHA256'] or read('expansion')!=agenda['expansion']:
        raise ValueError('Theory expansion commitment changed.')
    print('Reproduced',len(agenda['expansion']['experiments']),'theory expansions.')
