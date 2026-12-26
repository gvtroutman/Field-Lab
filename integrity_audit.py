"""Independent arithmetic and consistency checks on qwxrk lab research packages.

Read archive data only. Never extract or import code from a submitted ZIP.
"""
import argparse
from datetime import datetime
from hashlib import sha256
from html import escape
import json
import math
from pathlib import Path
from statistics import fmean
from zipfile import ZipFile, BadZipFile

SIM = {'thermal','water','acoustic','network','emergence','lattice'}
TOL = dict(shape=0, roman=0, galaxy=.0011, wise=.25, red=1e-7)
MODULES = SIM | set(TOL) | {'color','tess'}
LEVELS = ('Automated experiment','Replayable analysis','Controlled comparison',
          'Independent numerical verification','Statistical rigor','Validated model',
          'Independent experimental data','External replication','Independent expert review',
          'Repeated predictive accuracy')


def digest(value, compact=False):
    options = dict(separators=(',',':')) if compact else {}
    return sha256(json.dumps(value,sort_keys=True,allow_nan=False,**options).encode()).hexdigest()


def close(x,y):
    return (type(x) in (int,float) and type(y) in (int,float) and math.isfinite(x)
            and math.isfinite(y) and math.isclose(x,y,abs_tol=1e-13,rel_tol=1e-10))


def distance(x,y):
    if isinstance(x,list) and isinstance(y,list) and len(x)==len(y):
        return max(distance(a,b) for a,b in zip(x,y))
    if not close(x,x) or not close(y,y):
        raise ValueError('Invalid numeric value or shape')
    return abs(x-y)


def statistics_check(studies, results):
    # Rebuild directional contrasts directly from rows, including exclusions.
    family = {}
    for name,study in studies.items():
        h = results[name]['hypothesis']
        if not h or not study.get('followup'):
            continue
        effects, excluded = [], []
        for i,batch in enumerate(study['followup']):
            low, high = [], []
            for row in batch:
                (high if row[h['column']]>h['threshold'] else low).append(row[-1])
            if min(len(low),len(high)) < 2:
                excluded.append(i)
            else:
                effects.append([i,h['direction']*(fmean(high)-fmean(low))])
        n = len(effects)
        wins = sum(v>0 for _,v in effects)
        p = sum(math.comb(n,k) for k in range(wins,n+1))/2**n if n else None
        family[name] = dict(batchEffects=effects,excluded=excluded,positive=wins,p=p,
                            reversals=[i for i,x in effects if x<0])
    previous = 0
    for rank,t in enumerate(sorted(family.values(),key=lambda t: 1 if t['p'] is None else t['p'])):
        t.update(familySize=len(family),adjustedP=None)
        if t['p'] is not None:
            previous = max(previous,min(1,(len(family)-rank)*t['p']))
            t['adjustedP'] = previous
    return family


