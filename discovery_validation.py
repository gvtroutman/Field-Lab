"""Bounded, simulation-only challenges for the novelty queue."""
from fractions import Fraction
from html import escape
from itertools import combinations
import json
import math
from pathlib import Path

from cross_lab import digest
from equation_search import predict

TOL = 1e-9
RIVALS = {
    'thermal': 'Perfect base contact keeps each fin at base temperature. Only exposed area matters.',
    'network': 'Each chord costs the same as a span-two chord regardless of its length.',
}
CHORDS = [(a,b) for a,b in combinations(range(12),2) if 1<b-a<11]


def thermal(v,h):
    """Relax one-cell temperatures locally, then measure flux at the base."""
    t = [0.]*12
    for _ in range(500):
        new = []
        for i,on in enumerate(v):
            near = [j for j in (i-1,i+1) if 0<=j<12 and v[j]]
            new.append((1+sum(t[j] for j in near))/(1+len(near)+h*(3-len(near))) if on else 0.)
        if max(abs(a-b) for a,b in zip(new,t)) < 1e-14:
            return sum(1-x if on else h for on,x in zip(v,new))/(12+sum(v))
        t = new
    raise ArithmeticError('Heat relaxation did not converge.')


def network(v,failed):
    """Bitset transitive closure after each outage, using Cartesian chord lengths."""
    edges = [(i,(i+1)%12) for i in range(12)]+[e for e,on in zip(CHORDS,v,strict=True) if on]
    xy = [(math.cos(i*math.pi/6),math.sin(i*math.pi/6)) for i in range(12)]
    total = pairs = 0
    for outage in combinations(range(12),failed):
        reach = [0 if i in outage else 1<<i for i in range(12)]
        for i,j in edges:
            if i not in outage and j not in outage:
                reach[i] |= 1<<j
                reach[j] |= 1<<i
        for k in range(12):
            for i in range(12):
                if reach[i] & (1<<k):
                    reach[i] |= reach[k]
        pairs += sum(x.bit_count()-1 for x in reach if x)
        total += (12-failed)*(11-failed)
    return pairs/total - sum(math.dist(xy[i],xy[j]) for i,j in edges)/100


def designs(name):
    if name=='thermal':
        for h in (1/12,1/6,1/4):
            for count in (2,3,4):
                yield [int(i in range(1,2*count,2)) for i in range(12)],h,False
        yield [0,1,1,1]+[0]*8,1/12,True
    else:
        for span in (2,5):
            for count in (3,4,5):
                yield chords(span,count),1,False
        yield chords(5,4),2,True


def chords(span,count):
    chosen = {tuple(sorted((i,(i+span)%12))) for i in range(4,4+count)}
    return [int(e in chosen) for e in CHORDS]


