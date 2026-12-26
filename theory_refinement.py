"""Failure-driven extensions of score laws. No measurements or external evidence."""
from html import escape
from itertools import combinations, groupby
import json
import math
from pathlib import Path
from statistics import fmean

from cross_lab import digest
from discovery_validation import CHORDS
import equation_search
import reference_solvers
import replicate


RULES = {
    'thermal': {
        'average': 'Replace three exposed faces by the average exposed faces per fin.',
        'local': 'Use each fin’s exposed faces independently, ignoring lateral heat flow.',
        'runs': 'Group touching fins into runs. Within each run use T(i) = 1/(1+h) + C cosh(k(i-mid)), '
                'cosh(k) = (3+h)/2. Set C by (2+2h)T(0) - T(1) = 1. An isolated fin has T = 1/(1+3h). '
                'Add the change in base flux relative to isolated fins, divided by 12+n.',
    },
    'network': {
        'best': 'Add only the recovery from the single most useful chord.',
        'sum': 'Add the recoveries from all chords independently.',
        'union': 'Add the mean fraction of restored pairs. For each pair of failed sites splitting the ring '
                 'into arcs of sizes a and b, add 2ab/90 once if any surviving chord bridges the arcs. '
                 'Average over 66 outages. One outage needs no correction.',
    },
}
SCOPE = {'thermal':'Binary one-cell fins on the 12-column base, including touching runs, h > 0.',
         'network':'12-site ring, one or two uniformly sampled site failures, original length penalty.'}


def heat(rule,v,h):
    sizes = [len(list(group)) for on,group in groupby(v) if on]
    n = sum(sizes)
    if not n or n==len(sizes):
        return 0.
    isolated = 1/(1+3*h)
    if rule=='average':
        total = n/(1+h*(1+2*len(sizes)/n))
    else:
        total = 0.
        for m in sizes:
            if m==1:
                total += isolated
            elif rule=='local':
                total += 2/(1+2*h)+(m-2)/(1+h)
            else:
                k = math.acosh((3+h)/2)
                shape = [math.cosh(k*(i-(m-1)/2)) for i in range(m)]
                c = -h/(1+h)/((2+2*h)*shape[0]-shape[1])
                total += m/(1+h)+c*sum(shape)
    return (n*isolated-total)/(12+n)


def recovery(rule,v,x):
    if x==1:
        return 0.
    edges = [e for e,on in zip(CHORDS,v,strict=True) if on]
    gains = [0.]*len(edges)
    union = 0.
    for a,b in combinations(range(12),2):
        count = b-a-1
        gain = 2*count*(10-count)/(90*66)
        restored = False
        for i,(u,w) in enumerate(edges):
            if a not in (u,w) and b not in (u,w) and (a<u<b)!=(a<w<b):
                gains[i] += gain
                restored = True
        if restored:
            union += gain
    return {'best':max(gains,default=0.),'sum':sum(gains),'union':union}[rule]


def designs(name):
    if name=='thermal':
        for bits in ('110000000000','111100000000','001111100000','111011000010','111111111111','010001001000'):
            for h in (.047,.137,.293):
                yield list(map(int,bits)),h,'11' not in bits
    else:
        for indices in ((0,9,23),(1,13,31,48),(2,6,19,28,41),(3,14,25,36,47,52),
                        (4,7,20,32,44,50,53),(5,10,15,21,26,30,38,46)):
            v = [int(i in indices) for i in range(len(CHORDS))]
            for x in (2,1):
                yield v,x,x==1


def prepare(agenda,exp,failures):
    p = exp['plan']
    name = p['module']
    job = next(j for j in agenda['jobs'] if j['id']==p['job'])
    parent = job['plan']['search']['leaders'][0]
    correction = heat if name=='thermal' else recovery
    candidates = []
    for rule,description in RULES[name].items():
        forecasts = [round(f['prediction']+correction(rule,f['design'],f['setting']),13) for f in failures]
        error = fmean(abs(y-f['observed']) for y,f in zip(forecasts,failures))
        candidates.append(dict(rule=rule,description=description,forecasts=forecasts,mae=round(error,13)))
    chosen = min(candidates,key=lambda c:c['mae'])
    seen = {(tuple(c['design']),c['setting']) for c in p['cases']}
    for j in agenda['jobs']:
        if j['name']==name:
            q = j['plan']
            seen.update((tuple(c['design']),c['setting']) for c in q.get('checks',[]))
            seen.update((tuple(v),x) for v in q.get('candidates',[]) for x in q.get('settings',[]))
    cases = []
    for v,x,original in designs(name):
        if (tuple(v),x) in seen:
            continue
        seen.add((tuple(v),x))
        baseline = equation_search.predict(parent['model'],equation_search.inputs(name,v,x))
        revised = baseline+correction(chosen['rule'],v,x)
        cases.append(dict(design=v,setting=x,original=original,parent=round(baseline,13),revised=round(revised,13)))
    return dict(module=name,parentJob=p['job'],equation=parent['equation'],sourcePlan=digest(p),
                sourceResult=digest(exp['result']),failures=failures,candidates=candidates,selected=chosen['rule'],
                scope=SCOPE[name],tolerance=p['tolerance'],cases=cases,cost=len(cases)+len({c['setting'] for c in cases}))