def forecast(name,study,run,out):
    errors, notes = out['errors'], out['warnings']
    p,r = run['plan'],run['result']
    if p['module']!=name or p['target']!=study['target'] or digest(p,True)!=run['commitment']:
        errors.append('Forecast commitment or target mismatch.')
    locked,scored = (datetime.fromisoformat(run[k]) for k in ('locked','scored'))
    if not locked.tzinfo or not scored.tzinfo or locked>scored:
        errors.append('Invalid forecast chronology.')
    if p['mode']=='insufficient':
        notes.append('No scored holdout.')
        return
    y = r['actual']
    if not y or len(y)!=r['n'] or r['status']!='scored' or len(p['features'])!=len(y):
        errors.append('Holdout sample count mismatch.')
    if name in SIM:
        train, test = p['trainDesigns'],p['designs']
        if (p['mode']!='simulation' or len(train)!=192 or len(test)!=128 or len(y)!=128
                or len(set(map(tuple,train+test)))!=len(train+test)):
            errors.append('Duplicate designs, training leakage or invalid simulation split.')
        followup = set(map(tuple,study.get('designs',[])))
        if followup:
            out['overlap'] = {label:len(set(map(tuple,rows)) & followup)
                              for label,rows in [('training',train),('holdout',test)]}
            for label,n in out['overlap'].items():
                if n:
                    notes.append(f'Follow-up simulations share {n} distinct designs with the {label} set. '
                                 'Do not count both exercises as independent evidence.')
        picks = p['picks']
        if (p['pool'],p['budget'])!=(8,2) or set(picks)!={'model','linear','random'}:
            errors.append('Unexpected selection budget or missing comparator.')
        best = {}
        for method,groups in picks.items():
            if len(groups)!=16:
                errors.append('Incorrect pool count.')
            best[method] = []
            for i,pair in enumerate(groups):
                pool = range(8*i,8*i+8)
                if len(pair)!=2 or len(set(pair))!=2 or not all(j in pool for j in pair):
                    errors.append('Unequal or invalid selection budget.')
                    return
                if method!='random' and pair!=sorted(pool,key=lambda j:-p['predictions'][method][j])[:2]:
                    errors.append('Selection differs from frozen ranking.')
                best[method].append(max(y[j] for j in pair))
            if not close(fmean(best[method]),r['search']['meanBest'][method]):
                errors.append('Incorrect search score for '+method+'.')
        gaps = [a-b for a,b in zip(best['model'],best['random'])]
        wins,losses = sum(g>1e-12 for g in gaps),sum(g< -1e-12 for g in gaps)
        if any(r['search'][k]!=v for k,v in dict(pools=16,wins=wins,losses=losses,ties=16-wins-losses).items()):
            errors.append('Search win counts disagree with outcomes.')
    else:
        groups = [g for g in study['groups'] if g]
        cut = len(groups)*4//5
        train = sum(groups[:cut],[])
        test = sum(groups[cut:],[])
        if (p['mode']!='retrospective' or p['cut']!=cut or p['trainingHash']!=digest(train,True)
                or p['features']!=[v[:-1] for v in test] or y!=[v[-1] for v in test]):
            errors.append('Retrospective split or labels disagree with archived groups.')
        shared = set(map(tuple,train)) & set(map(tuple,test))
        if shared:
            notes.append(f'{len(shared)} distinct complete rows recur across splits. Check subject identities.')
        notes.append('Retrospective split. Confirm on new independently collected data.')
    if len(train)!=p['training']:
        errors.append('Training count mismatch.')
    for method in ('model','linear','median'):
        pred = p['predictions'][method]
        if len(pred)!=len(y):
            errors.append('Incorrect prediction count.')
            continue
        delta = [a-b for a,b in zip(pred,y)]
        metrics = dict(mae=fmean(map(abs,delta)),bias=fmean(delta),rmse=math.sqrt(fmean(x*x for x in delta)))
        if any(not close(v,r['metrics'][method][k]) for k,v in metrics.items()):
            errors.append('Incorrect forecast metrics for '+method+'.')
    out['mae'] = {k:r['metrics'][k]['mae'] for k in ('model','linear','median')}
    if r['metrics']['model']['mae']>=r['metrics']['median']['mae']:
        notes.append('Model error is at least as large as the median baseline.')


