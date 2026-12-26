"""Bounded local snapshot, replication and evidence packaging."""
import os
for key in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'):os.environ[key]='1'
import json
import hashlib
import scipy
import sqlite3
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from itertools import combinations
from zipfile import ZipFile,ZIP_DEFLATED
import numpy as np
import modules
import research
import learning
import replicate
import solver_bench
import literature
import prior_art
import proof_bundle
import equation_proofs
import theorem_search
import novelty
import discovery_validation
import theory_refinement
import theory_generalization
import theory_expansion
import expansion_proofs
import proof_completion
import execution_checks
import adversarial
import precision
import uncertainty
import experimental_design
import blind_challenges
import challenge_targets
import advanced_solvers
import integrity_audit
import falsification
import cross_lab
import director
import observatory

ROOT=Path(__file__).resolve().parent
SEED=571402
NOTES={
 'thermal':'The model fixes surface conductance. Compare airflow and radiation before extrapolating to hardware.',
 'water':'Routing has a fixed capacity and loss per step. Compare real rainfall rates, tilt and infiltration.',
 'lattice':'Linear bars have no buckling or joint failure. Compare stability under compressive loads.',
 'network':'The outage score measures connectivity. Compare capacity limits and cascading failures.',
 'acoustic':'Resistance is fixed. Check measured viscous losses and oblique incidence.',
 'emergence':'Activity targets were selected by the designer. Compare entropy on larger grids.',
 'color':'The calculated contrast score requires an independent perceptual study.',
 'shape':'The replication checks topology only. Descriptor invariance and catalog novelty remain open.',
 'wise':'Linear motion excludes parallax. Check against a joint motion and parallax fit.',
 'tess':'A raw dip at the same time does not identify a planet. Compare independent sectors and centroid shifts.',
 'galaxy':'Vote agreement verifies catalog arithmetic. Compare blind classifications and image resolution.',
 'roman':'A second match checks position only. Blending and resolution can change morphology.',
 'red':'Flux ratios use the same exposures. Compare extinction-corrected photometry and spectroscopy.'
}


def transfer_inputs():
    rng=np.random.default_rng(SEED)
    base=[[i,(i+1)%12] for i in range(12)]
    grid=[[i,j] for i,j in combinations(range(16),2) if j>=4 and abs(i%4-j%4)+abs(i//4-j//4)==1]
    data={'source':[],'target':[],'seed':SEED}
    for name,pool,fixed,k in [('source',research.CHORDS,base,4),('target',research.DIAGONALS,grid,10)]:
        while len(data[name])<128:
            variants=[]
            for _ in range(8):
                if name=='source':
                    # Hold total cable length as well as chord count fixed.
                    edges=[(i,(i+length)%12) for length,i in zip((2,3,4,5),rng.integers(12,size=4).tolist())]
                else:
                    edges=[pool[i] for i in rng.choice(len(pool),k,replace=False)]
                coverage=len({i for edge in edges for i in edge})
                variants.append(dict(view=fixed+edges,coverage=coverage))
            pair=sorted(variants,key=lambda v:v['coverage'])
            if pair[0]['coverage']<pair[-1]['coverage']:
                data[name].append([pair[0],pair[-1]])
    return data


def snapshot(folder):
    db=sqlite3.connect((folder/'research.sqlite').resolve().as_uri()+'?mode=ro',uri=True)
    studies={}
    try:
        db.execute('BEGIN')
        for name,text in db.execute('SELECT name,data FROM leaders ORDER BY name'):
            if name not in modules.MODULES:continue
            samples=db.execute('SELECT id,rows FROM samples WHERE name=? ORDER BY seq DESC LIMIT 96',(name,)).fetchall()[::-1]
            cases=json.loads(text)[:3]
            if not cases:continue
            if name in research.CONTROLS:
                for row in cases:
                    row.pop('check',None)
                    research.check(name,row)
            studies[name]=dict(cases=cases,features=learning.FEATURES[name],target=learning.TARGET[name],
                evaluations=db.execute('SELECT sum(n) FROM jobs WHERE name=?',(name,)).fetchone()[0],
                groups=[json.loads(row) for _,row in samples],jobs=[j for j,_ in samples])
    finally:db.close()
    for r in studies.get('shape',{}).get('cases',[]):
        mesh=modules.model(r['seed'],r['index'])
        r.update(expected=r['handles'],vertices=len(mesh.vertices),faces=mesh.faces.tolist())
    for name in research.BOUNDS:
        if name not in studies:continue
        study=studies[name]
        hypothesis=replicate.hypothesize(study)
        if not hypothesis:continue
        # New uniform draws from a separate stream, screened after locking the threshold.
        rng=np.random.default_rng(SEED+list(research.BOUNDS).index(name))
        batches=[]
        designs=[]
        for _ in range(16):
            batch=[]
            for _ in range(12):
                v,_=research.propose(name,rng,[],False,0)
                result=research.evaluate(name,v)
                designs.append(v.tolist())
                batch.append([*map(float,research.features(name,v)),float(result[0]) if result else 0.])
            batches.append(batch)
        study.update(followup=batches,designs=designs,simulationSeed=SEED+list(research.BOUNDS).index(name))
    if observatory.PYTHON.exists() and (folder/'sky'/'report.json').exists():
        with tempfile.TemporaryDirectory() as d:
            output=Path(d)/'measurements.json'
            subprocess.run([str(observatory.PYTHON),str(ROOT/'study_inputs.py'),str(folder/'sky'),str(output)],check=True,timeout=180)
            studies.update(json.loads(output.read_text()))
    return dict(studies=studies,transfer=transfer_inputs(),seed=SEED)


LEVELS = ('Automated experiment', 'Replayable analysis', 'Controlled comparison',
          'Independent numerical verification', 'Statistical rigor', 'Validated model',
          'Independent experimental data', 'External replication', 'Independent expert review',
          'Repeated predictive accuracy')


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,allow_nan=False).encode()).hexdigest()


