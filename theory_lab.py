"""Bounded model explanations and prospective checks for completed campaigns."""
from hashlib import sha256
from html import escape
import math
from pathlib import Path
from statistics import fmean

import numpy as np

import cross_lab as lab
import falsification as checks


def thermal_bound(v,h):
    n=sum(v)
    k=sum(x>0 for x in v)
    faces=k+v[0]+v[-1]+sum(abs(a-b) for a,b in zip(v,v[1:]))
    return ((12-k)*h+k*h*faces/(k+h*faces))/(12+n)-h if k else 0.


def thermal(plan):
    # A constant trial temperature minimizes the restricted Dirichlet energy.
    designs=[[1,0]*n+[0]*(12-2*n) for n in (1,3,6)]
    designs.extend([[1]*6+[0]*6,[3,0,3]+[0]*9,plan['parent']])
    plan.update(
        kindOfEvidence='Analytical bound',
        claim='No fin layout beats the flat plate at h >= 1/6 in this model.',
        mechanism='Shared faces reduce exposure. Each occupied column also has a unit conductance bottleneck to the base.',
        derivation=[
            'Let n be the cell count, k the occupied columns and A the exposed cell faces. The n - k vertical links imply A <= 2n + k.',
            'At unit base temperature and zero ambient, heat flux equals the minimum sum of conductance times squared temperature drop. A uniform trial temperature t gives an upper bound (12 - k)h + k(1 - t)^2 + h A t^2.',
            'Minimizing at t = k/(k + h A) bounds the score by [(12 - k)h + k h A/(k + h A)]/(12 + n). The flat score is h.',
            'For n > 0, a strict gain requires h < kn/[(2n + k)(n + k)] <= 1/6 since (n - k)(2n - k) >= 0. An empty layout ties.',
            'Isolated one-cell fins attain the bound. Their score difference is n h (1 - 6h)/[(12 + n)(1 + 3h)].'],
        limit='Unit grid conductances and the present area-normalized score only. This is not a physical heat-transfer threshold.',
        checks=[])
    for v in designs:
        isolated=max(v)==1 and all(a*b==0 for a,b in zip(v,v[1:]))
        for h in (.071,.16,1/6,.18,.57):
            plan['checks'].append(dict(design=v,setting=h,prediction=thermal_bound(v,h),
                                       relation='equal' if isolated else 'upper bound'))


def network(plan,job):
    # Estimate the cost from campaign variants before probing unseen single chords.
    lengths=[]
    gaps=[]
    for v,t in zip(job['plan']['candidates'],job['result']['trials'],strict=True):
        lengths.append(sum(2*math.sin(math.pi*(b-a)/12) for a,b in lab.edges('network',v)))
        gaps.append(-t['rows'][0]['margin'])
    cost=sum(x*y for x,y in zip(lengths,gaps))/sum(x*x for x in lengths)
    per_link=fmean(gaps)/sum(plan['parent'])
    plan.update(inferredCost=cost,perLink=per_link)
    plan.update(
        kindOfEvidence='Analytical identity',
        claim='With one failed site the score change equals minus 0.01 times the extra chord length.',
        mechanism='Deleting one site leaves a connected path. No chord can increase the surviving connected fraction beyond one.',
        derivation=['The score is connected ordered-pair fraction minus 0.01 times total edge length.',
                    f"Fit a length penalty through zero on the campaign variants. Inferred cost per length unit {cost:.8g}. The competing count-only explanation assigns {per_link:.8g} per chord.",
                    'Both graphs attain fraction one. On the unit circle a chord spanning d sites has length 2 sin(pi d / 12). Subtract the ring score to cancel its length.'],
        limit='One failed site on the 12-site ring. With two failures a chord may restore connectivity.',
        checks=[])
    for distance in range(2,7):
        v=[int(e==(0,distance)) for e in lab.research.CHORDS]
        penalty=-.02*math.sin(math.pi*distance/12)
        for count in (1,2):
            plan['checks'].append(dict(design=v,setting=count,prediction=penalty,span=distance,
                                       fitted=-cost*2*math.sin(math.pi*distance/12),countOnly=-per_link,
                                       relation='equal' if count==1 else 'scope probe'))


FEATURES=('initial live fraction','first-step turnover','first-step boundary density')


def features(v,seed):
    grid=(np.random.default_rng(seed).random((3,20,20))<.3).astype(int)
    count=sum(np.roll(grid,(i,j),axis=(1,2)) for i in (-1,0,1) for j in (-1,0,1) if i or j)
    nxt=np.array(v)[count+9*grid]
    return [float(grid.mean()),float((grid!=nxt).mean()),
            float(sum((nxt!=np.roll(nxt,1,k)).mean() for k in (1,2))/2)]


def fit(x,y):
    a,b=fmean(x),fmean(y)
    variance=sum((v-a)**2 for v in x)
    slope=sum((v-a)*(w-b) for v,w in zip(x,y,strict=True))/variance if variance else 0.
    return b-slope*a,slope


