"""Bounded local snapshot, replication and evidence packaging."""
import os
for key in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'):os.environ[key]='1'
import json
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
import literature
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
            studies[name]=dict(cases=cases,features=learning.FEATURES[name],target=learning.TARGET[name],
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
        study.update(followup=batches,designs=designs)
    if observatory.PYTHON.exists() and (folder/'sky'/'report.json').exists():
        with tempfile.TemporaryDirectory() as d:
            output=Path(d)/'measurements.json'
            subprocess.run([str(observatory.PYTHON),str(ROOT/'study_inputs.py'),str(folder/'sky'),str(output)],check=True,timeout=180)
            studies.update(json.loads(output.read_text()))
    return dict(studies=studies,transfer=transfer_inputs(),seed=SEED)


def report(folder):
    folder=folder.resolve()
    dest=folder/'reports'
    dest.mkdir(exist_ok=True)
    inputs=snapshot(folder)
    results=replicate.analyze(inputs)
    summary=dict(created=datetime.now(timezone.utc).isoformat(timespec='seconds'),
                 studies={},transfer=results['transfer'])
    for name,v in results['results'].items():
        p=folder/'literature'/(name+'.json')
        refs=json.loads(p.read_text()) if p.exists() else dict(papers=[],query=literature.TOPICS[name][0])
        refs=literature.compare(name,refs,v['hypothesis'])
        studies=inputs['studies'][name]
        ids=[r['a']+' / '+r['b'] if name=='color' else
             r.get('title') or str(r.get('labels') or [r.get('seed'),r.get('index')]) for r in studies['cases']]
        summary['studies'][name]=dict(**v,refs=refs,note=NOTES[name],ids=ids,target=studies['target'])
    from report_view import html_report
    content=html_report(summary)
    def encode(x):return json.dumps(x,allow_nan=False,ensure_ascii=True)
    archive=dest/'package.tmp'
    with ZipFile(archive,'w',ZIP_DEFLATED) as z:
        z.writestr('report.html',content)
        z.writestr('inputs.json',encode(inputs))
        z.writestr('results.json',json.dumps(results,allow_nan=False,indent=2))
        z.writestr('summary.json',encode(summary))
        for filename in ('replicate.py','experiments.py','research.py','learning.py','requirements.txt'):
            z.write(ROOT/filename,filename)
        z.writestr('README.txt',INSTRUCTIONS+f'\nPython {sys.version}\nNumPy {np.__version__}\n')
    archive.replace(dest/'package.zip')
    for name,text in [('report.html',content),('summary.json',encode(summary))]:
        tmp=dest/(name+'.tmp')
        tmp.write_bytes(text.encode('utf8'))
        tmp.replace(dest/name)
    return summary


INSTRUCTIONS="""Field Lab evidence snapshot
Open report.html in a browser. Use Python 3.12 and install requirements.txt in an isolated environment.
Run python replicate.py to reconstruct the checks, block comparisons and cross-lab test from inputs.json.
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
