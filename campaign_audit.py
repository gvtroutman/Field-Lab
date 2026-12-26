"""Sensitivity audit for completed station campaigns. No station access or mutations."""
from hashlib import sha256
import json
from pathlib import Path

import cross_lab as lab


def protocol(run,plan):
    _,label,settings,nominal,_=lab.PANELS[plan['target']]
    if plan['setting']!=settings[nominal]:
        raise ValueError('Unexpected nominal setting.')
    return dict(campaign=run,parameter=label,settings=list(settings),nominal=nominal,
                alpha=.05,correction='Holm',test='Two-sided exact sign test excluding ties',
                criterion='Adjusted p <= alpha and mean gain and win balance agree in direction',
                code=sha256(Path(__file__).read_bytes()).hexdigest())


def register(db,run,plan,stamp):
    # Never backdate an existing campaign that has already issued work.
    existing=db.execute('SELECT commitment FROM audits WHERE run=?',(run,)).fetchone()
    if existing:
        return
    started=db.execute('SELECT 1 FROM tasks WHERE run=? AND (lease IS NOT NULL OR scores IS NOT NULL)',(run,)).fetchone()
    enrolled=db.execute('SELECT 1 FROM stations WHERE run=?',(run,)).fetchone()
    lock=dict(protocol=protocol(run,plan),registered=stamp,prospective=not (started or enrolled or plan.get("demonstration")))
    db.execute('INSERT INTO audits VALUES(?,?,?,NULL,NULL)',(run,lab.encode(lock),lab.digest(lock)))


def classify(rows,alpha):
    adjusted=0.
    for i,row in enumerate(sorted(rows,key=lambda r:r['p'])):
        adjusted=max(adjusted,min(1.,(len(rows)-i)*row['p']))
        row['adjustedP']=adjusted
        row['direction']='Inconclusive'
        if adjusted<=alpha:
            if row['wins']>row['losses'] and row['advantage']>0:
                row['direction']='Supported'
            elif row['wins']<row['losses'] and row['advantage']<0:
                row['direction']='Reversed'
    directions={r['direction'] for r in rows}
    if 'Reversed' in directions:
        return 'Reversal detected'
    if directions=={'Supported'}:
        return 'Supported across tested settings'
    return 'Limited support' if 'Supported' in directions else 'Inconclusive'


def evaluate(data):
    # The caller replays all station returns before passing a complete campaign.
    plan=data['plan']
    spec=protocol(data['id'],plan)
    if data['result']['state']!='Complete':
        raise ValueError('All batches must agree before sensitivity analysis.')
    rows=[]
    for setting in spec['settings']:
        scores=[[lab.score(plan['target'],v,setting) for v in pair] for pair in plan['fresh']]
        row=lab.metrics(plan['picks'],scores)
        i=row['worstPair']
        if i:
            pick=plan['picks'][i-1]
            a,b=scores[i-1]
            row['counterexample']=dict(pair=i,designs=plan['fresh'][i-1],scores=[a,b],
                                       selected=1 if pick==1 else 2,shortfall=abs(a-b))
        rows.append(dict(row,setting=setting,scores=scores))
    return dict(verdict=classify(rows,spec['alpha']),rows=rows)


def verify(lock,data):
    if lock['protocol']!=protocol(data['id'],data['plan']):
        raise ValueError('Sensitivity protocol or software changed.')
    if lock['registered']<data['locked'] or (lock['prospective'] and any(
            r['received']<lock['registered'] for r in data['returns'])):
        raise ValueError('Inconsistent audit registration time.')


def report(db,data,replay):
    record=db.execute('SELECT * FROM audits WHERE run=?',(data['id'],)).fetchone()
    if not record:
        return None
    lock=json.loads(record['commitment'])
    if lab.digest(lock)!=record['fingerprint']:
        raise ValueError('Changed sensitivity commitment.')
    verify(lock,data)
    info=dict(lock=lock,fingerprint=record['fingerprint'],analysis=None)
    if data['result']['state']!='Complete':
        return info
    key=lab.digest(data)
    if record['report']:
        result=json.loads(record['report'])
        if record['checksum']!=lab.digest([key,result]):
            raise ValueError('Campaign or cached audit changed. Inspect the evidence.')
    else:
        db.commit()
        replay(data)
        result=evaluate(data)
        db.execute('UPDATE audits SET report=?,checksum=? WHERE run=? AND report IS NULL',
                   (lab.encode(result),lab.digest([key,result]),data['id']))
    info['analysis']=result
    return info
