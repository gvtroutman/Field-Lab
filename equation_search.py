"""Small, deterministic sparse rational regression for simulation score differences."""
from fractions import Fraction
from hashlib import sha256
from html import escape
from itertools import combinations, combinations_with_replacement
import math
from pathlib import Path
from statistics import fmean

import numpy as np

import cross_lab as lab
import falsification
import theory_lab


def basis(width):
    return [list(term) for degree in range(4)
            for term in combinations_with_replacement(range(width),degree)]


def expand(x,terms):
    return [math.prod(x[i] for i in term) for term in terms]


def simplify(coefficients):
    cleaned=[]
    for value in coefficients:
        small=float(Fraction(float(value)).limit_denominator(256))
        cleaned.append(small if abs(small-value)<1e-10 else float(f'{value:.11g}'))
    return cleaned


def predict(model,x):
    def value(part):
        return math.fsum(a*math.prod(x[i] for i in term) for a,term in model[part])
    den=1+value('denominator')
    if not math.isfinite(den) or den<=1e-7:
        raise ValueError('Unstable denominator.')
    return value('numerator')/den


def equation(model,labels):
    # Clear small common denominators for an equivalent integer-coefficient display.
    fractions=[Fraction(abs(a)).limit_denominator(256) for a,_ in model['numerator']+model['denominator']]
    scale=math.lcm(*(f.denominator for f in fractions)) if model['denominator'] else 1
    if scale>256 or any(float(f)!=abs(a) for f,(a,_) in zip(fractions,model['numerator']+model['denominator'])):
        scale=1
    def part(terms,start=''):
        text=start
        for a,term in terms:
            a=round(a*scale) if scale>1 else a
            factors=[labels[i]+('^'+str(term.count(i)) if term.count(i)>1 else '') for i in sorted(set(term))]
            fraction=Fraction(abs(a)).limit_denominator(256)
            number=str(fraction) if float(fraction)==abs(a) else str(abs(a))
            if not factors or abs(a)!=1:
                factors.insert(0,number)
            text+=(' - ' if a<0 else ' + ') if text else ('-' if a<0 else '')
            text+=' * '.join(factors)
        return text or '0'
    top=part(model['numerator'])
    return '('+top+') / ('+part(model['denominator'],str(scale))+')' if model['denominator'] else top


def search(samples,labels):
    terms=basis(len(labels))
    x=np.asarray([expand(s['x'],terms) for s in samples],dtype=float)
    y=np.asarray([s['y'] for s in samples])
    groups=np.asarray([s['fold'] for s in samples])
    folds=[groups==key for key in sorted(set(groups))]
    if len(folds)<2 or not np.isfinite(x).all() or not np.isfinite(y).all():
        raise ValueError('Invalid regression data.')
    if not np.any(y):
        zero=dict(numerator=[],denominator=[])
        return dict(tested=1,eligible=1,leaders=[dict(model=zero,equation='0',complexity=0,validationMAE=0.)],
                    baseline=0.,folds=len(folds))
    tested=0
    ranking=[]
    den_terms=[i for i,v in enumerate(terms) if 0<len(v)<=2]
    # Solve y(1 + D) = N. Rank by actual held-out predictions, not algebraic residuals.
    for n in (1,2):
        for top in combinations(range(len(terms)),n):
            for k in range(4):
                if n+k>len(samples)//3:
                    break
                for bottom in combinations(den_terms,k):
                    tested+=1
                    matrix=np.column_stack((x[:,top],-y[:,None]*x[:,bottom]))
                    def fit(mask):
                        coeff,_,rank,_=np.linalg.lstsq(matrix[mask],y[mask],rcond=1e-10)
                        if rank<n+k or not np.isfinite(coeff).all():
                            return None
                        a=simplify(coeff)
                        if np.min(1+x[:,bottom]@a[n:])<=1e-7:
                            return None
                        return dict(numerator=[[a[j],terms[t]] for j,t in enumerate(top) if a[j]],
                                    denominator=[[a[n+j],terms[t]] for j,t in enumerate(bottom) if a[n+j]])
                    model=fit(slice(None))
                    if model is None or len(model['numerator'])+len(model['denominator'])!=n+k:
                        continue
                    residuals=[]
                    for held in folds:
                        partial=fit(~held)
                        if partial is None:
                            break
                        residuals.extend(abs(predict(partial,samples[i]['x'])-y[i]) for i in np.flatnonzero(held))
                    else:
                        complexity=sum(1+len(terms[t]) for t in top+bottom)+int(bool(k))
                        ranking.append(dict(model=model,equation=equation(model,labels),
                                            complexity=complexity,validationMAE=fmean(residuals)))
    if not ranking:
        raise ValueError('No stable equation.')
    ranking.sort(key=lambda r:(round(r['validationMAE'],9),r['complexity'],r['equation']))
    return dict(tested=tested,eligible=len(ranking),leaders=ranking[:5],
                baseline=fmean(y),folds=len(folds))


def inputs(name,v,setting):
    if name=='thermal':
        return [sum(v),setting]
    if name=='network':
        spans=[min(j-i,12-(j-i)) for i,j in lab.edges(name,v)]
        return [sum(spans),sum(2*math.sin(math.pi*s/12) for s in spans)]
    return theory_lab.features(v,setting)


def isolated(v):
    return max(v)==1 and all(a*b==0 for a,b in zip(v,v[1:]))


