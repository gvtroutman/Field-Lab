"""External finite element checks on archived qwxrk lab designs."""
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import sys
import subprocess
import tempfile

import numpy as np

ROOT=Path(__file__).resolve().parent


def ccx_path():
    installed=Path(sys.prefix)/'ccx_i4_static.exe'
    return os.getenv('FIELD_CCX') or (str(installed) if installed.is_file() else shutil.which('ccx'))


def truss_deck(edges,site,axis):
    if site not in ('TOP','16') or axis not in (1,2):
        raise ValueError('Unknown load case')
    lines=['*NODE,NSET=ALLN']+[f'{i+1},{i%4}.,{i//4}.,0.' for i in range(16)]
    for group,span in [('STRAIGHT',1),('DIAGONAL',2)]:
        members=[]
        for j,(a,b) in enumerate(edges,1):
            if type(a)!=int or type(b)!=int or not 0<=a<b<16:
                raise ValueError('Invalid joint indices')
            d=(a%4-b%4)**2+(a//4-b//4)**2
            if d not in (1,2):
                raise ValueError('Unexpected bar length')
            if d==span:
                members.append(f'{j},{a+1},{b+1}')
        if members:
            lines+=['*ELEMENT,TYPE=SPRINGA,ELSET='+group,*members,
                    '*SPRING,ELSET='+group,'',str(1/math.sqrt(span))]
    lines+=['*NSET,NSET=BASE','1,2,3,4','*NSET,NSET=TOP','13,14,15,16',
            '*BOUNDARY','BASE,1,2','ALLN,3,3']
    lines+=['*STEP','*STATIC','*CLOAD',f'{site},{axis},'+('0.25' if site=='TOP' else '1.0'),
            '*NODE PRINT,NSET=TOP','U','*END STEP']
    return '\n'.join(lines)+'\n'


def solve_ccx(exe,deck):
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'job.inp'
        path.write_bytes(deck.encode('ascii'))
        run=subprocess.run([exe,'-i','job'],cwd=tmp,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                           env=dict(os.environ,OMP_NUM_THREADS='1'),timeout=20,text=True,errors='replace')
        if run.returncode or '*ERROR' in run.stdout or 'Job finished' not in run.stdout:
            raise ValueError(run.stdout[-900:])
        return path.with_suffix('.dat').read_text()


def compliance(text,site,axis):
    rows={}
    for line in text.splitlines():
        values=line.split()
        if len(values)==4 and values[0] in ('13','14','15','16'):
            if values[0] in rows:
                raise ValueError('Ambiguous load step')
            rows[values[0]]=float(values[axis])
    if len(rows)!=4 or not all(map(math.isfinite,rows.values())):
        raise ValueError('Incomplete displacements')
    return sum(rows.values())/4 if site=='TOP' else rows[site]


def structure(exe,edges,reference,files,label):
    length=sum(math.hypot(a%4-b%4,a//4-b//4) for a,b in edges)
    rows=[]
    for site in ['TOP','16']:
        values=[]
        for axis in [1,2]:
            stem=f'ccx/{label}-{site}-{axis}'
            deck=truss_deck(edges,site,axis)
            files[stem+'.inp']=deck
            text=solve_ccx(exe,deck)
            files[stem+'.dat']=text
            values.append(compliance(text,site,axis))
        expected=reference[len(rows)]
        score=1/(length*max(values))
        rows.append(dict(site=site,compliance=values,score=score,expected=expected,
                         relativeError=abs(score/expected-1)))
    return rows


def mesh(heights,size):
    import gmsh
    from skfem import MeshTri
    if len(heights)!=12 or any(type(x)!=int or not 0<=x<=9 for x in heights):
        raise ValueError('Expected twelve integer fin heights from 0 to 9')
    # Unit thickness base, piecewise constant upper profile. Internal faces are absent.
    contour=[(0,0),(12,0),(12,1+heights[-1])]
    for i in range(11,0,-1):
        if heights[i]!=heights[i-1]:
            contour.extend([(i,1+heights[i]),(i,1+heights[i-1])])
    contour.append((0,1+heights[0]))
    gmsh.initialize([],readConfigFiles=False,interruptible=False)
    try:
        gmsh.option.setNumber('General.Terminal',0)
        gmsh.option.setNumber('General.NumThreads',1)
        gmsh.model.add('section')
        geo=gmsh.model.geo
        pts=[geo.addPoint(x,y,0,size) for x,y in contour]
        lines=[geo.addLine(a,b) for a,b in zip(pts,pts[1:]+pts[:1])]
        geo.addPlaneSurface([geo.addCurveLoop(lines)])
        geo.synchronize()
        gmsh.model.mesh.generate(2)
        ids,xyz,_=gmsh.model.mesh.getNodes()
        _,tri=gmsh.model.mesh.getElementsByType(2)
        index=np.empty(int(ids.max())+1,dtype=int)
        index[ids]=np.arange(len(ids))
        return MeshTri(xyz.reshape(-1,3)[:,:2].T.copy(order='C'),index[tri].reshape(-1,3).T.copy(order='C'))
    finally:
        gmsh.finalize()


def conduction(m,h,volume,output=None):
    from skfem import Basis,FacetBasis,ElementTriP1,asm,condense,solve
    from skfem.models.poisson import laplace,mass
    element=ElementTriP1()
    basis=Basis(m,element)
    # Every external face above the insulated base sides is exposed.
    cold=m.facets_satisfying(lambda x: x[1]>=1-1e-9,boundaries_only=True)
    base=basis.get_dofs(lambda x: np.isclose(x[1],0)).all()
    a=asm(laplace,basis)
    robin=h*asm(mass,FacetBasis(m,element,facets=cold))
    x=np.zeros(basis.N)
    x[base]=1
    temp=solve(*condense(a+robin,np.zeros(basis.N),D=base,x=x))
    loss=float((robin@temp).sum())
    gain=float((a@temp)[base].sum())
    if not np.all(np.isfinite(temp)) or temp.min()<-1e-8 or temp.max()>1+1e-8 or abs(loss-gain)>1e-8:
        raise ValueError('Failed heat balance or temperature bounds')
    if output is not None:
        files,label=output
        vtk=['# vtk DataFile Version 3.0','Normalized temperature','ASCII','DATASET UNSTRUCTURED_GRID',
             f'POINTS {basis.N} double']
        vtk.extend(f'{x:.12g} {y:.12g} 0' for x,y in m.p.T)
        vtk.append(f'CELLS {m.nelements} {4*m.nelements}')
        vtk.extend(f'3 {a} {b} {c}' for a,b,c in m.t.T)
        vtk.extend([f'CELL_TYPES {m.nelements}',*(['5']*m.nelements),f'POINT_DATA {basis.N}',
                    'SCALARS temperature double 1','LOOKUP_TABLE default'])
        vtk.extend(f'{v:.12g}' for v in temp)
        files[f'heat/{label}-{h}.vtk']='\n'.join(vtk)+'\n'
    return dict(nodes=int(basis.N),triangles=m.nelements,score=loss/volume,
                balanceError=abs(loss-gain),minimum=float(temp.min()))


def thermal_panel(heights,output=None):
    cases=[dict(h=h,levels=[]) for h in (.08,.04)]
    for size in (.5,.25,.125,.0625):
        m=mesh(heights,size)
        volume=12+sum(heights)
        a,b,c=m.p[:,m.t].transpose(1,0,2)
        area=np.sum(abs((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])))/2
        if abs(area-volume)>1e-8:
            raise ValueError('Invalid mesh')
        for case in cases:
            case['levels'].append(dict(size=size,**conduction(m,case['h'],volume,output if size==.0625 else None)))
    for case in cases:
        b,c=[level['score'] for level in case['levels'][-2:]]
        case.update(score=c,refinement=abs(c/b-1))
    return cases


def run_heat(study,files):
    import gmsh
    import skfem
    rows=[]
    for i,case in enumerate([None]+study['cases']):
        heights=case['params']['heights'] if case else [0]*12
        levels=thermal_panel(heights,(files,f'section{i}'))
        original=[case['score'],case['check']['retest']] if case else [.08,.04]
        for j,test in enumerate(levels):
            h=test['h']
            base=rows[0]['settings'][j]['score'] if i else h/(1+h)
            test.update(gainPct=100*(test['score']/base-1),screenPct=100*(original[j]/h-1))
            test['passed']=bool(test['refinement']<.002 and (i>0 or abs(test['score']-base)<1e-9))
        rows.append(dict(label=f'Case {i}' if i else 'Flat control',heights=heights,settings=levels))
    return dict(status='passed' if all(t['passed'] for r in rows for t in r['settings']) else 'review',
                gmsh=gmsh.__version__,skfem=skfem.__version__,rows=rows)


def run_structure(study,files):
    import reference_solvers
    import research
    exe=ccx_path()
    if not exe:
        return dict(status='unavailable',reason='Set FIELD_CCX to the CalculiX executable.')
    exe=Path(exe).resolve()
    if not exe.is_file():
        return dict(status='unavailable',reason='CalculiX executable not found.')
    version=subprocess.run([exe,'-v'],capture_output=True,text=True,timeout=10).stdout.strip()
    control=research.reference('lattice')
    rows=[]
    for i,case in enumerate([None]+study['cases']):
        edges=case['view'] if case else reference_solvers.decode('lattice',[1]*18)['view']
        expected=[case['score'],case['check']['retest']] if case else [control['score'],control['retest']]
        settings=structure(exe,edges,expected,files,f'grid{i}')
        design=research.genome('lattice',case) if case else [1]*18
        for index,setting in enumerate(settings):
            reference=research.evaluate('lattice',design,bool(index))
            if reference is None:
                raise ValueError('Unstable reference design')
            # The primary solver reports directional compliances rounded to four decimals.
            rounded=reference[1]['compliance']
            setting['referenceCompliance']=rounded
            setting['axisErrors']=[abs(x-y) for x,y in zip(setting['compliance'],rounded,strict=True)]
        rows.append(dict(label=f'Case {i}' if i else 'Braced control',settings=settings))
    worst=max(s['relativeError'] for r in rows for s in r['settings'])
    axis_error=max(max(s['axisErrors']) for r in rows for s in r['settings'])
    return dict(status='passed' if worst<=1e-6 and axis_error<=.000051 else 'review',
                maxComplianceError=axis_error,version=version,rows=rows,
                executableSHA256=hashlib.sha256(exe.read_bytes()).hexdigest(),maxRelativeError=worst)


def investigate(studies,challenges):
    results={}
    if 'tess' in studies:
        rows=[]
        for case in studies['tess']['cases']:
            a,b=map(np.asarray,(case['depths'],case['rawDepths']))
            def discrepancy(x,y):
                return abs(float(np.median(x)-np.median(y)))>max(50,.25*abs(float(np.median(x))))
            if not discrepancy(a,b):
                continue
            paired=len(a)==len(b) and len(a)>1
            flips=sum(not discrepancy(np.delete(a,i),np.delete(b,i)) for i in range(len(a))) if paired else None
            rows.append(dict(title=case['title'],corrected=float(np.median(a)),raw=float(np.median(b)),
                             events=len(a),omissionsClearingFlag=flips))
        results['tess']=rows
    run=challenges['runs'].get('emergence')
    if run and run['result'].get('metrics'):
        result=run['result']
        y=np.asarray(result['actual'])
        pred=run['plan']['predictions']
        bands=[]
        for label,mask in [('Lower half',y<=np.median(y)),('Upper half',y>np.median(y))]:
            if mask.any():
                bands.append(dict(label=label,n=int(mask.sum()),mae={
                    k:float(np.mean(abs(np.asarray(v)[mask]-y[mask]))) for k,v in pred.items()}))
        results['emergence']=dict(bands=bands,median=float(np.median(y)),mean=float(y.mean()),metrics=result['metrics'])
    return results


def run(inputs,challenges):
    studies=inputs['studies']
    report=investigate(studies,challenges)
    files={}
    for name,fn in [('thermal',run_heat),('lattice',run_structure)]:
        if name not in studies:
            continue
        try:
            report[name]=fn(studies[name],files)
        except (ImportError,OSError) as error:
            report[name]=dict(status='unavailable',reason=type(error).__name__)
        except Exception as error:
            report[name]=dict(status='failed',reason=str(error)[:800])
    return report,files


if __name__=='__main__':
    import external_replay
    def load(name):
        return json.loads((ROOT/name).read_bytes())
    saved=load('advanced.json')
    current,_=run(load('inputs.json'),load('challenges.json'))
    differences=list(external_replay.diff(saved,current))
    for name in ('thermal','lattice'):
        if name in current:
            print(name,current[name]['status'])
            if current[name]['status']!='passed':
                differences.append(name)
    print('Differences',differences[:10])
    raise SystemExit(int(bool(differences)))
