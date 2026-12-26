"""Offline numerical benchmarks. Run python solver_bench.py [inputs.json]."""
import json
import math
from pathlib import Path
import sys

import numpy as np

import experiments
import reference_solvers as ref
import replicate
import research
from sensitivity import PANELS

TOL = 1e-8


def fixtures():
    # Exact limits, closed-form special cases and synthetic observations.
    yield 'thermal','bare base',[0]*12,.08
    yield 'thermal','one cell',[1]+[0]*11,(11*.08+.24/1.24)/13
    yield 'water','straight rainfall',[0]*130,3*sum(.99**i for i in range(1,11))/130
    # The last row's center drop is still within the three-cell outlet.
    yield 'water','divert away from outlet',([-1]*6+[1]*7)*10,.97/130
    yield 'lattice','unbraced mechanism',[0]*18,0.
    # Four identical branches reduce to one normalized impedance.
    def absorption(f):
        k=2*math.pi*f/343000
        x=k*23.5*100/math.pi-1/math.tan(60*k)
        return 2/(2.25+x*x)
    yield 'acoustic','identical resonators',[5]*4+[60]*4+[15]*4,sum(map(absorption,range(200,801,10)))/61
    yield 'network','complete graph',[1]*54,1-.12/math.tan(math.pi/24)
    yield 'emergence','extinction',[0]*18,math.exp(-40*(.18**2+.28**2))
    yield 'emergence','uniform survival',[1]*18,math.exp(-40*(.18**2+.28**2))
    yield 'shape','closed tetrahedron',dict(vertices=4,faces=[[0,1,2],[0,3,1],[0,2,3],[1,3,2]]),0.
    # Black adaptation doubles the cone amplitudes for a red target.
    norm=math.hypot(.636,.2165)
    yield 'color','black adapter',dict(a='#000000',b='#ff0000'),(2/1.124-1/.637)*norm*math.sqrt(norm/.637)
    yield 'wise','3-4-5 proper motion',dict(mjd=[0,365.25,730.5],points=[[0,0],[3,4],[6,8]]),5.
    yield 'tess','outlier resistant median',dict(rawDepths=[200,100,300,10000]),250.
    yield 'galaxy','one quarter votes',dict(featureCount=3,responseCount=12),.25
    yield 'roman','nearest match',dict(xy=[0,0],neighbors=[[2,0],[1,0]],matched=1),1.
    yield 'roman','wrong label',dict(xy=[0,0],neighbors=[[2,0],[1,0]],matched=0),0.
    yield 'red','opposite decade ratios',dict(flux=[1,10,10,1]),[2.5,-2.5]


def compare(label, expected, calculations):
    row=dict(label=label,expected=expected,values={},errors={},passed=True)
    target=np.asarray(expected,float)
    for method,calculate in calculations.items():
        try:
            actual=np.asarray(calculate(),float)
            if actual.shape!=target.shape or not np.isfinite(actual).all() or not np.isfinite(target).all():
                raise ValueError('Non-finite or incompatible result')
            row['values'][method]=actual.tolist()
            error=float(np.max(abs(actual-target)))
            row['errors'][method]=error
            if error>TOL:
                row['passed']=False
        except (ValueError,ArithmeticError,IndexError,np.linalg.LinAlgError) as exc:
            row['errors'][method]=str(exc)
            row['passed']=False
    return row


def methods(name, design, setting):
    parameter=PANELS[name][0]
    row=ref.decode(name,design)
    def primary():
        result=experiments.EXPERIMENTS[name](None,0,np.array(design),**{parameter:setting})
        if result is None and name=='lattice':
            return 0.
        return result[0]
    calculations=dict(primary=primary, independent=lambda:replicate.METHODS[name][0](row,**{parameter:setting}))
    if name=='thermal':
        calculations['sparseHeat']=lambda:ref.fin(row['params']['heights'],setting)
    if name=='lattice':
        calculations['mixedTruss']=lambda:ref.truss(row['view'],setting)
    return calculations


def run(name, study):
    rows=[]
    for module,label,design,expected in fixtures():
        if module!=name:
            continue
        if name in PANELS:
            panel=PANELS[name]
            checks=methods(name,design,panel[2][panel[3]])
        else:
            checks=dict(independent=lambda:replicate.METHODS[name][0](design))
        rows.append(compare(label,expected,checks))
    if name in PANELS:
        param,_,settings,original,retest=PANELS[name]
        if name=='network':
            # Two survivors communicate iff adjacent in the cyclic order of
            # those two survivors and the k failures.
            for k in settings:
                expected=2/(k+1)-.24*math.sin(math.pi/12)
                rows.append(compare(f'ring / {k} outages',expected,methods(name,[0]*54,k)))
        if name=='water':
            # Center saturates. Two unsaturated streams on each side also enter the outlet.
            inward=([1]*6+[0]+[-1]*6)*10
            side=sum(.97**i for n in (5,6) for i in range(1,n+1))
            for capacity in (10,20,35):
                expected=(.99*capacity+2*side)/130
                rows.append(compare(f'converging channels / cap {capacity}',expected,
                                    methods(name,inward,capacity)))
        if study['cases']:
            captured=study['cases'][0]['check']
            control=dict(score=captured['baseline'],retest=captured['control'])
        else:
            control=research.reference(name)
        designs=[('control',research.CONTROLS[name][1],control)]
        for i,case in enumerate(study['cases']):
            designs.append((f'case {i+1}',research.genome(name,case),
                            dict(score=case['score'],retest=case['check']['retest'])))
        for label,design,record in designs:
            for index,setting in enumerate(settings):
                checks=methods(name,design,setting)
                key='score' if index==original else 'retest' if index==retest else None
                title=f'{label} / {param}={setting}'
                if key:
                    rows.append(compare(title,record[key],checks))
                else:
                    try:
                        target=float(checks.pop('primary')())
                        if not math.isfinite(target):
                            raise ValueError('Non-finite primary result')
                    except (ArithmeticError,ValueError,np.linalg.LinAlgError) as exc:
                        rows.append(dict(label=title,passed=False,errors=dict(primary=str(exc))))
                    else:
                        rows.append(compare(title,target,checks))
        draws=study.get('designs',[])
        outcomes=[row[-1] for batch in study.get('followup',[]) for row in batch]
        for i,(design,expected) in enumerate(zip(draws,outcomes,strict=True)):
            checks=methods(name,design,settings[original])
            del checks['primary']
            rows.append(compare(f'draw {i+1}',expected,checks))
    failed=sum(not row['passed'] for row in rows)
    return dict(passed=bool(rows) and not failed,failed=failed,total=len(rows),tolerance=TOL,rows=rows)


def suite(inputs):
    return {name:run(name,study) for name,study in inputs['studies'].items()}


if __name__=='__main__':
    path=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).with_name('inputs.json')
    if path.exists():
        inputs=json.loads(path.read_text(encoding='utf8'))
    elif len(sys.argv)>1:
        raise FileNotFoundError(path)
    else:
        inputs=dict(studies={name:dict(cases=[]) for name in replicate.METHODS})
    results=suite(inputs)
    for name,r in results.items():
        print(name,r['total']-r['failed'],'/',r['total'])
        for row in r['rows']:
            if not row['passed']:
                print(row)
    sys.exit(int(not results or any(not r['passed'] for r in results.values())))

