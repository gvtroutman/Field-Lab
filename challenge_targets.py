"""Known-answer challenges, separate from empirical model validation."""
import json
import sqlite3
from contextlib import closing

import numpy as np
from blind_challenges import digest, encode, now


def geometry(seed):
    # Fit surface area from voxel count and shared faces, with direct boundary counts as labels.
    rng=np.random.default_rng(seed)
    rows=[]
    for i in range(80):
        size=4 if i<48 else 7
        grid=rng.random((size,)*3)<rng.uniform(.08,.9)
        contacts=sum(int(np.count_nonzero(np.take(grid,range(size-1),axis=a)&
                                           np.take(grid,range(1,size),axis=a))) for a in range(3))
        rows.append((grid,[1,int(grid.sum()),contacts]))
    return rows


def surface(grid):
    return sum(int(np.count_nonzero(np.diff(np.pad(grid,1),axis=a))) for a in range(3))


def prepare(name,study,seed):
    if name=='shape':
        rows=geometry(seed)
        x=np.array([r[1] for r in rows])
        y=[surface(grid) for grid,_ in rows[:48]]
        weights=np.linalg.lstsq(x[:48],y,rcond=None)[0].round().astype(int)
        return dict(seed=seed,coefficients=weights.tolist(),forecasts=(x[48:]@weights).tolist())
    if name=='tess':
        return dict(periods=[c['period'] for c in study['cases']],tolerance=.01)


def score(name,study,plan):
    if name=='shape':
        actual=[surface(g) for g,_ in geometry(plan['seed'])[48:]]
        return dict(actual=actual,exact=sum(a==b for a,b in zip(actual,plan['forecasts'])),
                    recovered=plan['coefficients']==[0,6,-2])
    rows=[]
    for period,case in zip(plan['periods'],study['cases'],strict=True):
        eligible=[p for p in case['known'] if .8<=float(p['pl_orbper'])<=9]
        if not eligible:
            continue
        nearest=min(eligible,key=lambda p:abs(period/float(p['pl_orbper'])-1))
        difference=abs(period/float(nearest['pl_orbper'])-1)
        rows.append(dict(target=case['title'],object=nearest['pl_name'],predicted=period,
                         catalog=float(nearest['pl_orbper']),relativeError=difference,
                         matched=difference<plan['tolerance']))
    return dict(rows=rows,unscored=len(study['cases'])-len(rows))


def attach(folder,inputs,archive):
    records=archive['knownAnswers']={}
    with closing(sqlite3.connect(folder/'challenges.sqlite')) as db:
        db.execute('CREATE TABLE IF NOT EXISTS recovery(id TEXT PRIMARY KEY,locked TEXT,plan TEXT)')
        for name in ('shape','tess'):
            if name not in archive['runs']:
                continue
            study=inputs['studies'][name]
            run=archive['runs'][name]
            key=digest(['recovery/1',run['id']])
            plan=prepare(name,study,run['plan']['seed'])
            with db:
                db.execute('INSERT OR IGNORE INTO recovery VALUES(?,?,?)',(key,now(),encode(plan)))
            stamp,raw=db.execute('SELECT locked,plan FROM recovery WHERE id=?',(key,)).fetchone()
            if raw!=encode(plan):
                raise ValueError('Changed recovery forecast')
            records[name]=dict(locked=stamp,plan=plan,commitment=digest(plan),
                               result=score(name,study,plan))


def verify(inputs,archive):
    for name in set(archive['runs']) & {'shape','tess'}:
        entry=archive['knownAnswers'][name]
        study=inputs['studies'][name]
        plan=prepare(name,study,archive['runs'][name]['plan']['seed'])
        if plan!=entry['plan'] or digest(plan)!=entry['commitment'] or score(name,study,plan)!=entry['result']:
            raise ValueError('Known-answer mismatch for '+name)
