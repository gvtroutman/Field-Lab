"""Finite counterexample campaigns. One immutable director job per round."""
from hashlib import sha256
from html import escape
from pathlib import Path
import random

import cross_lab as lab
import falsification as checks

LIMIT=3
WIDTH=4
NAMES=('thermal','network','emergence')


def identity(name,v):
    return tuple(v) if name=='emergence' else lab.identity(name,v)


def nearby(name,parent,seen,rng):
    options=[]
    if name=='emergence':
        for i in range(len(parent)):
            v=parent.copy()
            v[i]=1-v[i]
            options.append(v)
    else:
        ceiling=9 if name=='thermal' else 1
        for i,x in enumerate(parent):
            for j,y in enumerate(parent):
                if i!=j and x and y<ceiling:
                    v=parent.copy()
                    v[i]-=1
                    v[j]+=1
                    options.append(v)
    rng.shuffle(options)
    chosen=[]
    for v in options:
        key=identity(name,v)
        if key not in seen:
            seen.add(key)
            chosen.append(v)
        if len(chosen)==WIDTH:
            break
    return chosen


def make(base,stage,number,parent,history,previous):
    name=base['name']
    if stage=='Check':
        candidates=[parent]
        settings=base['reserve']
    else:
        rng=random.Random(lab.digest([base,number,parent]))
        used={identity(name,v) for v in history+base['exclude']}
        candidates=nearby(name,parent,used,rng)
        if not candidates:
            return None
        settings=base['screen']
    plan=dict(kind='campaign',title=f'{name.title()} / {stage} {number}',base=base,
              previous=previous,parent=parent,history=history,candidates=candidates,
              number=number,stage=stage,settings=settings)
    return dict(id=lab.digest(plan),plan=plan,name=name,priority=85,
                cost=(len(candidates)+1)*len(settings),
                reason='Require strict advantage over '+base['control']+' at every listed setting.')


def start(work,stress):
    if work['blocked']:
        return
    for row in work['review']:
        name=row['name']
        if name not in NAMES or not any(q['priority']==85 for q in row.get('questions',[])):
            continue
        module=stress['modules'].get(name)
        if not module:
            continue
        case=next((c for c in module['cases'] if c['sweep']['counts']['loss']),None)
        if not case:
            continue
        worst=case['sweep']['worst']['setting']
        if name=='network':
            # A ring remains connected after one failure. Extra chords only add cost.
            if worst!=1 or any(module['baseline']):
                continue
            screen,reserve=[1],[]
        elif name=='thermal':
            screen=list(dict.fromkeys([worst,.08,.16,.32]))
            used=set(screen)|{r['setting'] for r in case['sweep']['rows']}
            reserve=[i/1000 for i in range(17,640,37) if i/1000 not in used][:12]
        else:
            failed=[r['setting'] for r in case['sweep']['rows'] if r['status']=='loss']
            screen=list(dict.fromkeys([worst]+failed+[42,913,2671,5237]))[:4]
            used=set(screen)|{r['setting'] for r in case['sweep']['rows']}
            reserve=[i for i in range(260001,260100) if i not in used][:12]
        if name!='network' and len(reserve)!=12:
            continue
        base=dict(name=name,rank=case['rank'],control=module['control'],baseline=module['baseline'],
                  original=case['design'],exclude=[module['baseline']]+[c['design'] for c in module['cases']],
                  worst=worst,screen=screen,reserve=reserve,limit=LIMIT,
                  code=sha256(Path(__file__).read_bytes()).hexdigest(),models=lab.protocol()['code'])
        job=make(base,'Screen',1,case['design'],[],None)
        if job:
            work['jobs'].append(job)
    work['jobs'].sort(key=lambda j:(-j['priority'],j['name'],j['id']))


def evaluate(plan):
    b=plan['base']
    def solve(v,x):
        return checks.checked([float(fn()) for fn in lab.solver_bench.methods(b['name'],v,x).values()])
    controls=[solve(b['baseline'],x) for x in plan['settings']]
    trials=[]
    for v in plan['candidates']:
        rows=[]
        for x,control in zip(plan['settings'],controls,strict=True):
            scores=solve(v,x)
            rows.append(dict(setting=x,scores=scores,margin=min(scores)-max(control)))
        trials.append(dict(rows=rows,minimum=min(r['margin'] for r in rows)))
    best=max(range(len(trials)),key=lambda i:trials[i]['minimum'])
    passed=trials[best]['minimum']>checks.EPS
    if b['name']=='network':
        if passed:
            raise ValueError('Unexpected improvement over the connected ring bound.')
        decision='Stopped at connectivity bound'
    elif plan['stage']=='Check':
        decision='Passed reserved settings' if passed else 'Failed reserved settings'
    elif passed:
        decision='Check frozen candidate'
    elif plan['number']>=b['limit']:
        decision='Round limit reached'
    else:
        decision='Revise'
    return dict(decision=decision,controls=controls,trials=trials,best=best)


def advance(jobs,job):
    p=job['plan']
    if p['kind']!='campaign' or job['state']!='Recorded':
        return
    r=job['result']
    action=r.get('decision')
    if action not in ('Revise','Check frozen candidate'):
        return
    stage='Screen' if action=='Revise' else 'Check'
    follow=make(p['base'],stage,p['number']+int(stage=='Screen'),p['candidates'][r['best']],
                p['history']+p['candidates'],job['id'])
    if follow:
        jobs.append(follow)


def describe(p,r):
    b=p['base']
    best=r['best']
    worst=min(r['trials'][best]['rows'],key=lambda row:row['margin'])
    text=f"Design {b['rank']} originally lost at {b['worst']}. Tested {len(p['candidates'])} variants on {len(p['settings'])} settings. "
    text+=f"Best minimum margin {worst['margin']:+.6g} at {worst['setting']}. "
    if b['name']=='network':
        text+='The ring stays connected after any one site fails. Extra chords add length without increasing connectivity. '
    return '<p><b>'+escape(r['decision'])+'</b> / '+escape(text)+'</p><p>Selected vector '+escape(str(p['candidates'][best]))+'</p>'
