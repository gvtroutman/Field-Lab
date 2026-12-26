"""Prediction challenges with a durable forecast before answer scoring."""
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import secrets
import sqlite3

import numpy as np
import learning
import reference_solvers
import replicate
import research

VERSION='blind/1'
TRAIN=192
TEST=128
POOL=8
BUDGET=2


def encode(x):
    return json.dumps(x,sort_keys=True,allow_nan=False,separators=(',',':'))


def digest(x):
    return hashlib.sha256(encode(x).encode()).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def sample(name,rng):
    if name=='emergence':
        v=rng.integers(0,2,18)
        features=[sum(v[:9]),sum(v[9:]),v[0],v[3],v[11]]
    else:
        v,_=research.propose(name,rng,[],False,0)
        features=research.features(name,v)
    return v.tolist(),list(map(float,features))


def simulate(name,v):
    result=research.evaluate(name,v)
    if result is None and name=='lattice':
        return 0.
    return float(result[0])


def forecast(train,features,labels):
    """The only predictor interface. No test labels or simulator scores."""
    data=np.asarray(train,float)
    x,y=data[:,:-1],data[:,-1]
    test=np.asarray(features,float)
    expanded,_=learning.basis(x,labels)
    query,_=learning.basis(test,labels)
    def predict(a,b):
        weights=learning.ensemble(a,y)
        return (b@weights[:,1:].T+weights[:,0]).mean(1).tolist()
    return dict(model=predict(expanded,query),linear=predict(x,test),
                median=[float(np.median(y))]*len(test))


def prepare(name,study,seed):
    rng=np.random.default_rng(seed)
    plan=dict(version=VERSION,module=name,seed=seed,target=study['target'])
    if name in research.CONTROLS:
        seen=set()
        x=[]
        designs=[]
        while len(x)<TRAIN+TEST:
            v,f=sample(name,rng)
            if tuple(v) not in seen:
                seen.add(tuple(v))
                x.append(f)
                designs.append(v)
        train=[f+[simulate(name,v)] for f,v in zip(x[:TRAIN],designs[:TRAIN])]
        test=x[TRAIN:]
        plan.update(mode='simulation',trainDesigns=designs[:TRAIN],designs=designs[TRAIN:])
    else:
        groups=[g for g in study['groups'] if g]
        cut=len(groups)*4//5
        if len(groups)<5 or sum(map(len,groups[:cut]))<10:
            return dict(plan,mode='insufficient')
        train=[row for g in groups[:cut] for row in g]
        test=[row[:-1] for g in groups[cut:] for row in g]
        plan.update(mode='retrospective',cut=cut,groups=len(groups))
    plan.update(training=len(train),trainingHash=digest(train),features=test,
                predictions=forecast(train,test,study['features']))
    if plan['mode']=='simulation':
        picks={}
        for method in ('model','linear','random'):
            picks[method]=[]
            for start in range(0,TEST,POOL):
                if method=='random':
                    ix=rng.choice(POOL,BUDGET,replace=False)
                else:
                    scores=plan['predictions'][method][start:start+POOL]
                    ix=np.argsort(-np.array(scores),kind='stable')[:BUDGET]
                picks[method].append((start+ix).tolist())
        plan.update(picks=picks,pool=POOL,budget=BUDGET)
    return plan


def score(plan,study):
    name=plan['module']
    if plan['mode']=='insufficient':
        return dict(status='insufficient')
    if plan['mode']=='simulation':
        actual=[float(replicate.METHODS[name][0](reference_solvers.decode(name,v))) for v in plan['designs']]
    else:
        groups=[g for g in study['groups'] if g]
        actual=[r[-1] for group in groups[plan['cut']:] for r in group]
    y=np.asarray(actual,float)
    metrics={}
    for method,guess in plan['predictions'].items():
        if len(guess)!=len(actual):
            raise ValueError('Forecast and answer counts differ')
        delta=np.asarray(guess)-y
        metrics[method]=dict(mae=float(np.mean(abs(delta))),rmse=float(np.sqrt(np.mean(delta**2))),
                             bias=float(np.mean(delta)))
    result=dict(status='scored',actual=actual,n=len(actual),metrics=metrics)
    if 'picks' in plan:
        best={k:y[np.asarray(v)].max(axis=1) for k,v in plan['picks'].items()}
        gap=best['model']-best['random']
        result['search']=dict(meanBest={k:float(np.mean(v)) for k,v in best.items()},
                              wins=int(sum(gap>1e-12)),ties=int(sum(abs(gap)<=1e-12)),
                              losses=int(sum(gap< -1e-12)),pools=len(gap))
    return result