def evaluate(plan):
    name = plan['module']
    def solve(v,x):
        if name=='thermal':
            return float(reference_solvers.fin(v,x))
        return replicate.network(reference_solvers.decode(name,v),x)
    controls, rows = {}, []
    for case in plan['cases']:
        v,x = case['design'],case['setting']
        if x not in controls:
            controls[x] = solve([0]*len(v),x)
        score = solve(v,x)
        y = score-controls[x]
        if not math.isfinite(y):
            raise ArithmeticError('Non-finite refinement score.')
        rows.append(dict(score=round(score,13),control=round(controls[x],13),observed=round(y,13),
                         parentError=round(abs(y-case['parent']),13),error=round(abs(y-case['revised']),13)))
    extension = [r for c,r in zip(plan['cases'],rows) if not c['original']]
    old = fmean(r['parentError'] for r in extension)
    new = fmean(r['error'] for r in extension)
    misses = [i for i,r in enumerate(rows) if r['error']>plan['tolerance']]
    supported = not misses and old-new>plan['tolerance']
    return dict(rows=rows,parentMAE=old,revisedMAE=new,misses=misses,extensionCount=len(extension),
                verdict='Supported in simulation' if supported else 'Retain as unsuccessful revision')


def build(agenda):
    remaining = agenda['policy']['budget']-agenda['spent']-agenda['validation']['spent']
    report = dict(spent=0,revisions=[],deferred=[])
    for exp in agenda['validation']['experiments']:
        p = exp['plan']
        name = p['module']
        failures = [dict(c,observed=r['margin'],error=r['error']) for c,r in zip(p['cases'],exp['result']['rows'],strict=True)
                    if c['probe'] and r['error']>p['tolerance']]
        if not failures:
            continue
        reason = None
        if name not in RULES or name in agenda['policy']['disabled'] or not exp['result']['matched']:
            reason = 'Requires an enabled model with matching original predictions.'
        else:
            plan = prepare(agenda,exp,failures)
            if not all(sum(c['original']==flag for c in plan['cases'])>=3 for flag in (True,False)):
                reason = 'Too few unused cases.'
            elif plan['cost']>remaining-report['spent']:
                reason = 'Insufficient remaining budget.'
        if reason:
            report['deferred'].append(dict(module=name,sourcePlan=digest(p),reason=reason))
            continue
        key = digest(plan)
        result = evaluate(plan)
        report['revisions'].append(dict(plan=plan,id=key,result=result))
        report['spent'] += plan['cost']
    return report


def validate(agenda):
    if digest(build(agenda))!=digest(agenda['refinement']):
        raise ValueError('Changed theory refinement lineage, forecasts or results.')


def panel(report):
    out = ['<h2>Autonomous theory refinement</h2>',
           f"<p>{len(report['revisions'])} revisions &middot; {report['spent']} evaluations. "
           "Selection uses failed boundary probes only. New simulations cannot establish physical validity or originality.</p>"]
    for rev in report['revisions']:
        p,r = rev['plan'],rev['result']
        n = r['extensionCount']
        out.append('<h3>'+escape(p['module'].title()+' / '+r['verdict'])+'</h3><p>'+escape(p['scope'])+'</p>')
        out.append('<p>Parent &middot; '+escape(p['equation'])+'</p><p>'+escape(RULES[p['module']][p['selected']])+'</p>')
        out.append(f"<p>Mean absolute error on {n} new boundary cases &middot; {r['parentMAE']:.6g} to {r['revisedMAE']:.6g}. "
                   f"{len(r['rows'])-n} original-scope checks. {len(r['misses'])} total misses at {p['tolerance']} tolerance.</p>")
        out.append('<details><summary>Failed predictions, alternatives and locked tests</summary>')
        for f in p['failures']:
            out.append(f"<p>Failed forecast {f['prediction']:.7g} &middot; simulated difference {f['observed']:.7g}</p>")
        for c in p['candidates']:
            out.append('<p>'+escape(c['rule'])+f" &middot; probe error {c['mae']:.6g} &middot; "+escape(c['description'])+'</p>')
        out.append('<table><tr><th>Scope</th><th>Fin positions or chords</th><th>Setting</th><th>Parent</th><th>Revision</th><th>Simulation</th></tr>')
        for c,row in zip(p['cases'],r['rows']):
            active = [i for i,on in enumerate(c['design']) if on]
            if p['module']=='network':
                active = [CHORDS[i] for i in active]
            out.append('<tr><td>'+('Original' if c['original'] else 'Extended')+'</td><td>'+str(active)+'</td>'+
                       ''.join(f'<td>{x:.7g}</td>' for x in (c['setting'],c['parent'],c['revised'],row['observed']))+'</tr>')
        out.append('</table><p>Equation job &middot; '+p['parentJob']+'<br>Validation plan &middot; '+p['sourcePlan']+
                   '<br>Revision &middot; '+rev['id']+'</p></details>')
    for d in report['deferred']:
        out.append('<p>'+escape(d['module']+' / '+d['reason'])+'</p>')
    return ''.join(out)


def page(report):
    return ('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            '<title>qwxrk lab | Theory refinement</title><style>body{max-width:60rem;margin:3rem auto;padding:0 1rem;'
            'font:16px/1.55 system-ui;color:#193533;background:#f5f8f7;overflow-wrap:anywhere}details{background:white;padding:1rem;overflow:auto}'
            'summary,h3{color:#086a5e}summary{cursor:pointer}td,th{padding:.5rem;text-align:left;border-bottom:1px solid #ccc}'
            '</style>qwxrk lab &middot; Phase 33'+panel(report))


if __name__=='__main__':
    import discovery_validation
    def read(name):
        return json.loads(Path(name+'.json').read_bytes())
    agenda = read('director')
    discovery_validation.validate(agenda)
    validate(agenda)
    if digest(agenda['refinement'])!=read('challenges')['refinementSHA256'] or read('refinement')!=agenda['refinement']:
        raise ValueError('Theory refinement commitment changed.')
    print('Reproduced',len(agenda['refinement']['revisions']),'theory revisions.')
