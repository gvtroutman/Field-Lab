"""Bounded, deterministic stress search over Phase 38 solver traces."""
from fractions import Fraction as Q
from hashlib import sha256
from html import escape
from itertools import combinations
import json
import math
from pathlib import Path
import sys

import numpy as np

from cross_lab import digest
import execution_checks as verify

STEPS = 6
SCALE = (1e-18,1e-10,math.nextafter(1/6,0.),1/6,math.nextafter(1/6,1.),1.,1e10)


def seeds(name):
    if name=='thermal':
        for layout,v in [('isolated',[1,0,1]),('ridge',[2,1,2]),('step',[3,4,2]),
                         ('tower',[18,0,1,0,18]),('wall',[6,6,6,6])]:
            for h in SCALE:
                yield dict(size=len(v),layout=layout,design=v,setting=h)
    else:
        for n in (6,9,12):
            patterns = [('diameter',[[0,n//2]]),
                        ('fan',[[0,j] for j in range(2,n-1)]),
                        ('dense',[[a,b] for a,b in combinations(range(n),2) if 1<b-a<n-1])]
            for layout,edges in patterns:
                for k,ratio in ((1,1.),(n//2,1e-10),(n-2,1.)):
                    yield dict(size=n,layout=layout,setting=k,ratio=ratio,design=edges)


def transform(name,c):
    if name=='thermal':
        return dict(c,design=c['design'][::-1])
    return dict(c,design=[[b,a] for a,b in reversed(c['design'])])


def measure(name,c,trace,tol):
    if 'failure' in trace:
        return dict(status='execution failure',reason=trace['failure'])
    try:
        score = Q(trace['score'])
        events = trace['events']
        lo,hi,stats = (verify.thermal if name=='thermal' else verify.network)(c,events)
        bound = max(abs(score-lo),abs(score-hi))
        status = 'within tolerance'
        if name=='thermal':
            # The full matrix may have different conditioning from these reduced blocks.
            cond = max(float(np.linalg.cond(np.array(ev['matrix']),np.inf)) for ev in events[:-1])
            verify.require(math.isfinite(cond),'Nonfinite condition estimate.')
            stats.update(maxCondition=float(f'{cond:.8g}'),floatFloor=verify.upper(abs(Q(float(lo))-lo)))
        if bound>tol:
            status = 'score exceeds tolerance'
        elif stats['intermediateBound']>tol:
            status = 'intermediate exceeds tolerance'
        elif (score<0<lo or score>0>hi):
            status = 'sign reversed'
        elif score==0 and (lo>0 or hi<0):
            status = 'sign unresolved'
        return dict(status=status,score=float(score),reference=[str(lo),str(hi)],
                    scoreBound=verify.upper(bound),**stats)
    except (ValueError,ArithmeticError,KeyError,TypeError,IndexError,StopIteration,np.linalg.LinAlgError) as exc:
        return dict(status='trace discrepancy',reason=str(exc))


def run(name,source,files,read):
    tol = source['tolerance']
    trials = []
    def trial(c,stage,parents):
        index = len(trials)
        path = f'stress/{name}_{index:03}.json'
        plan = dict(case=c,stage=stage,parents=parents)
        key = digest(plan)
        if read is None:
            try:
                trace = verify.capture(name,c)
                raw = json.dumps(trace,separators=(',',':'),allow_nan=False).encode()
            except (ValueError,ArithmeticError,np.linalg.LinAlgError) as exc:
                trace = dict(failure=str(exc))
                raw = json.dumps(trace).encode()
            files[path] = raw
        else:
            raw = read(path)
            trace = json.loads(raw)
        outcome = measure(name,c,trace,tol)
        if stage=='symmetry' and 'score' in outcome:
            other = trials[parents[0]]['result']
            if 'score' in other:
                outcome['symmetryError'] = abs(outcome['score']-other['score'])
                if outcome['symmetryError']>tol:
                    outcome['status'] = 'symmetry violation'
        trials.append(dict(plan=plan,id=key,file=path,sha256=sha256(raw).hexdigest(),result=outcome))
        return index

    by_layout = {}
    for c in seeds(name):
        i = trial(c,'screen',[])
        by_layout.setdefault(c['layout'],[]).append(i)
        flipped = transform(name,c)
        if flipped!=c:
            trial(flipped,'symmetry',[i])
    if name=='thermal':
        # Refine one observed pass/fail bracket per geometry. Error need not be monotone.
        for indices in by_layout.values():
            a,b = indices[-2:]
            def exceeds(i):
                r = trials[i]['result']
                return max(r.get('scoreBound',0),r.get('intermediateBound',0))>tol
            if exceeds(a) or not exceeds(b):
                continue
            for _ in range(STEPS):
                left = trials[a]['plan']['case']
                right = trials[b]['plan']['case']
                h = math.sqrt(left['setting']*right['setting'])
                i = trial(dict(left,setting=h),'refine',[a,b])
                if 'scoreBound' not in trials[i]['result']:
                    break
                if exceeds(i):
                    b = i
                else:
                    a = i
    else:
        # Challenge the largest measured score error in each chord family with new axis ratios.
        for indices in by_layout.values():
            i = max(indices,key=lambda j:trials[j]['result'].get('scoreBound',-1))
            for ratio in (1e-15,.125,.999999999999):
                trial(dict(trials[i]['plan']['case'],ratio=ratio),'refine',[i])
    findings = [i for i,t in enumerate(trials) if t['result']['status']!='within tolerance']
    return dict(parent=digest(source),tolerance=tol,trials=trials,findings=findings)


def budget(name):
    return sum(1+int(transform(name,c)!=c) for c in seeds(name)) + (
        len({c['layout'] for c in seeds(name)})*(STEPS if name=='thermal' else 3))


def build(agenda,read=None):
    available = agenda['policy']['budget']-agenda['spent']-sum(
        agenda[k]['spent'] for k in ('validation','refinement','generalization','expansion'))
    report,files = dict(spent=0,modules={},deferred=[]),{}
    for name in ('thermal','network'):
        source = agenda['executionChecks']['modules'].get(name)
        if not source:
            continue
        if source['status']!='checked' or name in agenda['policy']['disabled']:
            report['deferred'].append(dict(module=name,reason='Disabled or execution checks incomplete.'))
        elif report['spent']+budget(name)>available:
            report['deferred'].append(dict(module=name,reason='Insufficient budget for the complete search.'))
        else:
            result = run(name,source,files,read)
            report['modules'][name] = result
            report['spent'] += len(result['trials'])
    return report,files


def validate(agenda,read):
    expected,_ = build(agenda,read)
    verify.require(digest(expected)==digest(agenda['adversarial']),'Changed stress search, trace or findings.')


def panel(report):
    out = ['<h2>Adversarial verification</h2>',
           f"<p>{report['spent']} solver evaluations. This search probes limits outside the earlier sample. "
           "A finding flags a specific input for investigation. Passing a finite search gives no universal guarantee.</p>"]
    for name,module in report['modules'].items():
        rows = module['trials']
        out.append(f"<h3>{escape(name.title())} / {len(module['findings'])} findings in {len(rows)} trials</h3>")
        if name=='thermal':
            cond = max(r['result'].get('maxCondition',0) for r in rows)
            floor = sum(r['result'].get('floatFloor',0)>module['tolerance'] for r in rows)
            out.append(f'<p>Largest estimated reduced matrix condition number (infinity norm) {cond:.4g}. '
                       f'Even the nearest binary64 score exceeds the absolute tolerance in {floor} trials.</p>')
        else:
            out.append(f"<p>{sum(r['result'].get('outages',0) for r in rows):,} outage combinations checked, "
                       "including nearly flat ellipses and rings with only two surviving sites.</p>")
        out.append(f"<p>Absolute tolerance {module['tolerance']}. Findings appear first.</p>")
        for i in sorted(range(len(rows)),key=lambda i:i not in module['findings']):
            row = rows[i]
            c,r = row['plan']['case'],row['result']
            label = f"{i} / {c['layout']} / size {c['size']} / "
            label += f"h = {c['setting']}" if name=='thermal' else f"{c['setting']} outages / axis ratio {c['ratio']}"
            out.append('<details><summary>'+escape(label+' / '+r['status'])+'</summary><p>'+
                       escape(row['plan']['stage']+' / '+row['file'])+'</p><p>'+escape(str(c['design']))+'</p>')
            if 'scoreBound' in r:
                out.append(f"<p>Score {r['score']:.16g} &middot; absolute error bound {r['scoreBound']:.5g} "
                           f"&middot; intermediate bound {r['intermediateBound']:.5g}</p>")
            if r.get('reason'):
                out.append('<p>'+escape(r['reason'])+'</p>')
            out.append('</details>')
    for d in report['deferred']:
        out.append('<p>'+escape(d['module']+' / '+d['reason'])+'</p>')
    return ''.join(out)


def page(report):
    return ('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            '<title>qwxrk lab | Adversarial verification</title><style>body{max-width:62rem;margin:3rem auto;padding:0 1rem;'
            'font:16px/1.55 system-ui;color:#193533;background:#f5f8f7;overflow-wrap:anywhere}'
            'details{background:white;padding:.7rem 1rem;margin:.4rem 0;border:1px solid #cfdfda;border-radius:8px}'
            'summary,h3{color:#086a5e}summary{cursor:pointer;font-weight:600}</style>qwxrk lab &middot; Phase 39'+panel(report))


if __name__=='__main__':
    def read(name):
        return json.loads(Path(name+'.json').read_bytes())
    a = read('director')
    commitments = read('challenges')
    verify.require(read('adversarial')==a['adversarial'] and digest(a['adversarial'])==commitments['adversarialSHA256']
                   and digest(a['executionChecks'])==commitments['executionChecksSHA256'],'Changed stress evidence.')
    verify.validate(a,lambda path:Path(path).read_bytes())
    validate(a,lambda path:Path(path).read_bytes())
    fresh,_ = build(a)
    for name,m in fresh['modules'].items():
        print(name,len(m['trials']),'trials,',len(m['findings']),'findings')
    sys.exit(0 if fresh['modules'] and digest(fresh)==digest(a['adversarial']) else 1)