def inspect_module(name,study,s,result,bench,run,stats,out):
    errors,notes = out['errors'],out['warnings']
    v = s['review']
    checks = result['checks']
    out.update(reported=v['maturity'],assumption=s['note'],cases=len(checks),flagged=[])
    if (v['inputSHA256']!=digest(study) or v['module']!=name or s['target']!=study['target']
            or any(s[k]!=x for k,x in result.items()) or len(checks)!=len(study['cases'])
            or len(s['ids'])!=len(checks) or not checks):
        errors.append('Study inputs, cases or published results disagree.')
    for i,(case,c) in enumerate(zip(study['cases'],checks)):
        expected = case.get('expected',case.get('score'))
        if 'computed' not in c and c['agrees'] is False:
            out['flagged'].append(s['ids'][i])
            continue
        tol = max(50,.25*abs(expected)) if name=='tess' else TOL.get(name,1e-8)
        err = distance(expected,c['computed'])
        if c['expected']!=expected or c['tolerance']!=tol or not close(c['error'],err) or c['agrees'] is not (err<=tol):
            errors.append(f'Case {i+1} has an incorrect reference, error or tolerance decision.')
        if err>tol:
            out['flagged'].append(s['ids'][i])
        elif tol and err>.9*tol:
            notes.append(f'Case {i+1} is within 10% of the numerical tolerance boundary.')
    if out['flagged']:
        notes.append(f"{len(out['flagged'])} numerical disagreements. Inspect the flagged cases.")
    failures = 0
    for row in bench['rows']:
        values = row.get('values',{})
        residuals = {k:distance(x,row['expected']) for k,x in values.items()}
        ok = 'independent' in values and values.keys()==row['errors'].keys() and max(residuals.values())<=1e-8
        if row['passed'] is not ok or any(not close(row['errors'][k],x) for k,x in residuals.items()):
            errors.append('Benchmark arithmetic disagrees for '+row['label']+'.')
        failures += not ok
    total = len(bench['rows'])
    passed = bool(total and failures==0)
    if (bench['tolerance']!=1e-8 or bench['total']!=total or bench['failed']!=failures
            or bench['passed'] is not passed or s['benchmark']!={k:x for k,x in bench.items() if k!='rows'}):
        errors.append('Benchmark summary mismatch.')
    controlled = name in SIM and bool(checks) and all('check' in c for c in study['cases'])
    if controlled:
        diffs = [dict(case=i,nominal=c['score']-c['check']['baseline'],stressed=c['check']['retest']-c['check']['control'])
                 for i,c in enumerate(study['cases'])]
        if diffs!=v['differences'] or not v['baseline']:
            errors.append('Baseline or stress comparison mismatch.')
        if any(min(d['nominal'],d['stressed'])<=0 for d in diffs):
            notes.append('At least one design failed to beat its control in both conditions.')
    verified = bool(checks) and not out['flagged'] and passed
    out['supported'] = 2+int(controlled)+int(controlled and verified)
    evidence = dict(zip(LEVELS,[True,True,controlled,verified]+[None]*6))
    if v['evidence']!=evidence or v['maturity']!=out['supported']:
        errors.append('Maturity or evidence flags disagree with the numerical and control requirements.')
    if v['status']!='Exploratory' or (v['novelty']!='Unresolved' and not v.get('assessment')):
        errors.append('Unsupported finding status or novelty claim.')
    if not controlled:
        notes.append('Matched controls are missing.')
    if not passed:
        notes.append('Numerical benchmark failures require investigation.')
    h = result['hypothesis'] or {}
    out['interval'] = (h.get('test') or {}).get('interval')
    if h:
        groups = [g for g in study['groups'] if g]
        cut = len(groups)*2//3
        for segment,blocks in [('train',groups[:cut]),('test',groups[cut:])]:
            high,low = [],[]
            for group in blocks:
                for row in group:
                    (high if row[h['column']]>h['threshold'] else low).append(row[-1])
            x = h[segment]
            if min(len(high),len(low))<2:
                if x is not None:
                    errors.append('Contrast reported without adequate observations.')
                continue
            delta = fmean(high)-fmean(low)
            if (x['counts']!=[len(high),len(low)] or not close(x['delta'],delta)
                    or not close(x['high'],fmean(high)) or not close(x['low'],fmean(low))):
                errors.append('Contrast mismatch in '+segment+'.')
            if segment=='train' and h['direction']!=(1 if delta>0 else -1):
                errors.append('Hypothesis direction disagrees with training data.')
        verdict = 'Insufficient evidence'
        if out['interval']:
            lo,hi = out['interval']
            if not lo<=hi:
                errors.append('Invalid contrast interval.')
            left,right = sorted([lo*h['direction'],hi*h['direction']])
            verdict = 'Direction repeated' if left>0 else 'Direction reversed' if right<0 else 'Inconclusive'
        if h['verdict']!=verdict:
            errors.append('Held-out conclusion disagrees with its interval.')
    if not out['interval']:
        notes.append('No held-out contrast interval available.')
    if stats:
        t = h['challenge']
        for k,x in stats.items():
            if k=='batchEffects':
                ok = len(x)==len(t[k]) and all(i==j and close(a,b) for (i,a),(j,b) in zip(x,t[k]))
            else:
                ok = t[k]==x or close(t[k],x)
            if not ok:
                errors.append('Fresh batch statistic mismatch for '+k+'.')
        out.update(adjustedP=stats['adjustedP'],excluded=len(stats['excluded']),batches=len(study['followup']))
        if stats['excluded']:
            notes.append(f"{out['excluded']} of {out['batches']} batches lacked sufficient observations on both sides.")
        if stats['adjustedP'] is None or stats['adjustedP']>.05:
            notes.append('Fresh simulation support does not meet the corrected 5% threshold.')
    elif 'challenge' in h:
        errors.append('Fresh claim has no supporting batches.')
    else:
        notes.append('No fresh directional confirmation test.')
    fault = run['result']['faults']
    if (fault['detected']!=len(checks) or fault['missed'] or fault['errors']
            or fault['cleanFlagged']!=len(out['flagged']) or fault['cleanAccepted']+fault['cleanFlagged']!=len(checks)):
        errors.append('Injected fault detection or clean case counts failed.')
    forecast(name,study,run,out)