def review(name, study, result, sources, benchmark):
    checks = result['checks']
    verified = bool(checks) and all(c['agrees'] for c in checks) and benchmark['passed']
    baseline = research.reference(name) if name in research.CONTROLS else None
    comparisons = [dict(case=i, nominal=row['score']-row['check']['baseline'],
                        stressed=row['check']['retest']-row['check']['control'])
                   for i,row in enumerate(study['cases']) if 'check' in row and baseline]
    controlled = bool(comparisons) and len(comparisons)==len(study['cases'])
    # The packaged replay covers captured quantities only. Higher levels need additional evidence.
    evidence = [True, True, controlled, verified] + [None]*6
    level = evidence.index(False) if False in evidence else 4
    h = result['hypothesis'] or {}
    limitations = [NOTES[name]]
    if not benchmark['passed']:
        limitations.append('Solver benchmark failed. Inspect benchmarks.json before interpreting results.')
    if not verified:
        limitations.append('Numerical verification incomplete or failed.')
    if any(min(c['nominal'],c['stressed']) <= 0 for c in comparisons):
        limitations.append('At least one case failed to beat the control in both conditions.')
    if h.get('verdict') != 'Direction repeated':
        limitations.append('Held-out support is missing, inconclusive or reversed.')
    test = h.get('challenge', {})
    if test.get('adjustedP') is None or test['adjustedP'] > .05 or h.get('freshVerdict') != 'Direction repeated':
        limitations.append('Fresh simulation support is absent or insufficient.')
    if test.get('reversals'):
        limitations.append('Some simulation batches reversed the predicted direction.')
    identity = digest([name,study,result,sources,benchmark])
    return dict(id='QWX-'+name.upper()+'-'+identity[:16], module=name,
                maturity=level, evidence=dict(zip(LEVELS,evidence)), limitations=limitations,
                baseline=baseline, differences=comparisons, evaluations=study.get('evaluations'),
                inputs='inputs.json#/studies/'+name, inputSHA256=digest(study),
                novelty='Unresolved', status='Exploratory', environmentMeasurements=None)