def emergence(plan,training):
    seeds=[r['setting'] for r in training]
    y=[r['margin'] for r in training]
    matrix=[features(plan['parent'],s) for s in seeds]
    models=[]
    for name,column in zip(FEATURES,zip(*matrix),strict=True):
        errors=[]
        for i,v in enumerate(column):
            a,b=fit(column[:i]+column[i+1:],y[:i]+y[i+1:])
            errors.append(abs(y[i]-a-b*v))
        a,b=fit(column,y)
        models.append(dict(feature=name,intercept=a,slope=b,validationMAE=fmean(errors)))
    j=min(range(len(models)),key=lambda i:models[i]['validationMAE'])
    best=models[j]
    plan.update(kindOfEvidence='Empirical prediction',models=models,selected=j,trainingSeeds=seeds,
                claim='A one-feature linear predictor reduces mean absolute error versus the earlier mean score difference.',
                mechanism='Early grid structure may predict later activity relative to the control.',
                derivation=['Select the smallest leave-one-out mean absolute error on the earlier campaign check. Refit once on all earlier seeds.',
                            f"Predicted margin = {best['intercept']:.6g} + ({best['slope']:.6g}) times {best['feature']}."],
                limit='Exploratory association only. The earlier reserve is now training data. Test once on 24 different seeds with the same two rules.',
                checks=[])
    for seed in range(270001,270025):
        if seed in seeds:
            raise ValueError('Reused prediction seed.')
        x=features(plan['parent'],seed)[j]
        plan['checks'].append(dict(design=plan['parent'],setting=seed,feature=x,
                                   prediction=best['intercept']+best['slope']*x,
                                   baseline=fmean(y),relation='prediction'))


def append_job(jobs,job):
    p=job['plan']
    if p['kind']!='campaign' or job['state']!='Recorded' or 'error' in job['result']:
        return
    r=job['result']
    if r['decision'] in ('Revise','Check frozen candidate'):
        return
    name=job['name']
    if name=='emergence' and p['stage']!='Check':
        return
    plan=dict(kind='theory',name=name,title=name.title()+' / explanation test',previous=job['id'],
              code=sha256(Path(__file__).read_bytes()).hexdigest(),modelsHash=lab.protocol()['code'],
              control=p['base']['baseline'],parent=p['candidates'][r['best']])
    if name=='thermal':
        thermal(plan)
    elif name=='network':
        network(plan,job)
    elif name=='emergence':
        emergence(plan,r['trials'][r['best']]['rows'])
    else:
        return
    cost=len(plan['checks'])+len({c['setting'] for c in plan['checks']})
    jobs.append(dict(id=lab.digest(plan),plan=plan,name=name,priority=65,cost=cost,reason=plan['claim']))


def evaluate(plan):
    def solve(v,x):
        return checks.checked([float(fn()) for fn in lab.solver_bench.methods(plan['name'],v,x).values()])
    controls={}
    rows=[]
    for item in plan['checks']:
        x=item['setting']
        if x not in controls:
            controls[x]=solve(plan['control'],x)
        scores=solve(item['design'],x)
        control=controls[x]
        delta=scores[0]-control[0]
        residual=delta-item['prediction']
        rows.append(dict(scores=scores,control=control,margin=delta,residual=residual))
    if plan['name']=='emergence':
        error=fmean(abs(r['residual']) for r in rows)
        baseline=fmean(abs(r['margin']-item['baseline']) for item,r in zip(plan['checks'],rows,strict=True))
        return dict(rows=rows,errorMAE=error,baselineMAE=baseline,
                    verdict='Lower prediction error' if error<baseline else 'No predictive improvement')
    failures=[]
    outside=[]
    for i,(item,r) in enumerate(zip(plan['checks'],rows,strict=True),1):
        if item['relation']=='scope probe':
            if abs(r['residual'])>checks.EPS:
                outside.append(i)
        elif (abs(r['residual']) if item['relation']=='equal' else r['residual'])>checks.EPS:
            failures.append(i)
    result=dict(rows=rows,failures=failures,outside=outside,
                verdict='Counterexample found' if failures else 'Consistent within scope')
    if plan['name']=='network':
        result['predictionMAE']={key:fmean(abs(r['margin']-item[key])
                for item,r in zip(plan['checks'],rows,strict=True) if item['setting']==1)
                for key in ('fitted','countOnly')}
    return result


def describe(plan,result):
    lines=[plan['mechanism'],*plan['derivation'],plan['limit']]
    if 'errorMAE' in result:
        lines.append(f"New seed mean absolute error {result['errorMAE']:.6g} versus {result['baselineMAE']:.6g} for the constant predictor.")
    else:
        lines.append(f"{len(result['failures'])} in-scope violations. {len(result['outside'])} departures outside scope.")
    if 'predictionMAE' in result:
        errors=result['predictionMAE']
        lines.append(f"Single-chord mean absolute error / fitted length {errors['fitted']:.5g}, count only {errors['countOnly']:.5g}.")
    if plan['name']=='thermal':
        lines.append('A is the number of faces exposed to air on fin cells. Each trial compares against the flat plate at the same conductance.')
    items=[]
    for c,r in zip(plan['checks'],result['rows'],strict=True):
        label={'thermal':'Conductance','network':'Failed sites','emergence':'Grid seed'}[plan['name']]
        title=f"{label} {c['setting']:.7g}"
        if plan['name']=='thermal':
            title+=' / heights '+str(c['design'])
        if plan['name']=='network':
            title+=f" / span {c['span']}"
        items.append(f"<li>{escape(title)} / {escape(c['relation'])} {c['prediction']:+.6g} / observed {r['margin']:+.6g}</li>")
    return ('<b>'+escape(result['verdict'])+'</b>'+''.join('<p>'+escape(line)+'</p>' for line in lines)
            +'<details><summary>Predicted and simulated score differences ('+str(len(items))+')</summary><ol>'
            +''.join(items)+'</ol></details>')