BAD = (KeyError,IndexError,TypeError,ValueError,ArithmeticError,AttributeError,RecursionError)


def audit(inputs,summary,results,challenges,benchmarks):
    report = dict(snapshot=summary['snapshot'],errors=[],modules={})
    errors = report['errors']
    studies = inputs['studies']
    if not studies or any(set(v)!=set(studies) for v in
            (summary['studies'],results['results'],challenges['runs'],benchmarks)):
        errors.append('Module coverage differs between evidence files.')
    report['missing'] = sorted(MODULES-set(studies))
    if digest([inputs,results,summary['studies'],summary['sources'],challenges,summary['advanced']])!=summary['snapshot']:
        errors.append('Snapshot fingerprint mismatch.')
    if summary['transfer']!=results['transfer']:
        errors.append('Transfer results disagree.')
    try:
        family = statistics_check(studies,results['results'])
    except BAD as exc:
        errors.append('Unable to reconstruct statistical family. '+str(exc))
        family = {}
    for name,study in studies.items():
        out = report['modules'][name] = dict(errors=[],warnings=[])
        try:
            s = summary['studies'][name]
            result = results['results'][name]
            bench = benchmarks[name]
            key = digest([name,study,result,summary['sources'],bench])
            if s['review']['id']!='QWX-'+name.upper()+'-'+key[:16]:
                out['errors'].append('Study identity mismatch.')
            inspect_module(name,study,s,result,bench,challenges['runs'][name],family.get(name),out)
        except BAD as exc:
            out['errors'].append('Incomplete or malformed evidence. '+str(exc))
    return report


def failed(report):
    return bool(report['errors'] or any(v['errors'] for v in report['modules'].values()))


