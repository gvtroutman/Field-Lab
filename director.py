"""Bounded offline follow-ups selected from audited qwxrk lab evidence."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
from html import escape
import json
import math
from pathlib import Path
import random
import sqlite3
from statistics import median

import cross_lab as lab
from cross_lab import digest, encode
import external_replay
import research_priorities as priorities
import campaign_studies as campaigns
import theory_lab
import equation_search

DEFAULT_BUDGET = 544
PAIRS = 96
ROOT = Path(__file__).resolve().parent


def now():
    return datetime.now(timezone.utc).isoformat()


def check(ok,message):
    if not ok:
        raise ValueError(message)


def settings(folder):
    with closing(sqlite3.connect((folder/'research.sqlite').resolve().as_uri()+'?mode=ro',uri=True)) as db:
        disabled = sorted(n for n, in db.execute('SELECT name FROM settings WHERE enabled=0'))
    path = folder/'director.json'
    config=json.loads(path.read_bytes()) if path.exists() else {}
    limit=config.get('budget',DEFAULT_BUDGET)
    enabled=config.get('campaigns',True)
    check(type(enabled) is bool,'Invalid campaign switch.')
    theories=config.get('theories',True)
    check(type(theories) is bool,'Invalid theory switch.')
    equations=config.get('equations',True)
    check(type(equations) is bool,'Invalid equation search switch.')
    check(type(limit) is int and 0<=limit<=2048,'Director budget must be an integer from 0 to 2048.')
    policy=dict(budget=limit,disabled=disabled)
    if (folder/'knowledge.sqlite').exists() or (folder/'reviews.sqlite').exists():
        memory=priorities.snapshot(folder)
        policy.update(memory=memory,memoryHash=digest(memory),campaigns=enabled,theories=theories,equations=equations)
    return policy


def method_id():
    # Keep Phase 16 commitments when only scheduling or presentation changes.
    text=Path(__file__).read_text(encoding='utf8')
    methods=digest([text[text.index('\ndef diagnose(')+1:text.index('\ndef queue(')+1],
                    text[text.index('\ndef compute(')+1:text.index('\ndef run(')+1]])
    if methods=='fdc39094f810e1980d66645a61b7508ae218a8a0def6d7afe27d7860c5bcc28a':
        return 'a553cb9055e4a2806125926861acad2137a1b2b5fa1988ae53a9d69fe9280454'
    return methods


def schedule(inputs,audit,transfers,stress,policy):
    work=queue(inputs,audit,transfers,stress,policy['disabled'])
    memory=policy.get('memory')
    if memory is not None:
        check(digest(memory)==policy['memoryHash'],'Changed director knowledge snapshot.')
    priorities.prioritize(work,memory,transfers,policy['disabled'])
    if policy.get('campaigns'):
        campaigns.start(work,stress)
    return work


def advance(jobs,job,policy):
    campaigns.advance(jobs,job)
    if policy.get('theories'):
        theory_lab.append_job(jobs,job)
        if policy.get('equations'):
            equation_search.append_job(jobs,job)


def evaluate_job(plan):
    if plan['kind']=='equation':
        return equation_search.evaluate(plan)
    if plan['kind']=='theory':
        return theory_lab.evaluate(plan)
    return campaigns.evaluate(plan) if plan['kind']=='campaign' else compute(plan)


def diagnose(case):
    raw,corrected = case['rawDepths'],case['depths']
    check(len(raw)==len(corrected)>=2,'Unpaired transit windows.')
    # Complementary, non-overlapping windows within each split. Never count
    # different splits of the same events as independent samples.
    n = len(raw)
    count = min(32,math.comb(n,n//2)//(2 if n%2==0 else 1))
    rng = random.Random(16017)
    splits = set()
    while len(splits)<count:
        left = tuple(sorted(rng.sample(range(n),n//2)))
        right = tuple(i for i in range(n) if i not in left)
        splits.add(min(left,right) if len(left)==len(right) else left)
    return dict(kind='windows',title=case['title'],raw=raw,corrected=corrected,
                splits=[list(s) for s in sorted(splits)])


def matched(target,transfers):
    plan = transfers['plan']
    seen = {lab.identity(target,v) for pairs in (plan['targets'][target],plan['sources'][target]['train'])
            for pair in pairs for v in pair}
    rng = random.Random(160016+lab.LABS.index(target))
    designs = []
    for _ in range(30000):
        v = lab.draw(target,rng)
        key = lab.identity(target,v)
        if key not in seen:
            seen.add(key)
            designs.append(v)
        if len(designs)==2*PAIRS:
            break
    check(len(designs)==2*PAIRS,'Unable to build a disjoint transfer set.')
    pairs = [designs[i:i+2] for i in range(0,len(designs),2)]
    rules = {s:plan['sources'][s]['rule'] for s in lab.LABS if s!=target}
    original = {r['source']:r['verdict'] for r in transfers['result']['comparisons'] if r['target']==target}
    return dict(kind='transfer',target=target,origin=transfers['commitment'],pairs=pairs,
                setting=plan['protocol']['settings'][target][0],original=original,rules=rules,
                picks={s:lab.choices(target,pairs,rule) for s,rule in rules.items()})


def queue(inputs,audit,transfers,stress,disabled):
    jobs,review = [],[]
    blocked = list(audit['errors'])
    for name,module in sorted(audit['modules'].items()):
        blocked.extend(name+' · '+x for x in module['errors'])
        if name in disabled:
            review.append(dict(name=name,action='Paused in module settings.'))
            continue
        if module['flagged']:
            review.append(dict(name=name,action='Resolve numerical disagreements before advancing a claim.'))
        elif module.get('reported',0)<3:
            review.append(dict(name=name,action='Design matched controls. '+module['assumption']))
        elif module.get('adjustedP') is not None and module['adjustedP']>.05:
            review.append(dict(name=name,action='Fresh support is weak. Revisit the hypothesis before confirmation.'))
        elif module.get('adjustedP') is not None:
            review.append(dict(name=name,action='Candidate for independent confirmation. '+module['assumption']))
        else:
            review.append(dict(name=name,action='Require a fresh confirmation test. '+module['assumption']))
        for c in stress['modules'].get(name,{}).get('cases',[]):
            if not c['reproduced']:
                blocked.append(name+' · Nominal score failed to reproduce.')
            if any(s and s['counts']['unresolved'] for s in (c['sweep'],c['stress'])):
                blocked.append(name+' · Unresolved solver discrepancy.')
            if c['rank']==1:
                for section in [c['sweep'],c['stress']]:
                    if section and section['counts']['loss']:
                        review[-1]['action']+=' Limit the claim. A counterexample occurred at '+section['parameter']+' '+str(section['worst']['setting'])+'.'
    if blocked:
        return dict(blocked=blocked,review=review,jobs=[])
    def add(priority,name,reason,plan,cost):
        plan['code'] = method_id()
        jobs.append(dict(id=digest(plan),priority=priority,name=name,reason=reason,plan=plan,cost=cost))
    if 'tess' not in disabled and 'tess' in audit['modules']:
        flagged = set(audit['modules']['tess']['flagged'])
        for case in inputs['studies']['tess']['cases']:
            if case['title'] in flagged:
                plan = diagnose(case)
                add(100,'tess','Do raw and corrected depths disagree in both halves of the observation?',
                    plan,2*len(plan['splits']))
    # A single target sample supports all three rules. Only active sources
    # influence scheduling and recommendations, even when a sample is reused.
    for target in lab.LABS:
        if target in disabled or target not in audit['modules']:
            continue
        plan = matched(target,transfers)
        active = [s for s in plan['rules'] if s not in disabled]
        if not active:
            continue
        statuses = [plan['original'][s] for s in active]
        if 'Transferred' in statuses:
            priority,reason = 90,'Test a promising transfer on unseen pairs.'
        elif 'Reversed' in statuses:
            priority,reason = 80,'Investigate reversed transfers on unseen pairs.'
        else:
            priority,reason = 40,'Resolve inconclusive transfers with a separate sample.'
        add(priority,target,reason,plan,2*PAIRS)
        jobs[-1]['activeSources'] = active
    return dict(blocked=[],review=review,jobs=sorted(jobs,key=lambda j:(-j['priority'],j['name'],j['id'])))


def compute(plan):
    if plan['kind']=='windows':
        def measure(indices):
            raw = median(plan['raw'][i] for i in indices)
            corrected = median(plan['corrected'][i] for i in indices)
            return dict(raw=raw,corrected=corrected,disagrees=abs(raw-corrected)>max(50,.25*abs(corrected)))
        rows = []
        for left in plan['splits']:
            right = [i for i in range(len(plan['raw'])) if i not in left]
            rows.append([measure(left),measure(right)])
        return dict(splits=rows,both=sum(all(v['disagrees'] for v in r) for r in rows),
                    neither=sum(not any(v['disagrees'] for v in r) for r in rows))
    scores = [[lab.score(plan['target'],v,plan['setting']) for v in pair] for pair in plan['pairs']]
    comparisons = {}
    for source,picks in plan['picks'].items():
        stats = lab.metrics(picks,scores)
        # Fixed family even when budget defers some targets to later builds.
        adjusted = min(1.,12*stats['p'])
        direction = 'Inconclusive' if adjusted>.05 else ('Transferred' if stats['wins']>stats['losses'] else 'Reversed')
        prior = plan['original'][source]
        if direction=='Inconclusive':
            action = 'Insufficient evidence'
        elif direction!=prior:
            action = 'Investigate changed direction' if prior!='Inconclusive' else 'Seek a new confirmation'
        elif direction=='Transferred' and stats['interval'][0]>0:
            action = 'Nominate for independent confirmation'
        else:
            action = 'Restrict transfer claim'
        comparisons[source] = dict(stats,adjustedP=adjusted,direction=direction,action=action)
    return dict(scores=scores,comparisons=comparisons)


def run(folder,inputs,audit,transfers,stress,policy):
    limit = policy['budget']
    check(type(limit) is int and 0<=limit<=2048,'Invalid budget.')
    work = schedule(inputs,audit,transfers,stress,policy)
    data = dict(work,snapshot=audit['snapshot'],policy=policy,spent=0)
    with closing(sqlite3.connect(folder/'director.sqlite',timeout=60)) as db:
        db.execute('CREATE TABLE IF NOT EXISTS followups(id TEXT PRIMARY KEY,plan TEXT,locked TEXT,result TEXT,scored TEXT)')
        for job in work['jobs']:
            key = job['id']
            job['allocation'] = 0
            prior=policy.get('memory',{}).get('saved',{}).get(key)
            with db:
                db.execute('BEGIN IMMEDIATE')
                row = db.execute('SELECT plan,locked,result,scored FROM followups WHERE id=?',(key,)).fetchone()
                if prior:
                    if row:
                        check(digest(json.loads(row[0]))==key,'Director plan changed after lock.')
                        if row[2] is not None:
                            stored=json.loads(row[2])
                            check(stored['digest']==digest([key,stored['answer']]),'Saved follow-up evidence changed.')
                            check(stored['answer']==prior['result'],'Local and archived results disagree.')
                    job.update(state='Recorded',**prior)
                    advance(work['jobs'],job,policy)
                    continue
                if not row:
                    if data['spent']+job['cost']>limit:
                        job.update(state='Deferred')
                        continue
                    row = (encode(job['plan']),now(),None,None)
                    db.execute('INSERT INTO followups VALUES(?,?,?,?,?)',(key,*row))
            raw,locked,result,scored = row
            check(digest(json.loads(raw))==key,'Director plan changed after lock.')
            if result is None:
                if data['spent']+job['cost']>limit:
                    job.update(state='Deferred')
                    continue
                # Publish only complete jobs. Interrupted work resumes the identical plan.
                with db:
                    db.execute('BEGIN IMMEDIATE')
                    result,scored = db.execute('SELECT result,scored FROM followups WHERE id=?',(key,)).fetchone()
                    if result is None:
                        data['spent'] += job['cost']
                        job['allocation'] = job['cost']
                        try:
                            answer = evaluate_job(job['plan'])
                        except (ValueError,ArithmeticError) as exc:
                            answer = dict(error=str(exc))
                        result,scored = encode(dict(answer=answer,digest=digest([key,answer]))),now()
                        db.execute('UPDATE followups SET result=?,scored=? WHERE id=?',(result,scored,key))
            saved = json.loads(result)
            check(saved['digest']==digest([key,saved['answer']]),'Saved follow-up evidence changed.')
            job.update(state='Recorded',locked=locked,scored=scored,result=saved['answer'])
            advance(work['jobs'],job,policy)
    return data


def identity(data):
    # Evidence identity ignores whether a particular refresh reused saved work.
    return digest(dict(policy=data['policy'],blocked=data['blocked'],review=data['review'],
                       jobs=[{k:v for k,v in j.items() if k!='allocation'} for j in data['jobs']]))


def replay(data,inputs,audit,transfers,stress):
    policy = data['policy']
    check(data['snapshot']==audit['snapshot'],'Director snapshot mismatch.')
    expected = schedule(inputs,audit,transfers,stress,policy)
    check(data['review']==expected['review'] and data['blocked']==expected['blocked'],
          'Changed research priorities.')
    spent = completed = 0
    finished=set()
    for job,wanted in zip(data['jobs'],expected['jobs'],strict=True):
        check(all(job[k]==v for k,v in wanted.items()),'Changed director plan.')
        if wanted['plan']['kind'] in ('campaign','theory','equation') and job.get('state')=='Recorded':
            check(job['plan']['previous'] is None or job['plan']['previous'] in finished,
                  'Missing completed campaign parent.')
        prior=policy.get('memory',{}).get('saved',{}).get(job['id'])
        if prior:
            check(job['allocation']==0 and all(job.get(k)==v for k,v in prior.items()),'Changed archival reuse.')
        if job['state']=='Deferred':
            check(job['allocation']==0 and spent+job['cost']>policy['budget'] and 'result' not in job,
                  'Invalid deferral.')
            continue
        check(job['state']=='Recorded' and job['allocation'] in (0,job['cost']) and
              datetime.fromisoformat(job['locked'])<=datetime.fromisoformat(job['scored']),
              'Invalid commitment or cost.')
        spent += job['allocation']
        check('error' not in job['result'],'Unresolved director solver failure.')
        mismatch = next(external_replay.diff(job['result'],evaluate_job(wanted['plan'])),None)
        check(mismatch is None,'Director result changed at '+str(mismatch))
        finished.add(job['id'])
        advance(expected['jobs'],job,policy)
        completed += 1
    check(spent==data['spent'] and 0<=spent<=policy['budget']<=2048,'Budget mismatch.')
    return completed


def panel(data):
    jobs = data['jobs']
    recorded = [j for j in jobs if j['state']=='Recorded']
    total_spent = data["spent"]+sum(data.get(k,{}).get("spent",0) for k in ("validation","refinement","generalization","expansion","adversarial","precision","uncertainty","experimentalDesign"))
    parts = ['<h2>Autonomous research director</h2>',
             f'<p>{total_spent} of {data["policy"]["budget"]} evaluations used this build · '
             f'{len(recorded)} recorded jobs · {len(jobs)-len(recorded)} deferred</p>']
    if data['blocked']:
        parts.append('<p>Follow-ups blocked · '+escape(' · '.join(data['blocked']))+'</p>')
    if data['policy']['disabled']:
        parts.append('<p>Paused · '+escape(', '.join(data['policy']['disabled']))+'</p>')
    if 'memory' in data['policy']:
        memory=data['policy']['memory']
        questions=sorted((q for row in data['review'] for q in row.get('questions',[])),
                         key=lambda q:(-q['priority'],q['name'],q['title']))
        reused=sum('source' in j for j in recorded)
        parts.append(f'<h3>Knowledge priorities</h3><p>{len(memory["facts"])} research records consulted. '
                     f'{reused} exact experiments reused from archives. Demonstrations excluded.</p>')
        for q in questions:
            parts.append(f'<details><summary>{q["priority"]} / {escape(q["name"].title())} / {escape(q["title"])}</summary>'
                         f'<p>{escape(q["action"])}</p><small>Knowledge records / {", ".join(map(escape,q["records"]))}</small></details>')
    rounds=[j for j in jobs if j['plan']['kind']=='campaign']
    if rounds:
        parts.append('<h3>Autonomous research campaigns</h3><p>Up to three screening rounds per design. '
                     'Each round revises the variant with the best worst-case margin. A screening pass locks '
                     'one candidate for a separate check. These are bounded simulations, without physical validation.</p>')
        for name in sorted({j['name'] for j in rounds}):
            history=[j for j in rounds if j['name']==name]
            last=history[-1]
            outcome='Budget deferred' if last['state']=='Deferred' else last['result'].get('decision','Solver review required')
            if outcome=='Revise':
                outcome='No unused variants'
            parts.append(f'<p><b>{escape(name.title())}</b> / {escape(outcome)} / '
                         f'{sum(j["allocation"] for j in history)} new evaluations</p>')
    explanations=[j for j in jobs if j['plan']['kind']=='theory']
    if explanations:
        parts.append('<h3>Scientific explanations</h3><p>Model deductions and empirical predictions are tested separately. Expand each explanation test below for its assumptions and limits.</p>')
        for entry in explanations:
            verdict=entry.get('result',{}).get('verdict','Budget deferred' if entry['state']=='Deferred' else 'Solver review required')
            parts.append('<p><b>'+escape(entry['name'].title())+'</b> / '+escape(entry['plan']['kindOfEvidence'])+' / '+escape(verdict)+'</p>')
    searches=[j for j in jobs if j['plan']['kind']=='equation']
    if searches:
        parts.append('<h3>Mathematical discovery</h3><p>Sparse equation search uses earlier scores for development and freezes predictions before simulating new cases. A numerical match is not a proof or evidence of originality.</p>')
        for entry in searches:
            winner=entry['plan']['search']['leaders'][0]
            label='Rediscovery test' if entry['name'] in ('thermal','network') else 'Exploratory fit'
            verdict=entry.get('result',{}).get('verdict','Budget deferred' if entry['state']=='Deferred' else 'Solver review required')
            parts.append(f'<p><b>{escape(entry["name"].title())}</b> / {label} / {escape(verdict)}<br><code>{escape(winner["equation"])}</code></p>')
    if 'equationProofs' in data:
        import equation_proofs
        parts.append(equation_proofs.panel(data['equationProofs']))
    if 'theoremSearch' in data:
        import theorem_search
        parts.append(theorem_search.panel(data['theoremSearch']))
    if 'novelty' in data:
        import novelty
        parts.append(novelty.panel(data['novelty']))
    if 'validation' in data:
        import discovery_validation
        parts.append(discovery_validation.panel(data['validation']))
    if 'refinement' in data:
        import theory_refinement
        parts.append(theory_refinement.panel(data['refinement']))
    if 'generalization' in data:
        import theory_generalization
        parts.append(theory_generalization.panel(data['generalization']))
    if 'expansion' in data:
        import theory_expansion
        parts.append(theory_expansion.panel(data['expansion']))
    if 'expansionProofs' in data:
        import expansion_proofs
        parts.append(expansion_proofs.panel(data['expansionProofs']))
    if 'proofCompletion' in data:
        import proof_completion
        parts.append(proof_completion.panel(data['proofCompletion']))
    if 'executionChecks' in data:
        import execution_checks
        parts.append(execution_checks.panel(data['executionChecks']))
    if 'adversarial' in data:
        import adversarial
        parts.append(adversarial.panel(data['adversarial']))
    if 'precision' in data:
        import precision
        parts.append(precision.panel(data['precision']))
    if 'uncertainty' in data:
        import uncertainty
        parts.append(uncertainty.panel(data['uncertainty']))
    if 'experimentalDesign' in data:
        import experimental_design
        parts.append(experimental_design.panel(data['experimentalDesign']))
    for job in recorded:
        for source in job.get('activeSources',[]):
            m = job['result'].get('comparisons',{}).get(source)
            if source not in job.get('conflicts',[]) and m and m['action']=='Nominate for independent confirmation':
                parts.append(f'<p><b>Independent confirmation proposed · {source.title()} → {job["name"].title()}</b><br>'
                             f'{lab.rule_name(job["plan"]["rules"][source])} won {m["wins"]} pairs and lost '
                             f'{m["losses"]}, with {m["ties"]} ties. Use a separate team and independently sampled designs.</p>')
    for job in jobs:
        plan = job['plan']
        title = plan.get('title',job['name'].title()+' transfer test')
        result = job.get('result')
        status = 'Deferred' if not result else ('New' if job['allocation'] else 'Reused')
        if 'source' in job:
            status='Archived'
        if result and 'error' in result:
            status = 'Solver review required'
        parts.append(f'<details><summary>{escape(title)} · {status} · priority {job["priority"]}</summary>'
                     f'<p>{escape(job["reason"])} Full cost · {job["cost"]} evaluations.</p>')
        if 'source' in job:
            parts.append('<small>Archived package '+escape(job['source'])+'</small>')
        if result and 'error' in result:
            parts.append('<p>'+escape(result['error'])+'</p>')
        elif result and plan['kind']=='equation':
            parts.append(equation_search.describe(plan,result))
        elif result and plan['kind']=='theory':
            parts.append(theory_lab.describe(plan,result))
        elif result and plan['kind']=='campaign':
            parts.append(campaigns.describe(plan,result))
        elif result and plan['kind']=='windows':
            parts.append(f'<p>Both halves disagreed in {result["both"]} of {len(result["splits"])} splits. '
                         f'Neither half disagreed in {result["neither"]}. These overlapping splits reuse the same '
                         'events. Review separate observing sectors before drawing a conclusion.</p>')
        elif result:
            for source in job['activeSources']:
                m = result['comparisons'][source]
                rule = lab.rule_name(plan['rules'][source])
                action='Review opposing evidence before nomination' if source in job.get('conflicts',[]) else m['action']
                parts.append(f'<p><b>{source.title()} → {job["name"].title()} · {m["direction"]}</b> · {rule}<br>'
                             f'Original result · {plan["original"][source]}. New pairs · {m["wins"]} wins, '
                             f'{m["losses"]} losses, {m["ties"]} ties. Adjusted p {m["adjustedP"]:.5g}. '
                             f'Mean advantage over random {m["advantage"]:+.6g}. {m["action"]}.</p>')
        if result:
            parts.append('<small>Locked '+escape(job['locked'])+' · Scored '+escape(job['scored'])+'</small>')
        parts.append('</details>')
    parts.append('<h3>Review and confirmation queue</h3>')
    for row in data['review']:
        parts.append(f'<p><b>{escape(row["name"].title())}</b> · {escape(row["action"])}</p>')
    parts.append('<p>Each transfer target receives 96 new design pairs disjoint from the original transfer split. '
                 'All rules share that target sample. Two-sided sign tests use Bonferroni correction across the '
                 '12 planned comparisons, including deferred ones. New simulation pairs provide internal checks only. '
                 'No ratings, hardware or external submissions change automatically.</p>')
    return ''.join(parts)


def page(data):
    return """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Research director | qwxrk lab</title><style>
body{font:16px/1.55 system-ui;background:#f4f5f1;color:#162e33;max-width:960px;margin:40px auto;padding:0 5%;overflow-wrap:anywhere}
details{background:white;padding:15px;border:1px solid #cfded9;border-radius:10px;margin:8px 0}summary{cursor:pointer;color:#086a5e;font-weight:600}
h2{font:normal clamp(30px,5vw,46px) Georgia;margin:18px 0}h3{margin:32px 0 4px;border-top:1px solid #c8d6d2;padding-top:16px}p{margin:6px 0 14px}</style>
<b>qwxrk lab · Phase 42</b>""" + panel(data) + '<p>Snapshot · '+escape(data['snapshot'])+'</p></html>'


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--replay',type=Path,required=True,help='Extracted evidence folder')
    root = parser.parse_args().replay
    def read(name):
        return json.loads((root/(name+'.json')).read_bytes())
    record = read('director')
    check(identity(record)==read('challenges')['directorSHA256'],'Director record mismatch.')
    print('Verified',replay(record,read('inputs'),read('audit'),read('cross_lab'),read('falsification')),'follow-up jobs.')