NEXT_CONTROL={
    'shape':'Compare against known meshes at matched resolution. Check handle counts and descriptor stability.',
    'color':'Compare neutral and adapted conditions with a fixed palette and a prespecified contrast target.',
    'wise':'Use stationary reference stars with matched brightness and observation cadence.',
    'tess':'Compare matched off-transit windows and injected transits. Investigate the flagged raw and corrected depths.',
    'galaxy':'Reserve a blinded reference set matched for brightness and image resolution.',
    'roman':'Compare with shifted catalog positions to measure chance associations.',
    'red':'Compare with reference stars matched for brightness, extinction and crowding.'
}


def dashboard(summary,challenges,audit,stress,transfers,agenda):
    from report_view import NAMES,advanced_html
    modules={}
    for name,s in summary['studies'].items():
        review=s['review']
        level=review['maturity']
        run=challenges['runs'][name]
        plan=run['plan']
        if level==2:
            action=NEXT_CONTROL.get(name,'Include matched baseline and stress comparisons for every case.')
        elif level==3:
            action='Resolve the flagged numerical checks and benchmark discrepancies before interpreting gains.'
        else:
            action='Preregister an independent confirmation, uncertainty budget and correction for repeated selection. '+s['note']
        modules[name]=dict(title=NAMES.get(name,name.title()),id=review['id'],level=level,
            evidence=review['evidence'],blocker=f'Level {level+1} · {LEVELS[level]}',action=action,
            limits=review['limitations'],novelty=review['novelty'],proof=s['proof']['status'],
            checks=f"{s['benchmark']['total']-s['benchmark']['failed']} of {s['benchmark']['total']} benchmarks passed",
            flagged=[label for label,c in zip(s['ids'],s['checks']) if not c['agrees']],
            cases=len(s['checks']),mode=plan['mode'],target=s['target'],training=plan.get('training'),
            predicted=plan.get('predictions',{}).get('model'),result=run['result'],
            locked=run['locked'],scored=run['scored'],commitment=run['commitment'])
    data=dict(modules=modules,created=summary['created'],snapshot=summary['snapshot'],advanced=summary['advanced'],
              history=challenges['history'],recovery=challenges['knownAnswers'])
    payload=json.dumps(data,allow_nan=False).replace('<',r'\u003c')
    template=(ROOT/'evidence_template.html').read_text(encoding='utf-8-sig')
    return (template.replace('__ADVANCED__',advanced_html(summary['advanced']))
            .replace('__EVIDENCE__',payload).replace('__AUDIT__',integrity_audit.panel(audit))
            .replace('__FALSIFICATION__',falsification.panel(stress))
            .replace('__CROSS_LAB__',cross_lab.panel(transfers))
            .replace('__DIRECTOR__',director.panel(agenda)))