def inspect_zip(path, replay=False):
    report = dict(snapshot='unavailable',errors=[],modules={},missing=[])
    try:
        with ZipFile(path) as z:
            names = z.namelist()
            if len(names)!=len(set(names)) or sum(f.file_size for f in z.infolist())>512*1024**2:
                raise ValueError('Duplicate entries or oversized package.')
            def read(k):
                return json.loads(z.read(k+'.json'))
            manifest = read('SHA256')
            problems = []
            if set(names)!=set(manifest)|{'SHA256.json'}:
                problems.append('Manifest coverage mismatch.')
            for name,h in manifest.items():
                if sha256(z.read(name)).hexdigest()!=h:
                    problems.append('File changed. '+name)
            args = [read(k) for k in ('inputs','summary','results','challenges','benchmarks')]
            inputs,summary,results,challenges,bench = args
            report = audit(*args)
            report['errors'].extend(problems)
            for name,h in summary['sources']['sha256'].items():
                if manifest.get(name)!=h:
                    report['errors'].append('Source mismatch. '+name)
            if read('advanced')!=summary['advanced']:
                report['errors'].append('Advanced solver summary differs.')
            if 'audit.json' in names and read('audit')!=report:
                report['errors'].append('Stored audit differs from independent reconstruction.')
            if 'cross_lab.py' in summary['sources']['sha256']:
                transfers = read('cross_lab')
                if digest(transfers,True)!=challenges.get('crossLabSHA256'):
                    report['errors'].append('Cross-lab transfer record changed.')
                if replay:
                    import cross_lab
                    report['crossLabComparisons'] = cross_lab.replay(transfers)
            if 'director.py' in summary['sources']['sha256']:
                agenda = read('director')
                if 'equation_proofs.py' in summary['sources']['sha256']:
                    import equation_proofs
                    if digest(agenda['equationProofs'],True)!=challenges.get('equationProofSHA256'):
                        report['errors'].append('Equation proof commitment changed.')
                    equation_proofs.validate(agenda,z.read)
                if 'theorem_search.py' in summary['sources']['sha256']:
                    import theorem_search
                    if digest(agenda['theoremSearch'],True)!=challenges.get('theoremSearchSHA256'):
                        report['errors'].append('Theorem discovery commitment changed.')
                    theorem_search.validate(agenda,z.read)
                if 'novelty.py' in summary['sources']['sha256']:
                    import novelty
                    if digest(agenda['novelty'],True)!=challenges.get('noveltySHA256') or read('novelty')!=agenda['novelty']:
                        report['errors'].append('Novelty commitment changed.')
                    if read('literature')!={k:dict(refs=s['refs'],review=s['review'].get('assessment'))
                                            for k,s in summary['studies'].items()}:
                        report['errors'].append('Literature snapshot differs.')
                    novelty.validate(agenda,summary['studies'])
                if 'discovery_validation.py' in summary['sources']['sha256']:
                    import discovery_validation
                    if digest(agenda['validation'],True)!=challenges.get('validationSHA256') or read('validation')!=agenda['validation']:
                        report['errors'].append('Discovery validation commitment changed.')
                    discovery_validation.validate(agenda)
                if 'theory_refinement.py' in summary['sources']['sha256']:
                    import theory_refinement
                    if digest(agenda['refinement'],True)!=challenges.get('refinementSHA256') or read('refinement')!=agenda['refinement']:
                        report['errors'].append('Theory refinement commitment changed.')
                    theory_refinement.validate(agenda)
                if 'theory_generalization.py' in summary['sources']['sha256']:
                    import theory_generalization
                    if digest(agenda['generalization'],True)!=challenges.get('generalizationSHA256') or read('generalization')!=agenda['generalization']:
                        report['errors'].append('Theory generalization commitment changed.')
                    theory_generalization.validate(agenda)
                if 'theory_expansion.py' in summary['sources']['sha256']:
                    import theory_expansion
                    if digest(agenda['expansion'],True)!=challenges.get('expansionSHA256') or read('expansion')!=agenda['expansion']:
                        report['errors'].append('Theory expansion commitment changed.')
                    theory_expansion.validate(agenda)
                if 'expansion_proofs.py' in summary['sources']['sha256']:
                    import expansion_proofs
                    if digest(agenda['expansionProofs'],True)!=challenges.get('expansionProofSHA256') or read('expansion_proofs')!=agenda['expansionProofs']:
                        report['errors'].append('Expansion proof commitment changed.')
                    expansion_proofs.validate(agenda,z.read)
                if 'proof_completion.py' in summary['sources']['sha256']:
                    import proof_completion
                    if digest(agenda['proofCompletion'],True)!=challenges.get('proofCompletionSHA256') or read('proof_completion')!=agenda['proofCompletion']:
                        report['errors'].append('Proof completion commitment changed.')
                    proof_completion.validate(agenda,z.read)
                if 'execution_checks.py' in summary['sources']['sha256']:
                    import execution_checks
                    if digest(agenda['executionChecks'],True)!=challenges.get('executionChecksSHA256') or read('execution_checks')!=agenda['executionChecks']:
                        report['errors'].append('Execution check commitment changed.')
                    execution_checks.validate(agenda,z.read)
                if 'adversarial.py' in summary['sources']['sha256']:
                    import adversarial
                    if digest(agenda['adversarial'],True)!=challenges.get('adversarialSHA256') or read('adversarial')!=agenda['adversarial']:
                        report['errors'].append('Adversarial search commitment changed.')
                    adversarial.validate(agenda,z.read)
                if 'precision.py' in summary['sources']['sha256']:
                    import precision
                    if digest(agenda['precision'],True)!=challenges.get('precisionSHA256') or read('precision')!=agenda['precision']:
                        report['errors'].append('Precision evidence commitment changed.')
                    precision.validate(agenda,z.read)
                if 'uncertainty.py' in summary['sources']['sha256']:
                    import uncertainty
                    if digest(agenda['uncertainty'],True)!=challenges.get('uncertaintySHA256') or read('uncertainty')!=agenda['uncertainty']:
                        report['errors'].append('Uncertainty commitment changed.')
                    uncertainty.validate(agenda,z.read)
                if 'experimental_design.py' in summary['sources']['sha256']:
                    import experimental_design
                    if digest(agenda['experimentalDesign'],True)!=challenges.get('experimentalDesignSHA256') or read('experimental_design')!=agenda['experimentalDesign']:
                        report['errors'].append('Experimental design commitment changed.')
                    experimental_design.validate(agenda,z.read)
                evidence = {key:agenda[key] for key in ('policy','blocked','review')}
                evidence['jobs'] = [{k:v for k,v in j.items() if k!='allocation'} for j in agenda['jobs']]
                if digest(evidence,True)!=challenges.get('directorSHA256') or agenda['snapshot']!=summary['snapshot']:
                    report['errors'].append('Director evidence changed.')
                if (sum(j['allocation'] for j in agenda['jobs'])!=agenda['spent'] or
                        not 0<=agenda['spent']<=agenda['policy']['budget']<=2048 or
                        any(j['allocation'] not in (0,j['cost']) for j in agenda['jobs'])):
                    report['errors'].append('Invalid director budget.')
                if replay:
                    import director
                    report['directorJobs'] = director.replay(agenda,inputs,read('audit'),transfers,read('falsification'))
            if 'falsification.py' in summary['sources']['sha256']:
                stress = read('falsification')
                if stress['inputSHA256']!=digest(inputs) or set(stress['modules'])!=SIM.intersection(inputs['studies']):
                    report['errors'].append('Falsification input or coverage mismatch.')
                if replay:
                    import falsification
                    report['falsificationCases'] = falsification.replay(inputs,stress)
        if replay:
            import replicate, external_replay, blind_challenges, challenge_targets, solver_bench
            actual_results = json.loads(json.dumps(replicate.analyze(inputs),allow_nan=False))
            diff = list(external_replay.diff(results,actual_results))
            actual = solver_bench.suite(inputs)
            for name,b in bench.items():
                if [(v['label'],v['passed']) for v in b['rows']]!=[(v['label'],v['passed']) for v in actual[name]['rows']]:
                    diff.append('benchmarks/'+name)
            blind_challenges.replay(inputs,challenges)
            challenge_targets.verify(inputs,challenges)
            report['replay'] = 'Differences' if diff else 'Matched'
            report['errors'].extend('Replay mismatch. '+v for v in diff[:30])
    except BAD+(OSError,BadZipFile,RuntimeError,ImportError) as exc:
        report['errors'].append('Audit incomplete. '+str(exc))
    return report


