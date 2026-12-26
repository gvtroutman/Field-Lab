"""One deterministic counterexample study per completed, audited station run."""
from hashlib import sha256
import json
from pathlib import Path
import random

import campaign_audit
import cross_lab as lab


def features(name,v):
    values=lab.features(name,v)
    if name=='thermal':
        # One horizontal face per column plus exposed vertical faces.
        values.append(len(v)+v[0]+v[-1]+sum(abs(x-y) for x,y in zip(v,v[1:])))
    return values


def alternatives(plan):
    name=plan['target']
    labels=list(lab.FEATURES)
    if name=='thermal':
        labels.append('exposed edges')
    for j,label in enumerate(labels):
        if j==plan['rule']['index']:
            continue
        for direction in (1,-1):
            for limit in (1,None):
                yield dict(index=j,label=label,direction=direction,limit=limit)


def revise(plan,pairs,rule):
    # Only override decisive choices. Never claim an improvement from resolving ties.
    picks=lab.choices(plan['target'],pairs,plan['rule'])
    for i,(a,b) in enumerate(pairs):
        left,right=(features(plan['target'],v) for v in (a,b))
        k=plan['rule']['index']
        if not picks[i] or (rule['limit'] and abs(left[k]-right[k])>rule['limit']):
            continue
        j=rule['index']
        vote=rule['direction']*lab.sign(left[j]-right[j])
        if vote:
            picks[i]=vote
    return picks


def changes(old,new,scores):
    # Paired score difference. The two rules use exactly the same simulations.
    return [(q-p)*(a-b)/2 for p,q,(a,b) in zip(old,new,scores,strict=True)]


def draw(name,seed,excluded):
    rng=random.Random(seed)
    designs=[]
    for _ in range(50000):
        v=lab.draw(name,rng)
        key=lab.digest(lab.identity(name,v))
        if key not in excluded:
            excluded.add(key)
            designs.append(v)
        if len(designs)==192:
            return [designs[i:i+2] for i in range(0,192,2)]
    return None


def holdout(plan):
    name=plan['target']
    seen=set(plan['excluded'])
    seen.update(lab.digest(lab.identity(name,v)) for pair in plan['fresh'] for v in pair)
    job,source=plan['finding'].split('/')
    def seed(tag):
        return int(lab.digest([job,source,tag])[:16],16)
    # Both modes exclude both station panels. Reserve the live test first.
    if not plan['demonstration']:
        if not draw(name,seed('station-demo'),seen):
            return None
    live=draw(name,seed('revision-1'),seen)
    return draw(name,seed('revision-demo'),seen) if plan['demonstration'] else live


def propose(data):
    audit=data['audit']
    if data['result']['state']!='Complete' or not audit['analysis']:
        raise ValueError('A completed sensitivity audit is required.')
    plan=data['plan']
    settings=audit['lock']['protocol']
    rows=audit['analysis']['rows']
    scores=rows[settings['nominal']]['scores']
    losses=[]
    for i,p in enumerate(plan['picks']):
        failed=[r['setting'] for r in rows if p*(r['scores'][i][0]-r['scores'][i][1]) < -lab.EPS]
        if failed:
            losses.append(dict(pair=i+1,failed=failed,features=[features(plan['target'],v)
                               for v in plan['fresh'][i]],selected=1 if p==1 else 2))
    trials=[]
    for rule in alternatives(plan):
        votes=revise(plan,plan['fresh'],rule)
        delta=changes(plan['picks'],votes,scores)
        trials.append(dict(rule=rule,fixes=[i+1 for i,x in enumerate(delta) if x>lab.EPS],
                           regressions=[i+1 for i,x in enumerate(delta) if x< -lab.EPS],
                           gain=sum(delta)/len(delta)))
    eligible=[t for t in trials if t['gain']>0 and len(t['fixes'])>len(t['regressions'])]
    best=max(eligible,key=lambda t:t['gain'],default=None)
    lock=dict(campaign=data['id'],audit=audit['fingerprint'],evidence=lab.digest(data['audit']['analysis']),
              code=sha256(Path(__file__).read_bytes()).hexdigest(),losses=losses,trials=trials,
              settings=settings['settings'],alpha=.05,winner=best)
    if best:
        pairs=holdout(plan)
        if not pairs:
            return lock
        lock.update(pairs=pairs,original=lab.choices(plan['target'],pairs,plan['rule']),
                    revised=revise(plan,pairs,best['rule']))
    return lock


def experiment(plan,lock):
    if not lock['winner']:
        return dict(verdict='No qualifying revision',rows=[])
    if 'pairs' not in lock:
        return dict(verdict='Insufficient distinct designs',rows=[])
    rows=[]
    for setting in lock['settings']:
        scores=[[lab.score(plan['target'],v,setting) for v in pair] for pair in lock['pairs']]
        delta=changes(lock['original'],lock['revised'],scores)
        # Symmetric inputs make lab.metrics use the full paired gain, not half.
        metrics=lab.metrics([1]*len(delta),[[x,-x] if abs(x)>lab.EPS else [0.,0.] for x in delta])
        rows.append(dict(metrics,setting=setting,scores=scores,
                         fixes=[i+1 for i,x in enumerate(delta) if x>lab.EPS],
                         regressions=[i+1 for i,x in enumerate(delta) if x< -lab.EPS]))
    return dict(verdict=campaign_audit.classify(rows,lock['alpha']),rows=rows)


def study(db,data,replay):
    if data['result']['state']!='Complete':
        return None
    db.execute('''CREATE TABLE IF NOT EXISTS revisions(
        run TEXT PRIMARY KEY, proposal TEXT, fingerprint TEXT, outcome TEXT, checksum TEXT)''')
    run=data['id']
    db.commit()
    row=db.execute('SELECT * FROM revisions WHERE run=?',(run,)).fetchone()
    if not row:
        replay(data)
        lock=propose(data)
        db.execute('INSERT OR IGNORE INTO revisions VALUES(?,?,?,NULL,NULL)',
                   (run,lab.encode(lock),lab.digest(lock)))
        db.commit()  # Persist choices and the complete test set before the first score.
        row=db.execute('SELECT * FROM revisions WHERE run=?',(run,)).fetchone()
    lock=json.loads(row['proposal'])
    if lab.digest(lock)!=row['fingerprint'] or lock!=propose(data):
        raise ValueError('Counterexample proposal changed. Keep the original evidence.')
    if row['outcome']:
        result=json.loads(row['outcome'])
        if row['checksum']!=lab.digest([row['fingerprint'],result]):
            raise ValueError('Counterexample results changed.')
    else:
        result=experiment(data['plan'],lock)
        db.execute('UPDATE revisions SET outcome=?,checksum=? WHERE run=? AND outcome IS NULL',
                   (lab.encode(result),lab.digest([row['fingerprint'],result]),run))
    return dict(proposal=lock,fingerprint=row['fingerprint'],outcome=result)


def verify(data):
    info=data['revision']
    parent={k:v for k,v in data.items() if k!='revision'}
    if data['result']['state']!='Complete':
        if info is not None:
            raise ValueError('Premature revision.')
        return
    lock=propose(parent)
    if info is None or lock!=info['proposal'] or lab.digest(lock)!=info['fingerprint']:
        raise ValueError('Changed hypothesis or test designs.')
    if experiment(data['plan'],lock)!=info['outcome']:
        raise ValueError('Changed revision results.')
