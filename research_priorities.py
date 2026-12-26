"""Deterministic scheduling from pinned evidence. Replay needs only the frozen policy."""
from io import BytesIO
import json
from zipfile import ZipFile

import cross_lab as lab


def signature(rule):
    return [rule['index'],rule['direction']]


def snapshot(folder):
    # Imports stay local so replay works without the coordinator or its databases.
    import knowledge_base as kb
    kb.sync(folder)
    entries=kb.query(folder,dict(op='knowledge'))['entries']
    facts=[]
    saved={}
    packages={}
    for r in entries:
        if r['scope'] not in ('Review snapshot','Station campaign'):
            continue
        packages.setdefault(r['source'],[]).append(r)
    for source,records in sorted(packages.items()):
        raw=kb.query(folder,dict(op='archive',source=source))
        with ZipFile(BytesIO(raw)) as z:
            if records[0]['scope']=='Review snapshot':
                if kb.sha256(raw).hexdigest()!=source:
                    raise ValueError('Review source mismatch.')
                transfer=json.loads(z.read('cross_lab.json'))
                agenda=json.loads(z.read('director.json'))
                jobs={j['id']:j for j in agenda['jobs'] if j['state']=='Recorded' and 'error' not in j['result']}
                for key,j in jobs.items():
                    if lab.digest(j['plan'])!=key:
                        raise ValueError('Archive plan mismatch.')
                    old=saved.get(key)
                    if old and old['result']!=j['result']:
                        raise ValueError('Conflicting results for one frozen director experiment.')
                    if not old:
                        saved[key]=dict(source=source,locked=j['locked'],scored=j['scored'],result=j['result'])
            else:
                campaign=json.loads(z.read('campaign.json'))
                if campaign['plan']['demonstration'] or lab.digest(campaign)!=source:
                    raise ValueError('Station source mismatch.')
        for r in records:
            item=dict(id=r['id'],module=r['module'],kind=r['kind'],status=r['status'],title=r['title'])
            if r['kind'] in ('Transfer','Director follow-up'):
                target=r['module']
                if r['kind']=='Transfer':
                    src=r['evidence']['comparison']['source']
                    rule=transfer['plan']['sources'][src]['rule']
                    setting=transfer['plan']['protocol']['settings'][target][0]
                else:
                    key,src=r['path'].split(' / ')[-1].split('/')
                    plan=jobs[key]['plan']
                    rule=plan['rules'][src]
                    setting=plan['setting']
                item.update(origin=src,rule=signature(rule),setting=setting,
                            model=lab.digest(transfer['plan']['protocol']['code']))
            elif r['kind']=='Stress test':
                item['detail']=r['detail']
            elif r['kind']=='Confirmation':
                item['setting']=r['evidence']['setting']
                item['study']=campaign['design']['fingerprint']
            facts.append(item)
    return dict(facts=sorted(facts,key=lambda r:r['id']),saved=saved)


def prioritize(work,memory,transfers,disabled):
    if not memory or work['blocked']:
        return work
    modules={r['name'] for r in work['review']}-set(disabled)
    facts=[f for f in memory['facts'] if f['module'] in modules and f.get('origin') not in disabled]
    questions=[]
    def ask(priority,name,title,action,refs):
        questions.append(dict(priority=priority,name=name,title=title,action=action,
                              records=sorted({r['id'] for r in refs})))
    model=lab.digest(transfers['plan']['protocol']['code'])
    for job in work['jobs']:
        p=job['plan']
        if p['kind']!='transfer':
            continue
        target=job['name']
        for src in job['activeSources']:
            refs=[r for r in facts if r['module']==target and r.get('origin')==src
                  and r['rule']==signature(p['rules'][src]) and r['setting']==p['setting'] and r['model']==model]
            if not refs:
                continue
            title=src.title()+' to '+target.title()
            directions={r['status'] for r in refs}|{p['original'][src]}
            if {'Transferred','Reversed'}<=directions:
                ask(110,target,title,'Opposing transfer results. Check sampling and controls before a new independent test.',refs)
                job['priority']=110
                job['reason']='Resolve opposing directions for a matched rule and setting.'
                job.setdefault('conflicts',[]).append(src)
            elif directions=={'Inconclusive'}:
                ask(75,target,title,'Unresolved transfer. Estimate power before obtaining new pairs.',refs)
                if job['priority']<75:
                    job.update(priority=75,reason='Resolve an unanswered transfer question on a distinct sample.')
            elif directions=={'Reversed'}:
                ask(30,target,title,'Reversed direction. Change the hypothesis or conditions before retesting.',refs)
            elif 'Inconclusive' in directions:
                ask(80,target,title,'Support differs between samples. Check uncertainty and sample composition.',refs)
    for name in sorted(modules):
        group=[f for f in facts if f['module']==name]
        losses=[r for r in group if r['kind']=='Stress test' and r['status']=='Counterexample']
        if losses:
            ask(85,name,losses[0]['title']+' / failure conditions',losses[0]['detail']+' Test a changed design against the same control.',losses)
        for r in group:
            if r['kind']=='Hypothesis' and r['status'] in ('Inconclusive','Direction reversed','Exploratory'):
                ask(70,name,r['title'],'Check the split and obtain a separate sample before making a claim.',[r])
            if r['kind']=='Confirmation' and r['status'] in ('Rejected','Unresolved'):
                ask(90,name,r['title'],'Review failed pairs and revise the rule or power target before another experiment.',[r])
    work['jobs'].sort(key=lambda j:(-j['priority'],j['name'],j['id']))
    questions.sort(key=lambda q:(-q['priority'],q['name'],q['title']))
    for row in work['review']:
        row['questions']=[q for q in questions if q['name']==row['name']]
    return work