def panel(report):
    def esc(x):
        return escape(str(x))
    count = sum(len(v['errors']) for v in report['modules'].values())+len(report['errors'])
    parts = [f'<h2>Scientific integrity audit</h2><p>{len(report["modules"])} modules · {count} errors · '
             f'Numerical replay · {esc(report.get("replay","separate check"))}</p>',
             '<p>Levels reflect documented controls and numerical checks only. All modules still need independent validation, expert review and repeated predictive evidence. '
             'Intervals below concern held-out feature contrasts. They exclude model and measurement uncertainty.</p>']
    if report['missing']:
        parts.append('<p>Absent modules · '+esc(', '.join(report['missing']))+'</p>')
    for error in report['errors']:
        parts.append('<p class="bad">'+esc(error)+'</p>')
    for name,v in sorted(report['modules'].items()):
        parts.append('<details><summary>'+esc(name.title())+' · Reported '+esc(v.get('reported','?'))+
                     '/10 · Rubric '+esc(v.get('supported','?'))+'/10 · '+str(len(v['errors']))+' errors · '+
                     str(len(v['warnings']))+' limitations</summary>')
        parts.append('<p>'+esc(v.get('assumption',''))+'</p>')
        if v.get('mae'):
            parts.append('<p>Mean absolute error · '+' · '.join(
                esc(k)+' '+esc(format(x,'.6g') if type(x) in (int,float) else 'invalid') for k,x in v['mae'].items())+'</p>')
        if v.get('interval'):
            parts.append('<p>95% contrast interval · '+esc(v['interval'])+'</p>')
        if 'adjustedP' in v:
            parts.append('<p>Holm-adjusted p · '+esc(v['adjustedP'])+'</p>')
        if v.get('flagged'):
            parts.append('<p>Review cases · '+esc(', '.join(map(str,v['flagged'])))+'</p>')
        for key,kind in [('errors','bad'),('warnings','note')]:
            parts.extend('<p class="'+kind+'">'+esc(msg)+'</p>' for msg in v[key])
        parts.append('</details>')
    return ''.join(parts)