def dataset(job):
    p=job['plan']
    name=p['name']
    samples=[]
    cases=[]
    for i,(c,row) in enumerate(zip(p['checks'],job['result']['rows'],strict=True)):
        v,x=c['design'],c['setting']
        if (name=='network' and x!=1) or (name=='thermal' and not isolated(v)):
            continue
        samples.append(dict(x=inputs(name,v,x),y=row['margin'],fold=sum(v) if name=='thermal' else i%5))
    if name=='thermal':
        labels=['n','h']
        scope='n isolated one-cell fins, h surface conductance. Grouped by fin count. Touching fins probe the boundary.'
        for n in (2,4,5):
            for h in (.037,.093,.153,.211,.43):
                cases.append(([1,0]*n+[0]*(12-2*n),h,False))
        cases.extend([([1]*4+[0]*8,h,True) for h in (.037,.153,.43)])
    elif name=='network':
        labels=['S','L']
        scope='S total chord span, L total chord length. Fit single chords with one failed site. Test multiple chords. Two failures probe the boundary.'
        for a in (2,3,4):
            for b in (2,3,4,5):
                v=[int(e in ((0,a),(1,1+b))) for e in lab.research.CHORDS]
                cases.append((v,1,False))
                if a==b:
                    cases.append((v,2,True))
    else:
        labels=['density','turnover','boundary']
        scope='Initial live fraction, first-step turnover and boundary density. Earlier simulation seeds are development data.'
        cases=[(p['parent'],seed,False) for seed in range(280001,280033)]
    previous={(tuple(c['design']),c['setting']) for c in p['checks']}
    if any((tuple(v),x) in previous for v,x,_ in cases):
        raise ValueError('Training and challenge overlap.')
    return labels,scope,samples,cases


def append_job(jobs,job):
    p=job['plan']
    if p['kind']!='theory' or job['state']!='Recorded' or 'error' in job['result']:
        return
    name=p['name']
    labels,scope,samples,cases=dataset(job)
    fit=search(samples,labels)
    selected=fit['leaders'][0]
    checks=[]
    for v,x,probe in cases:
        features=inputs(name,v,x)
        try:
            forecast=predict(selected['model'],features)
        except ValueError:
            forecast=None
        checks.append(dict(design=v,setting=x,features=features,probe=probe,prediction=forecast))
    plan=dict(kind='equation',name=name,title=name.title()+' / equation search',previous=job['id'],
              code=sha256(Path(__file__).read_bytes()).hexdigest(),control=p['control'],scope=scope,
              labels=labels,samples=samples,search=fit,checks=checks)
    cost=len(checks)+len({r['setting'] for r in checks})
    jobs.append(dict(plan=plan,id=lab.digest(plan),cost=cost,priority=55,name=name,
                     reason='Test the locked equation on new simulations against the development mean.'))


def evaluate(plan):
    def solve(v,x):
        methods=lab.solver_bench.methods(plan['name'],v,x)
        return falsification.checked([float(fn()) for fn in methods.values()])
    controls={}
    rows=[]
    for case in plan['checks']:
        x=case['setting']
        if x not in controls:
            controls[x]=solve(plan['control'],x)
        scores=solve(case['design'],x)
        margin=scores[0]-controls[x][0]
        prediction=case['prediction']
        error=None if prediction is None else abs(prediction-margin)
        rows.append(dict(scores=scores,control=controls[x],margin=margin,error=error,
                         baselineError=abs(plan['search']['baseline']-margin),probe=case['probe']))
    test=[r for r in rows if not r['probe']]
    errors=[r['error'] for r in test]
    baseline=fmean(r['baselineError'] for r in test)
    mae=None if None in errors else fmean(errors)
    verdict=('Undefined prediction' if mae is None else
             'Matches within tolerance' if max(errors)<=falsification.EPS else
             'Lower prediction error' if mae<baseline else 'No predictive improvement')
    return dict(rows=rows,verdict=verdict,mae=mae,baselineMAE=baseline,testCount=len(test),
                probeMisses=sum(r['probe'] and (r['error'] is None or r['error']>falsification.EPS) for r in rows))


def describe(plan,result):
    fit=plan['search']
    mae='undefined' if result['mae'] is None else f"{result['mae']:.6g}"
    lines=[f"<b>{escape(result['verdict'])}</b><p>Score difference = <code>{escape(fit['leaders'][0]['equation'])}</code></p>",
           f"<p>{escape(plan['scope'])}</p>",
           f"<p>{fit['tested']} structures searched on {len(plan['samples'])} examples. {fit['eligible']} eligible after stability checks. {fit['folds']} validation folds.</p>",
           f"<p>{result['testCount']} test cases / mean absolute error {mae} versus {result['baselineMAE']:.6g} for the constant predictor. {result['probeMisses']} misses outside scope.</p>",
           '<details><summary>Leading equations by validation error</summary><ol>']
    for row in fit['leaders']:
        lines.append(f"<li><code>{escape(row['equation'])}</code> / {row['validationMAE']:.6g}</li>")
    lines.append('</ol></details><details><summary>Locked predictions and observations</summary><ol>')
    for case,row in zip(plan['checks'],result['rows'],strict=True):
        predicted='undefined' if case['prediction'] is None else f"{case['prediction']:+.6g}"
        label='Outside scope' if case['probe'] else 'Test'
        x=', '.join(f'{k}={v:.5g}' for k,v in zip(plan['labels'],case['features'],strict=True))
        lines.append(f"<li>{label} / setting {case['setting']} / {escape(x)} / predicted {predicted}, observed {row['margin']:+.6g}</li>")
    return ''.join(lines)+'</ol></details>'