def faults(name,study,seed):
    """Blinded detector sees a single case, never the injection flag."""
    rng=np.random.default_rng(seed)
    rows=[]
    for i,case in enumerate(study['cases']):
        key='expected' if 'expected' in case else 'score'
        target=np.asarray(case[key],float)
        change=max(1.,float(np.max(abs(target)))*.2)
        if name=='tess':
            change=max(200.,float(abs(target))*2)
        for injected in (False,True):
            altered=dict(case)
            if injected:
                altered[key]=(target+rng.choice([-1,1])*change).tolist()
            rows.append((i,injected,altered))
    rng.shuffle(rows)
    counts=dict(detected=0,missed=0,cleanAccepted=0,cleanFlagged=0,errors=0)
    for _,injected,row in rows:
        try:
            accepted=replicate.check(name,row)['agrees']
        except (ValueError,IndexError,ArithmeticError):
            counts['errors']+=1
            continue
        if injected:
            counts['missed' if accepted else 'detected']+=1
        else:
            counts['cleanAccepted' if accepted else 'cleanFlagged']+=1
    return counts


def run(folder,inputs):
    version=digest([VERSION,*[hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest()
                    for m in (learning,replicate,research,research.exp,reference_solvers)],
                    hashlib.sha256(Path(__file__).read_bytes()).hexdigest()])
    runs={}
    with closing(sqlite3.connect(folder/'challenges.sqlite',timeout=30)) as db:
        db.execute('''CREATE TABLE IF NOT EXISTS challenges(
            id TEXT PRIMARY KEY, module TEXT, locked TEXT, plan TEXT, commitment TEXT, scored TEXT, result TEXT)''')
        for name,study in inputs['studies'].items():
            key=digest([version,name,study])
            row=db.execute('SELECT plan,commitment FROM challenges WHERE id=?',(key,)).fetchone()
            if row is None:
                plan=prepare(name,study,secrets.randbits(48))
                with db:
                    db.execute('INSERT OR IGNORE INTO challenges VALUES(?,?,?,?,?,NULL,NULL)',
                               (key,name,now(),encode(plan),digest(plan)))
            locked,raw,commitment,scored,answer=db.execute(
                'SELECT locked,plan,commitment,scored,result FROM challenges WHERE id=?',(key,)).fetchone()
            plan=json.loads(raw)
            if digest(plan)!=commitment:
                raise ValueError('Forecast commitment mismatch')
            if answer is None:
                result=score(plan,study)
                result['faults']=faults(name,study,plan['seed'])
                scored,answer=now(),encode(result)
                with db:
                    db.execute('UPDATE challenges SET scored=?,result=? WHERE id=? AND result IS NULL',
                               (scored,answer,key))
            runs[name]=dict(id=key,locked=locked,commitment=commitment,plan=plan,scored=scored,result=json.loads(answer))
        history=[]
        for key,name,locked,raw,scored,answer in db.execute(
                'SELECT id,module,locked,plan,scored,result FROM challenges WHERE result IS NOT NULL ORDER BY rowid DESC'):
            r=json.loads(answer)
            r.pop('actual',None)
            history.append(dict(id=key,module=name,locked=locked,scored=scored,mode=json.loads(raw)['mode'],**r))
    return dict(version=VERSION,runs=runs,history=history)


def replay(inputs,archive):
    import external_replay
    if set(archive['runs'])!=set(inputs['studies']):
        raise ValueError('Missing challenge')
    for name,run in archive['runs'].items():
        study=inputs['studies'][name]
        plan=run['plan']
        if digest(plan)!=run['commitment']:
            raise ValueError('Changed commitment for '+name)
        regenerated=prepare(name,study,plan['seed'])
        result=score(plan,study)
        result['faults']=faults(name,study,plan['seed'])
        if list(external_replay.diff(plan,regenerated)) or list(external_replay.diff(run['result'],result)):
            raise ValueError('Challenge mismatch for '+name)
    return len(archive['runs'])


if __name__=='__main__':
    root=Path(__file__).resolve().parent
    print('Replayed',replay(json.loads((root/'inputs.json').read_bytes()),
                             json.loads((root/'challenges.json').read_bytes())),'modules')
