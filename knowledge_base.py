"""Private, append-only evidence index for qwxrk lab."""
from contextlib import closing
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sqlite3
from zipfile import ZipFile

import cross_lab as lab
import scientific_review


def db_for(folder):
    db=sqlite3.connect(folder/'knowledge.sqlite',timeout=20)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS sources(
        id TEXT PRIMARY KEY, digest TEXT, archive BLOB, added TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS entries(
        id TEXT PRIMARY KEY, source TEXT REFERENCES sources(id), body TEXT);
    CREATE INDEX IF NOT EXISTS by_source ON entries(source);
    """)
    return db


def save(db,source,raw,entries):
    with db:
        inserted=db.execute('INSERT OR IGNORE INTO sources(id,digest,archive) VALUES(?,?,?)',
                            (source,sha256(raw).hexdigest(),raw)).rowcount
        if not inserted:
            return 0
        count=0
        for entry in entries:
            entry['source']=source
            db.execute('INSERT INTO entries VALUES(?,?,?)',(lab.digest(entry),source,lab.encode(entry)))
            count+=1
        return count


def record(scope,snapshot,module,kind,status,title,detail,limit,path,**evidence):
    return dict(scope=scope,snapshot=snapshot,module=module,kind=kind,status=status,
                title=title,detail=detail,limitations=limit,path=path,evidence=evidence)


def counts(r):
    return f"{r['wins']} wins, {r['losses']} losses, {r['ties']} ties."


def review_rows(raw):
    catalog=scientific_review.catalog(raw)
    with ZipFile(BytesIO(raw)) as z:
        def read(name):
            return json.loads(z.read(name+'.json'))
        studies=read('summary')['studies']
        tests=read('falsification')['modules']
        comparisons=read('cross_lab')['result']['comparisons']
        agenda=read('director')
        jobs=agenda['jobs']
        equation_proofs=agenda.get('equationProofs',{}).get('modules',{})
    def add(*args,**kwargs):
        return record('Review snapshot',catalog['snapshot'],*args,**kwargs)
    design=agenda.get('experimentalDesign',{})
    if design.get('candidates'):
        yield add('thermal','Experimental design',design['status'],design['plan']['objective'],
                  f"Planning target of {design['plan']['targetRMSE']} percentage points RMSE.",
                  'Prospective scenario estimates only. No calibration or measurements.',
                  'experimental_design.json / '+design['id'],plan=design['plan'],selected=design['selected'])
    uncertainty=agenda.get('uncertainty',{})
    for c in uncertainty.get('conditions',[]):
        lo,hi=c['observable']['interval']
        yield add('thermal','Uncertainty analysis','Planning scenarios',c['label'],
                  f"Central 95% of assumed readings from {lo:+.2f}% to {hi:+.2f}%.",
                  uncertainty['plan']['scope'],'uncertainty.json / '+c['label'],plan=uncertainty['plan'],scenario=c)
    for name,module in agenda.get('precision',{}).get('modules',{}).items():
        for row in module['cases']:
            yield add(name,'Adaptive precision',row['status'],row['layout']+' / '+row['original'],
                      f"Trial {row['index']} at {row['setting']}, {len(row['attempts'])} decimal attempts.",
                      'Numerical correction on the stored input only.','precision.json / '+row['trial'],correction=row)
    for name,module in agenda.get('adversarial',{}).get('modules',{}).items():
        yield add(name,'Adversarial verification','Findings' if module['findings'] else 'No misses sampled',
                  'Solver stress search',f"{len(module['findings'])} findings in {len(module['trials'])} trials.",
                  'Finite search over simulation inputs.','adversarial.json / '+name,
                  findings=[module['trials'][i] for i in module['findings']])
    for name,row in agenda.get('executionChecks',{}).get('modules',{}).items():
        if row['cases']:
            yield add(name,'Execution checks',row['status'],'Expansion solver traces',
                      f"{len(row['cases'])} cases at absolute tolerance {row['tolerance']}.",
                      'Only the recorded simulation inputs and runs are covered.',
                      'execution_checks.json / '+name,verification=row)
    for name,row in agenda.get('proofCompletion',{}).get('modules',{}).items():
        for claim,statement in row.get('claims',{}).items():
            yield add(name,'Proof completion',row['status'],statement,row['assumptions'],row['remaining'],
                      row['file']+' / '+claim,parent=row['parent'],target=row['target'],
                      sourceSHA256=row['sha256'],axioms=row.get('axioms',{}).get(claim))
    for name,row in agenda.get('expansionProofs',{}).get('modules',{}).items():
        for claim,detail in row.get('claims',{}).items():
            yield add(name,'Expansion proof',row['status'],detail['statement'],detail['assumptions'],
                      'Conditional mathematics only. No software or physical verification.',
                      row['file']+' / '+claim,plan=row['plan'],sourceSHA256=row['sha256'],
                      axioms=row.get('axioms',{}).get(claim))
    for exp in agenda.get('expansion',{}).get('experiments',[]):
        plan,result=exp['plan'],exp['result']
        rule=next(c for c in plan['candidates'] if c['rule']==plan['selected'])
        yield add(plan['module'],'Theory expansion',result['verdict'],rule['description'],
                  f"{len(result['misses'])} misses in {len(result['rows'])} new cases.",
                  'Simulations only. Earlier boundary misses were used for selection.',
                  'expansion.json / '+exp['id'],experiment=exp)
    for exp in agenda.get('generalization',{}).get('experiments',[]):
        plan,result=exp['plan'],exp['result']
        misses=sum(len(g['misses']) for g in result['groups'] if g['probe'])
        yield add(plan['module'],'Theory generalization',result['verdict'],plan['scope'],
                  plan['probe']+f' {misses} probe misses.','Sampled simulations only.',
                  'generalization.json / '+exp['id'],experiment=exp)
    for rev in agenda.get('refinement',{}).get('revisions',[]):
        plan,result=rev['plan'],rev['result']
        rule=next(c for c in plan['candidates'] if c['rule']==plan['selected'])
        yield add(plan['module'],'Theory refinement',result['verdict'],plan['equation'],rule['description'],
                  'Simulation only. '+plan['scope'],'refinement.json / '+rev['id'],revision=rev)
    for exp in agenda.get('validation',{}).get('experiments',[]):
        plan,result=exp['plan'],exp['result']
        for claim,outcome in zip(plan['claims'],result['outcomes'],strict=True):
            yield add(plan['module'],'Discovery validation','Matched' if outcome['passed'] else 'Mismatch',
                      claim['claim'],result['decision'],'Simulation only. No physical evidence.',
                      'validation.json / '+claim['id'],outcome=outcome,planSHA256=exp['planSHA256'])
    for row in agenda.get('novelty',{}).get('items',[]):
        yield add(row['module'],'Novelty assessment',row['classification'],row['claim'],row['action'],
                  row['scope'],'novelty.json / '+row['id'],assessment=row)
    discovery=agenda.get('theoremSearch',{})
    for name,module in discovery.get('modules',{}).items():
        import theorem_search
        for search in module['searches']:
            label=module['variables'][search['axis']]
            if 'counterexample' in search:
                yield add(name,'Conjecture','Counterexample',
                          f"Difference of order {search['order']} in {label}",
                          'The unrestricted sign conjecture failed an exact rational test.',
                          module['scope'],'director.json / theoremSearch / '+name,search=search)
            for branch in search['branches']:
                proof=discovery['results'][branch['claim']]
                yield add(name,'Theorem search',proof['status'],theorem_search.statement(module,search,branch),
                          module['equation'],module['scope'],'proofs/conjectures.lean / '+branch['claim'],
                          branch=branch,proof=proof,job=module['job'])
    for name,s in studies.items():
        review=s['review']
        h=s.get('hypothesis') or {}
        yield add(name,'Hypothesis',h.get('verdict','Exploratory'),h.get('question') or s['target'],
                  s['note'],' '.join(review['limitations']),'summary.json / studies / '+name,
                  finding=review['id'],maturity=review['maturity'],hypothesis=h)
    for name,module in tests.items():
        for case in module['cases']:
            for key in ('sweep','stress'):
                run=case.get(key)
                if not run:
                    continue
                c=run['counts']
                status='Counterexample' if c['loss'] else 'Unresolved' if c['unresolved'] else 'No observed loss'
                yield add(name,'Stress test',status,f"{name.title()} design {case['rank']} vs {module['control']}",
                          f"{run['parameter']} / {c['loss']} losses, {c['unresolved']} unresolved. Worst setting {run['worst']['setting']}.",
                          module['scope'],f"falsification.json / {name} / rank {case['rank']} / {key}",
                          counts=c,worst=run['worst'],design=case['design'])
    for row in comparisons:
        yield add(row['target'],'Transfer',row['verdict'],row['source'].title()+' to '+row['target'].title(),
                  counts(row['nominal'])+f" Adjusted p = {row['adjustedP']:.4g}.",
                  'Internal matched-pair simulation. Stress settings reuse the same pairs.',
                  'cross_lab.json / result / comparisons',comparison=row)
    for job in jobs:
        if job['state']=='Recorded' and job['plan']['kind']=='equation':
            p,r=job['plan'],job['result']
            yield add(job['name'],'Equation search',r.get('verdict','Solver review required'),
                      p['search']['leaders'][0]['equation'],job['reason'],p['scope']+' Formal status / '+equation_proofs.get(job['name'],{}).get('status','not evaluated')+'.',
                      'director.json / '+job['id'],previous=p['previous'],search=p['search'],result=r,formalCheck=equation_proofs.get(job['name']))
        if job['state']=='Recorded' and job['plan']['kind']=='theory':
            p,r=job['plan'],job['result']
            yield add(job['name'],'Explanation test',r.get('verdict','Solver review required'),
                      p['claim'],p['mechanism'],p['limit'],'director.json / '+job['id'],
                      previous=p['previous'],basis=p['kindOfEvidence'],derivation=p['derivation'],result=r)
        if job['state']=='Recorded' and job['plan']['kind']=='campaign':
            p,r=job['plan'],job['result']
            yield add(job['name'],'Campaign round',r.get('decision','Solver review required'),
                      p['title'],job['reason'],'Adaptive simulation. Reserved settings are checked only once.',
                      'director.json / '+job['id'],previous=p['previous'],settings=p['settings'],
                      candidates=p['candidates'],result=r)
        if job['state']!='Recorded' or job['plan']['kind']!='transfer':
            continue
        for source in job['activeSources']:
            r=job['result']['comparisons'][source]
            yield add(job['name'],'Director follow-up',r['direction'],source.title()+' to '+job['name'].title(),
                      counts(r)+' '+r['action']+'.','Internal follow-up. A nomination still requires independent confirmation.',
                      'director.json / '+job['id']+'/'+source,comparison=r)


def sync(folder):
    path=folder/'reviews.sqlite'
    if not path.exists():
        return 0
    added=0
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as src,closing(db_for(folder)) as db:
        for rid,meta in src.execute('SELECT id,meta FROM rounds'):
            source=json.loads(meta)['package']
            if db.execute('SELECT 1 FROM sources WHERE id=?',(source,)).fetchone():
                continue
            raw=src.execute('SELECT evidence FROM rounds WHERE id=?',(rid,)).fetchone()[0]
            if sha256(raw).hexdigest()!=source:
                raise ValueError('Pinned review package changed.')
            added+=save(db,source,raw,review_rows(raw))
    return added


def rule_name(rule):
    return ('Prefer higher ' if rule['direction']==1 else 'Prefer lower ')+rule['label']+(
            ' when the original feature differs by one' if rule['limit'] else ' on decisive pairs')


def station_rows(data):
    plan=data['plan']
    scope='Demonstration' if plan['demonstration'] else 'Station campaign'
    def add(*args,**kwargs):
        return record(scope,plan['snapshot'],plan['target'],*args,**kwargs)
    limit='Local numerical evidence. No verification of physical performance or independent operators.'
    title=plan['source'].title()+' to '+plan['target'].title()
    audit=data['audit']['analysis']
    yield add('Sensitivity',audit['verdict'],title,counts(data['result']['challenge'])+' Fresh station pairs.',
              limit,'campaign.json / audit / analysis',campaign=data['id'],finding=plan['finding'])
    rev=data['revision']
    p=rev['proposal']
    for trial in p['trials']:
        winner=trial==p['winner']
        outcome=rev['outcome']['verdict'] if winner else 'Not selected'
        yield add('Rule revision',outcome,rule_name(trial['rule']),
                  f"Earlier pairs / {len(trial['fixes'])} fixes, {len(trial['regressions'])} regressions.",
                  'Training performance alone cannot establish improvement. '+limit,
                  'campaign.json / revision / proposal / trials',trial=trial,selected=winner,
                  followUp=[{k:v for k,v in r.items() if k!='scores'} for r in rev['outcome']['rows']] if winner else [])
    for loss in p['losses']:
        i=loss['pair']
        yield add('Counterexample','Counterexample',f'{title} / earlier pair {i}',
                  'Original rule lost at settings '+', '.join(map(str,loss['failed']))+'.',
                  'An individual loss does not refute an average effect. '+limit,
                  'campaign.json / revision / proposal / losses',loss=loss,designs=plan['fresh'][i-1])
    info=data.get('confirmation')
    if not info:
        return
    rule=rule_name(p['winner']['rule'])
    scope_note='Only decisive disagreements. Settings share pairs. '+limit
    for row in info['result']['rows']:
        scores=row['returns']
        yield add('Confirmation',row['decision'],rule+' / setting '+str(row['setting']),
                  counts(row)+' '+row['stop']+'.',scope_note,'campaign.json / confirmation / result / rows',
                  plan=info['binding']['plan'],**{k:v for k,v in row.items() if k!='returns'})
        for i,r in enumerate(scores,1):
            if r['sign']<0:
                yield add('Counterexample','Counterexample',f"Confirmation pair {i} / setting {row['setting']}",
                          rule+' lost to the original rule.',scope_note,'campaign.json / confirmation / result / rows',
                          pair=data['design']['protocol']['pairs'][i-1],scores=r['scores'])


def remember(folder,data,replay,bundle):
    if data['result']['state']!='Complete' or not data.get('revision'):
        return 0
    source=lab.digest(data)
    with closing(db_for(folder)) as db:
        if db.execute('SELECT 1 FROM sources WHERE id=?',(source,)).fetchone():
            return 0
        replay(data)
        return save(db,source,bundle(data),station_rows(data))


def query(folder,body):
    if body['op']=='sync':
        return dict(added=sync(folder))
    with closing(db_for(folder)) as db:
        if body['op']=='archive':
            row=db.execute('SELECT digest,archive FROM sources WHERE id=?',(body.get('source'),)).fetchone()
            if not row or sha256(row[1]).hexdigest()!=row[0]:
                raise ValueError('Missing or changed archive.')
            return row[1]
        entries=[]
        for key,source,raw,stamp,digest in db.execute('''SELECT e.id,e.source,e.body,s.added,s.digest
                FROM entries e JOIN sources s ON s.id=e.source ORDER BY s.rowid DESC,e.rowid'''):
            item=json.loads(raw)
            if not isinstance(item,dict) or source!=item.get('source') or lab.digest(item)!=key:
                raise ValueError('Knowledge record changed.')
            entries.append(dict(item,id=key,added=stamp,archiveSHA256=digest))
        return dict(entries=entries)


if __name__=='__main__':
    import argparse
    import research_grid as grid
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data',type=Path,default=grid.ROOT/'data')
    parser.add_argument('--demo',type=Path)
    args=parser.parse_args()
    args.data.mkdir(exist_ok=True,parents=True)
    print('Review entries added',sync(args.data))
    if args.demo:
        with ZipFile(args.demo) as z:
            data=json.loads(z.read('campaign.json'))
        if data['plan']['demonstration'] is not True:
            raise ValueError('Only demonstration archives can be imported here.')
        print('Demonstration entries added',remember(args.data,data,grid.replay,grid.evidence_bundle))