def report(folder):
    folder=folder.resolve()
    dest=folder/'reports'
    dest.mkdir(exist_ok=True)
    inputs=snapshot(folder)
    challenges=blind_challenges.run(dest,inputs)
    challenge_targets.attach(dest,inputs,challenges)
    transfers=cross_lab.run(dest)
    challenges['crossLabSHA256']=cross_lab.digest(transfers)
    advanced,solver_files=advanced_solvers.run(inputs,challenges)
    results=replicate.analyze(inputs)
    benchmarks=solver_bench.suite(inputs)
    stress=falsification.run(inputs)
    proofs,lean_files=proof_bundle.build(inputs)
    files={f:(ROOT/f).read_bytes() for f in ('replicate.py','experiments.py','research.py','learning.py',
           'advanced_solvers.py','requirements-solvers.txt','cross_lab.py','director.py','research_priorities.py','campaign_studies.py','theory_lab.py','equation_search.py','equation_proofs.py','theorem_search.py','novelty.py','discovery_validation.py','theory_refinement.py','theory_generalization.py','theory_expansion.py','expansion_proofs.py','proof_completion.py','execution_checks.py','adversarial.py','precision.py','uncertainty.py','experimental_design.py','thermal_lab/design.json',
           'blind_challenges.py','challenge_targets.py','evidence_template.html','integrity_audit.py','falsification.py',
           'proof_bundle.py','proof_rules.py','external_replay.py','REVIEW-WORKSHEET.md',
           'solver_bench.py','reference_solvers.py','sensitivity.py','literature.py','prior_art.py',
           'requirements.txt','studies.py','study_inputs.py','report_view.py','lab/geometry.py')}
    sources=dict(sha256={f:hashlib.sha256(data).hexdigest() for f,data in files.items()},
                 python=sys.version,numpy=np.__version__,scipy=scipy.__version__,formal=proofs['environment'])
    summary=dict(created=datetime.now(timezone.utc).isoformat(timespec='seconds'),sources=sources,
                 studies={},transfer=results['transfer'],advanced=advanced)
    for name,v in results['results'].items():
        refs=prior_art.collect(folder/'literature',name,v['hypothesis'])
        studies=inputs['studies'][name]
        ids=[r['a']+' / '+r['b'] if name=='color' else
             r.get('title') or str(r.get('labels') or [r.get('seed'),r.get('index')]) for r in studies['cases']]
        bench=benchmarks[name]
        proof=proofs['modules'][name]
        summary['studies'][name]=dict(**v,refs=refs,note=NOTES[name],ids=ids,target=studies['target'],
                                     proof=proof,
                                     benchmark={k:v for k,v in bench.items() if k!='rows'},
                                     review=review(name,studies,v,sources,bench))
        if proof['status']!='checked':
            summary['studies'][name]['review']['limitations'].append(
                'Lean checks '+proof['status']+'. No formal assurance for this snapshot.')
        prior_art.bind(folder/'literature',summary['studies'][name]['review'],refs)
        if name in ('thermal','lattice') and advanced[name]['status']!='passed':
            summary['studies'][name]['review']['limitations'].append(
                'Additional finite element check '+advanced[name]['status']+'. See advanced.json.')
    key=digest([inputs,results,summary['studies'],sources,challenges,advanced])
    summary['snapshot']=key
    from report_view import html_report
    # Compare the serialized records that an external reader will receive.
    records=json.loads(json.dumps([inputs,summary,results,challenges,benchmarks],allow_nan=False))
    audit=integrity_audit.audit(*records)
    agenda=director.run(dest,records[0],audit,transfers,stress,director.settings(folder))
    agenda['equationProofs'],claim_files=equation_proofs.build(agenda)
    lean_files.update({'equation_'+k:v for k,v in claim_files.items()})
    challenges['equationProofSHA256']=cross_lab.digest(agenda['equationProofs'])
    agenda['theoremSearch'],conjectures=theorem_search.build(agenda)
    lean_files.update(conjectures)
    challenges['theoremSearchSHA256']=cross_lab.digest(agenda['theoremSearch'])
    agenda['novelty']=novelty.build(agenda,summary['studies'],folder)
    challenges['noveltySHA256']=cross_lab.digest(agenda['novelty'])
    agenda['validation']=discovery_validation.build(agenda)
    challenges['validationSHA256']=cross_lab.digest(agenda['validation'])
    agenda['refinement']=theory_refinement.build(agenda)
    challenges['refinementSHA256']=cross_lab.digest(agenda['refinement'])
    agenda['generalization']=theory_generalization.build(agenda)
    challenges['generalizationSHA256']=cross_lab.digest(agenda['generalization'])
    agenda['expansion']=theory_expansion.build(agenda)
    challenges['expansionSHA256']=cross_lab.digest(agenda['expansion'])
    agenda['expansionProofs'],expansion_files=expansion_proofs.build(agenda)
    lean_files.update(expansion_files)
    challenges['expansionProofSHA256']=cross_lab.digest(agenda['expansionProofs'])
    agenda['proofCompletion'],support_files=proof_completion.build(agenda)
    lean_files.update(support_files)
    challenges['proofCompletionSHA256']=cross_lab.digest(agenda['proofCompletion'])
    agenda['executionChecks'],trace_files=execution_checks.build(agenda)
    challenges['executionChecksSHA256']=cross_lab.digest(agenda['executionChecks'])
    agenda['adversarial'],stress_files=adversarial.build(agenda)
    challenges['adversarialSHA256']=cross_lab.digest(agenda['adversarial'])
    agenda['precision'],precision_files=precision.build(agenda)
    challenges['precisionSHA256']=cross_lab.digest(agenda['precision'])
    agenda['uncertainty']=uncertainty.build(agenda,json.loads(files['thermal_lab/design.json']),uncertainty.settings(folder))
    challenges['uncertaintySHA256']=cross_lab.digest(agenda['uncertainty'])
    agenda['experimentalDesign']=experimental_design.build(agenda,experimental_design.settings(folder))
    challenges['experimentalDesignSHA256']=cross_lab.digest(agenda['experimentalDesign'])
    challenges['directorSHA256']=director.identity(agenda)
    key=digest([inputs,results,summary['studies'],sources,challenges,advanced])
    summary['snapshot']=audit['snapshot']=agenda['snapshot']=key
    evidence=dashboard(summary,challenges,audit,stress,transfers,agenda)
    content=html_report(summary,evidence)
    def encode(x):return json.dumps(x,allow_nan=False,ensure_ascii=True)
    archive=dest/'package.tmp'
    with ZipFile(archive,'w',ZIP_DEFLATED) as z:
        z.writestr('report.html',content)
        z.writestr('evidence.html',evidence)
        z.writestr('audit.json',encode(audit))
        z.writestr('audit.html',integrity_audit.page(audit))
        z.writestr('falsification.json',encode(stress))
        z.writestr('falsification.html',falsification.page(stress))
        z.writestr('cross_lab.json',encode(transfers))
        z.writestr('cross_lab.html',cross_lab.page(transfers))
        for path,trace in trace_files.items():
            z.writestr(path,trace)
        for path,trace in stress_files.items():
            z.writestr(path,trace)
        for path,trace in precision_files.items():
            z.writestr(path,trace)
        design=agenda['experimentalDesign']
        z.writestr('experimental_design.json',encode(design))
        z.writestr('experimental_design.html',experimental_design.page(design))
        if design['selected']:
            z.writestr('draft_followup.csv',experimental_design.worksheet(design))
        z.writestr('uncertainty.json',encode(agenda['uncertainty']))
        z.writestr('uncertainty.html',uncertainty.page(agenda['uncertainty']))
        z.writestr('precision.json',encode(agenda['precision']))
        z.writestr('precision.html',precision.page(agenda['precision']))
        z.writestr('adversarial.json',encode(agenda['adversarial']))
        z.writestr('adversarial.html',adversarial.page(agenda['adversarial']))
        z.writestr('execution_checks.json',encode(agenda['executionChecks']))
        z.writestr('execution_checks.html',execution_checks.page(agenda['executionChecks']))
        z.writestr('proof_completion.json',encode(agenda['proofCompletion']))
        z.writestr('proof_completion.html',proof_completion.page(agenda['proofCompletion']))
        z.writestr('expansion_proofs.json',encode(agenda['expansionProofs']))
        z.writestr('expansion_proofs.html',expansion_proofs.page(agenda['expansionProofs']))
        z.writestr('expansion.json',encode(agenda['expansion']))
        z.writestr('expansion.html',theory_expansion.page(agenda['expansion']))
        z.writestr('generalization.json',encode(agenda['generalization']))
        z.writestr('generalization.html',theory_generalization.page(agenda['generalization']))
        z.writestr('refinement.json',encode(agenda['refinement']))
        z.writestr('refinement.html',theory_refinement.page(agenda['refinement']))
        z.writestr('validation.json',encode(agenda['validation']))
        z.writestr('validation.html',discovery_validation.page(agenda['validation']))
        z.writestr('novelty.json',encode(agenda['novelty']))
        z.writestr('novelty.html',novelty.page(agenda['novelty']))
        z.writestr('director.json',encode(agenda))
        z.writestr('director.html',director.page(agenda))
        z.writestr('challenges.json',encode(challenges))
        z.writestr('advanced.json',json.dumps(advanced,indent=2,allow_nan=False))
        for path,text in solver_files.items():
            z.writestr(path,text)
        z.writestr('inputs.json',encode(inputs))
        z.writestr('results.json',json.dumps(results,allow_nan=False,indent=2))
        z.writestr('benchmarks.json',json.dumps(benchmarks,allow_nan=False,indent=2))
        z.writestr('proofs.json',json.dumps(proofs,allow_nan=False,indent=2))
        for name,code in lean_files.items():
            z.writestr('proofs/'+name+'.lean',code)
        z.writestr('summary.json',encode(summary))
        z.writestr('literature.json',encode({k:dict(refs=s['refs'],review=s['review'].get('assessment'))
                                              for k,s in summary['studies'].items()}))
        for filename,data in files.items():
            z.writestr(filename,data)
        z.writestr('README.txt',INSTRUCTIONS+f'\nPython {sys.version}\nNumPy {np.__version__}\n')
    with ZipFile(archive) as z:
        manifest={name:hashlib.sha256(z.read(name)).hexdigest() for name in z.namelist()}
    with ZipFile(archive,'a',ZIP_DEFLATED) as z:
        z.writestr('SHA256.json',json.dumps(manifest,sort_keys=True,indent=2))
    history=dest/'history'
    history.mkdir(exist_ok=True)
    saved=history/(key+'.zip')
    if not saved.exists():
        import shutil
        temp=history/(key+'.tmp')
        shutil.copyfile(archive,temp)
        temp.replace(saved)
    archive.replace(dest/'package.zip')
    for name,text in [('report.html',content),('evidence.html',evidence),('summary.json',encode(summary)),
                      ('experimental_design.html',experimental_design.page(design)),('experimental_design.json',encode(design)),
                      ('uncertainty.html',uncertainty.page(agenda['uncertainty'])),('uncertainty.json',encode(agenda['uncertainty'])),
                      ('precision.html',precision.page(agenda['precision'])),('precision.json',encode(agenda['precision'])),
                      ('adversarial.html',adversarial.page(agenda['adversarial'])),('adversarial.json',encode(agenda['adversarial'])),
                      ('execution_checks.html',execution_checks.page(agenda['executionChecks'])),
                      ('execution_checks.json',encode(agenda['executionChecks'])),
                      ('proof_completion.html',proof_completion.page(agenda['proofCompletion'])),
                      ('proof_completion.json',encode(agenda['proofCompletion'])),
                      ('expansion_proofs.html',expansion_proofs.page(agenda['expansionProofs'])),
                      ('expansion_proofs.json',encode(agenda['expansionProofs'])),
                      ('expansion.html',theory_expansion.page(agenda['expansion'])),('expansion.json',encode(agenda['expansion'])),
                      ('generalization.html',theory_generalization.page(agenda['generalization'])),('generalization.json',encode(agenda['generalization'])),
                      ('refinement.html',theory_refinement.page(agenda['refinement'])),('refinement.json',encode(agenda['refinement'])),
                      ('validation.html',discovery_validation.page(agenda['validation'])),('validation.json',encode(agenda['validation'])),
                      ('novelty.html',novelty.page(agenda['novelty'])),('novelty.json',encode(agenda['novelty'])),
                      ('director.html',director.page(agenda)),('director.json',encode(agenda))]:
        tmp=dest/(name+'.tmp')
        tmp.write_bytes(text.encode('utf8'))
        tmp.replace(dest/name)
    return summary