def prepare(agenda,name,claims):
    job = next(j for j in agenda['jobs'] if j['id']==claims[0]['job'])
    model = job['plan']['search']['leaders'][0]['model']
    used = set()
    for j in agenda['jobs']:
        if j['name']!=name:
            continue
        p = j['plan']
        used.update((tuple(c['design']),c['setting']) for c in p.get('checks',[]))
        used.update((tuple(v),x) for v in p.get('candidates',[]) for x in p.get('settings',[]))
    cases = []
    for v,x,probe in designs(name):
        if (tuple(v),x) in used:
            return None
        n = sum(v)
        if name=='thermal':
            features = [n,x]
            rival = x*n/(12+n)
        else:
            spans = [min(b-a,12-b+a) for (a,b),on in zip(CHORDS,v) if on]
            features = [sum(spans),sum(2*math.sin(math.pi*s/12) for s in spans)]
            rival = -n/100
        cases.append(dict(design=v,setting=x,features=features,probe=probe,
                          prediction=round(predict(model,features),13),rival=round(rival,13)))
    tests = {}
    for search in agenda['theoremSearch']['modules'].get(name,{}).get('searches',[]):
        axis = search['axis']
        for branch in search['branches']:
            groups = []
            for start in range(0,len(cases)-1,3):
                ids = list(range(start,start+3))
                if name=='thermal' and axis==1:
                    ids = [start//3+i for i in (0,3,6)]
                values = [cases[i]['features'][axis] for i in ids]
                if not math.isclose(values[2]-values[1],values[1]-values[0],abs_tol=TOL) or values[1]<=values[0]:
                    raise ValueError('Unequal validation steps.')
                if branch['region']!='all':
                    delta = cases[start]['features'][1-axis]-float(Fraction(search['cut']))
                    if branch['region']!=('at' if delta==0 else 'above' if delta>0 else 'below'):
                        continue
                groups.append(ids)
            tests[branch['claim']] = dict(groups=groups,order=search['order'],sign=branch['sign'])
    return dict(module=name,job=job['id'],rival=RIVALS[name],tolerance=TOL,cases=cases,tests=tests,
                claims=[dict(id=r['id'],lemma=r['lemma'],claim=r['claim']) for r in claims],
                cost=len(cases)+len({c['setting'] for c in cases}))


def evaluate(plan):
    name = plan['module']
    solve = thermal if name=='thermal' else network
    controls, rows = {}, []
    tol = plan['tolerance']
    for c in plan['cases']:
        x,v = c['setting'],c['design']
        if x not in controls:
            controls[x] = solve([0]*len(v),x)
        score = solve(v,x)
        y = score-controls[x]
        if not math.isfinite(y):
            raise ArithmeticError('Non-finite simulation.')
        rows.append(dict(score=round(score,13),control=round(controls[x],13),margin=round(y,13),
                         error=round(abs(y-c['prediction']),13),rivalError=round(abs(y-c['rival']),13)))
    primary = [r for r,c in zip(rows,plan['cases']) if not c['probe']]
    matched = all(r['error']<=tol for r in primary)
    separated = any(r['rivalError']>tol for r in primary)
    outcomes = []
    for claim in plan['claims']:
        differences = []
        if claim['lemma']=='equation':
            passed = matched
        else:
            test = plan['tests'][claim['lemma']]
            for ids in test['groups']:
                values = [rows[i]['margin'] for i in ids]
                for _ in range(test['order']):
                    values = [round(b-a,13) for a,b in zip(values,values[1:])]
                differences.extend(values)
            passed = bool(differences) and all((0 if abs(d)<=tol else 1 if d>0 else -1)==test['sign']
                                               for d in differences)
        outcomes.append(dict(id=claim['id'],passed=passed,differences=differences))
    supported = matched and separated and all(o['passed'] for o in outcomes)
    if not supported:
        decision = 'Investigate a mismatch or an indistinguishable rival before advancing.'
    elif name=='thermal':
        decision = ('Physical test candidate. Equipment pending. Compare a flat plate with 2, 3 and 4 isolated fins. '
                    'Calibrate the mapping to model conductance before choosing settings. Randomize repeated runs '
                    'and measure normalized heat flow at matched conditions. Test for decreasing increments across '
                    'three equally spaced conductances. Record ambient conditions and measurement uncertainty.')
    else:
        decision = 'Computational replication only. The length cost is a scoring assumption.'
    return dict(rows=rows,outcomes=outcomes,matched=matched,rivalRejected=separated,
                probeFailures=sum(c['probe'] and r['error']>tol for c,r in zip(plan['cases'],rows)),
                physicalCandidate=supported and name=='thermal',decision=decision)


def build(agenda):
    budget = agenda['policy']['budget']-agenda['spent']
    report = dict(spent=0,experiments=[],deferred=[])
    groups = {}
    for r in agenda['novelty']['items']:
        name = r['module']
        if (name not in RIVALS or name in agenda['policy']['disabled'] or r['proof']!='checked'
                or r['verdict']!='Matches within tolerance'
                or r['classification'] not in ('Unresolved','Potentially original')):
            report['deferred'].append(dict(id=r['id'],module=name,reason='Outside the active, checked unresolved models.',verdict=r['verdict']))
        else:
            groups.setdefault(name,[]).append(r)
    for name,claims in groups.items():
        plan = prepare(agenda,name,claims)
        if plan is None or plan['cost']>budget-report['spent']:
            reason = 'Prior design overlap' if plan is None else 'Insufficient remaining budget'
            report['deferred'].extend(dict(id=r['id'],module=name,reason=reason) for r in claims)
            continue
        commitment = digest(plan)
        result = evaluate(plan)
        report['spent'] += plan['cost']
        report['experiments'].append(dict(plan=plan,planSHA256=commitment,result=result))
    return report


def validate(agenda):
    if digest(build(agenda))!=digest(agenda['validation']):
        raise ValueError('Changed discovery validation plan or result.')


def panel(report):
    out = ['<h2>Discovery validation</h2>',
           f"<p>{report['spent']} evaluations used from the remaining director budget. {len(report['deferred'])} claims deferred. "
           "These simulations test model predictions. No physical measurements or external replication.</p>"]
    for exp in report['experiments']:
        p,r = exp['plan'],exp['result']
        out.append(f"<h3>{escape(p['module'].title())} &middot; {sum(o['passed'] for o in r['outcomes'])} of {len(p['claims'])} claims matched</h3>")
        out.append('<p>'+escape(r['decision'])+'</p><p>Rival &middot; '+escape(p['rival'])+
                   (' Rejected in the model.' if r['rivalRejected'] else ' Still viable.')+
                   f" {r['probeFailures']} out-of-scope prediction failures.</p>")
        out.append('<details><summary>Predictions and independent calculations</summary>')
        for c,o in zip(p['claims'],r['outcomes']):
            out.append('<p>'+('Matched' if o['passed'] else 'Check needed')+' &middot; '+escape(c['claim'])+
                       ' '+escape(str(o['differences']) if o['differences'] else '')+'</p>')
        out.append('<table><tr><th>Active cells or chords</th><th>Setting</th><th>Forecast</th><th>Rival</th><th>Simulated difference</th></tr>')
        for c,row in zip(p['cases'],r['rows']):
            active = [i for i,on in enumerate(c['design']) if on]
            if p['module']=='network':
                active = [CHORDS[i] for i in active]
            out.append('<tr><td>'+('Boundary probe ' if c['probe'] else '')+str(active)+'</td>'+
                       ''.join(f'<td>{x:.7g}</td>' for x in (c['setting'],c['prediction'],c['rival'],row['margin']))+'</tr>')
        out.append('</table><p>Absolute tolerance '+str(p['tolerance'])+'</p></details>')
    for row in report['deferred']:
        out.append('<p>'+escape(row['module']+' / '+row['reason']+' '+row.get('verdict',''))+'</p>')
    return ''.join(out)


def page(report):
    return ('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            '<title>qwxrk lab | Discovery validation</title><style>body{max-width:60rem;margin:3rem auto;padding:0 1rem;'
            'font:16px/1.55 system-ui;color:#193533;background:#f5f8f7}details{background:white;padding:1rem;overflow:auto}'
            'summary,h3{color:#086a5e}summary{cursor:pointer}td,th{padding:.5rem;text-align:left;border-bottom:1px solid #ccc}'
            '</style>qwxrk lab &middot; Phase 32'+panel(report))


if __name__=='__main__':
    def read(name):
        return json.loads(Path(name+'.json').read_bytes())
    agenda = read('director')
    validate(agenda)
    if digest(agenda['validation'])!=read('challenges')['validationSHA256'] or read('validation')!=agenda['validation']:
        raise ValueError('Discovery validation commitment changed.')
    print('Reproduced',len(agenda['validation']['experiments']),'simulation experiments.')
