"""Outcome-blind follow-up design for a completed rule comparison."""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import random

import numpy as np
from scipy.stats import binom

import counterexample_study as study
import cross_lab as lab


@lru_cache(maxsize=32)
def size(alpha,win_rate,power=.80):
    """First fixed n reaching directional power under a two-sided exact sign test."""
    if not (0<alpha<1 and .5<win_rate<1 and 0<power<1):
        raise ValueError('Invalid planning assumptions.')
    # Exact power is saw-toothed. Search all n instead of bisecting.
    n=np.arange(1,4097)
    critical=binom.isf(alpha/2,n,.5).astype(int)+1
    achieved=binom.sf(critical-1,n,win_rate)
    hits=np.flatnonzero(achieved>=power)
    if not len(hits):
        raise ValueError('Power target exceeds planning range.')
    i=hits[0]
    return dict(winRate=win_rate,decisive=int(n[i]),criticalWins=int(critical[i]),power=float(achieved[i]))


def capacity(n,informative=.90,coverage=.95):
    """Reserve enough disagreements to allow for ties in the simulated scores."""
    if not (n>0 and 0<informative<=1 and 0<coverage<1):
        raise ValueError('Invalid reserve assumptions.')
    cap=n
    while binom.sf(n-1,cap,informative)<coverage:
        cap+=1
    return cap


def rank(rows,changed,nominal):
    # Expected decrease in Beta(1,1) posterior variance from one more
    # non-tie, multiplied by a smoothed estimate of non-tie frequency.
    ranked=[]
    for r in rows:
        a,b=r['wins']+1,r['losses']+1
        rate=(a+b-1)/(changed+2)
        value=rate*a*b/((a+b)**2*(a+b+1)**2)
        ranked.append(dict(setting=r['setting'],priority=value,previous=r['direction'],
                           wins=a-1,losses=b-1,nonTieEstimate=rate))
    return sorted(ranked,key=lambda r:(r['previous']!='Inconclusive',-r['priority'],r['setting']!=nominal))


def exclusions(plan):
    target=plan['target']
    seen=set(plan['excluded'])
    seen.update(lab.digest(lab.identity(target,v)) for pair in plan['fresh'] for v in pair)
    job,source=plan['finding'].split('/')
    # Demonstration station plans already exclude the live panel.
    tags=['revision-1','revision-demo']
    if not plan['demonstration']:
        tags.insert(0,'station-demo')
    for tag in tags:
        seed=int(lab.digest([job,source,tag])[:16],16)
        study.draw(target,seed,seen)
    return seen


def screen(plan,rule,cap,seed):
    target=plan['target']
    seen=exclusions(plan)
    rng=random.Random(seed)
    pairs=[]
    pending=[]
    screened=0
    for _ in range(50000):
        v=lab.draw(target,rng)
        key=lab.digest(lab.identity(target,v))
        # Separate the two pools even when the rehearsal winner differs.
        if key in seen or int(key[0],16)%2!=int(plan['demonstration']):
            continue
        seen.add(key)
        pending.append(v)
        if len(pending)<2:
            continue
        pair,pending=pending,[]
        screened+=1
        before=lab.choices(target,[pair],plan['rule'])[0]
        after=study.revise(plan,[pair],rule)[0]
        if before*after==-1:
            pairs.append(dict(designs=pair,original=before,revised=after))
            if len(pairs)==cap:
                break
    return screened,pairs


def recommend(data):
    if data['result']['state']!='Complete' or not data.get('revision'):
        return None
    revision=data['revision']
    proposal=revision['proposal']
    rows=revision['outcome']['rows']
    if not rows:
        return dict(status='Unavailable',reason=revision['outcome']['verdict'])
    plan=data['plan']
    changed=sum(p!=q for p,q in zip(proposal['original'],proposal['revised'],strict=True))
    alpha=.05/len(rows)
    scenarios=[size(alpha,p) for p in (.60,.70,.80)]
    primary=scenarios[1]
    cap=capacity(primary['decisive'])
    # A repeated registration must not create another draw for the same rule.
    seed=int(lab.digest(['design-22',plan['finding'],plan['demonstration'],proposal['winner']['rule']])[:16],16)
    screened,pairs=screen(plan,proposal['winner']['rule'],cap,seed)
    spec=dict(campaign=data['id'],study=revision['fingerprint'],demonstration=plan['demonstration'],
              code=sha256(Path(__file__).read_bytes()).hexdigest(),seed=str(seed),
              target=plan['target'],rule=proposal['winner']['rule'],changed=changed,
              previousPairs=len(proposal['pairs']),settings=rank(rows,changed,plan['setting']),
              familyAlpha=.05,alpha=alpha,powerTarget=.80,scenarios=scenarios,primary=primary,
              nonTieAssumption=.90,coverageTarget=.95,cap=cap,screened=screened,pairs=pairs,
              maxDesignEvaluations=2*cap*len(rows),tolerance=lab.EPS,
              endpoint='Revised win probability on decisive disagreements',
              stopping='First fixed number of non-ties per setting in listed order. No early significance checks. Insufficient non-ties means inconclusive.',
              test='Two-sided exact sign test with Bonferroni correction across all settings')
    return dict(status='Proposed' if len(pairs)==cap else 'Insufficient distinct disagreements',
                protocol=spec,fingerprint=lab.digest(spec))