INSTRUCTIONS="""qwxrk lab evidence snapshot
Run python experimental_design.py to reproduce the R1 follow-up ranking and check the draft worksheet.
Run python uncertainty.py to repeat weighted thermal planning calculations from the archived assumptions.
Run python precision.py to verify the original stress traces and regenerate decimal retries.
Run python adversarial.py to validate and repeat the stress search, including negative results.
Run python execution_checks.py to validate archived traces and repeat the instrumented solver runs.
Run python proof_completion.py to recheck the parent proofs and their supporting lemmas.
Run python expansion_proofs.py to regenerate and check expanded model theorems with Lean.
Run python theory_expansion.py to reproduce selection on counterexamples and test fresh sizes.
Run python theory_generalization.py to replay the size, geometry and boundary tests.
Run python theory_refinement.py to replay boundary failures, selection and new test cases.
Run python discovery_validation.py to reconstruct the plans and repeat the simulations.
Run python novelty.py . to reproduce claim comparisons from archived metadata.
Run python theorem_search.py to regenerate conjectures, counterexamples and Lean checks.
Run python equation_proofs.py to regenerate the formal equation claims and recheck them in Lean.
Open director.html to review follow-up decisions. Run python director.py --replay . to check the queue,
budget and completed measurements against the archived inputs.
Open cross_lab.html for directed design transfers. Run python cross_lab.py --replay cross_lab.json
to regenerate training rules, locked target picks, solver scores and adjusted tests.
Open falsification.html to inspect counterexamples. Run python falsification.py inputs.json --verify falsification.json
to repeat all bounded searches. A matching replay can include losses and unresolved cases.
Read audit.html for per-module limitations and inconsistencies. From a trusted local checkout
run python integrity_audit.py PATH_TO_PACKAGE.zip --replay to repeat the audit and numerical checks.
Optional finite element replay: install requirements-solvers.txt alongside requirements.txt.
Use CalculiX 2.24 from https://www.dhondt.de/ and set FIELD_CCX to the absolute path of the
executable. The original Windows run uses ccx_i4_static.exe. Run python advanced_solvers.py
or add --advanced to external_replay.py. See advanced.json for versions, errors and settings.
heat/ contains normalized temperatures on the finest meshes in VTK format. ccx/ contains
CalculiX inputs and displacement tables. Index 0 is the control. Indices 1-3 follow report order.
The heat model prescribes surface conductance. The axial spring model excludes buckling and joints.
Open evidence.html to inspect maturity and challenge history. Run python blind_challenges.py to replay
this snapshot's forecasts, independent scoring and fault checks. Archived holdouts are retrospective.
Open report.html in a browser. Use Python 3.12 and install requirements.txt in an isolated environment.
Read REVIEW-WORKSHEET.md and run python external_replay.py to check package hashes, compare numerical
results and rerun solver benchmarks. Add --lean to include formal replay. Return replay-receipt.json
and the worksheet privately. Numerical comparison uses relative tolerance 1e-9 and absolute 1e-10.
Run python replicate.py to reconstruct the checks, block comparisons and cross-lab test from inputs.json.
Run python proof_bundle.py for a separate Lean replay. See proofs.json for the recorded Lean version,
Mathlib revision, scopes, source hashes and axiom lists. Set FIELD_LEAN to the Lean executable and
FIELD_MATHLIB to the matching built Mathlib checkout. Replay regenerates proofs from inputs, checks
them with Lean and compares sources and records. Failed or unavailable checks exit nonzero.
Theorems establish only the stated properties. Numerical replay works without Lean.
literature.json contains per-study source metadata and any local assessments. Google Patents links
are manual searches. Source matches are leads only. Empty results cannot establish originality.
Run python solver_bench.py to rerun numerical benchmarks. A nonzero exit indicates a failure.
benchmarks.json records each target, calculation and absolute error. Additional sensitivity settings
use the primary solver as target. Follow-up targets come from captured scores. Synthetic fixtures
check arithmetic, not physical accuracy. No new observations are obtained during replay.
Compare replayed.json with results.json, allowing floating point roundoff. Input groups list features followed
by measured target. Fresh design vectors are in batch order. Call research.evaluate(name, vector) to rerun
an engineering trial. Unstable lattices score zero. No internet or original database is required for replay
after dependencies are installed. This reproduces numerical checks from archived inputs, not raw telescope
data reduction, model training or literature retrieval. Original sky sources are identified by URL or filename.
"""


if __name__=='__main__':
    folder=Path(sys.argv[1])
    if '--literature' in sys.argv:literature.refresh(folder/'literature')
    report(folder)