def page(report):
    return """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Scientific integrity | qwxrk lab</title><style>
body{font:16px/1.55 system-ui;background:#f4f5f1;color:#162e33;max-width:940px;margin:40px auto;padding:0 5%;overflow-wrap:anywhere}
details{background:white;padding:16px;border:1px solid #cfded9;border-radius:10px;margin:10px 0}summary{cursor:pointer;color:#086a5e;font-weight:600}
.bad{color:#a34122;font-weight:bold}.note{border-left:3px solid #bd9241;padding-left:12px}h2{font-size:32px}</style>
<b>qwxrk lab</b>""" + panel(report) + '<p>Snapshot · '+escape(str(report['snapshot']))+'</p></html>'


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('package',type=Path)
    parser.add_argument('--replay',action='store_true',help='Also rerun trusted local numerical implementations.')
    parser.add_argument('--out',type=Path,default=Path('audit-output'))
    args = parser.parse_args()
    report = inspect_zip(args.package,args.replay)
    args.out.mkdir(exist_ok=True,parents=True)
    (args.out/'audit.json').write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf8')
    (args.out/'audit.html').write_text(page(report),encoding='utf8')
    print(len(report['modules']),'modules.',report['errors'][:4])
    for name,v in report['modules'].items():
        if v['errors']:
            print(name,v['errors'][:5])
    raise SystemExit(int(failed(report)))
