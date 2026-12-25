"""Learn observable quantities from public data. No candidate is a discovery label."""
import os
for var in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[var]='1'
import base64
import io
import json
from pathlib import Path
import sys
import numpy as np
from PIL import Image
import pyarrow.parquet as pq
from scipy.spatial import cKDTree
import learning as L
from sky_reference import references

SPECS={
    'wise':(['w2','lastStep','gap'],'Next linear extrapolation error (arcsec)'),
    'tess':(['corrected','hours','period'],'Raw event depth (ppm)'),
    'galaxy':(['central','spread','contrast','asymmetry'],'Fraction of feature or disk votes'),
    'roman':(['major','minor','fluxLog','band'],'Paired band semimajor axis (arcsec)'),
    'red':(['shortColor'],'F106 minus F129 (mag)'),
}
for name,(columns,target) in SPECS.items():
    L.FEATURES[name]=columns
    L.TARGET[name]=target


def blocks(rows,n=24):
    return [rows[i:i+n] for i in range(0,len(rows),n)]


def fit(name,groups,queries,collect=False):
    groups=[g for g in groups if g]
    if collect:return groups
    n=sum(map(len,groups))
    if n<12 or len(groups)<4:return dict(samples=n,groups=len(groups),predictions={})
    model=L.train(name,groups)
    predictions={}
    for key,(vectors,measured) in queries.items():
        mean,std=L.predict(name,model,vectors)
        value=float(np.median(mean))
        spread=float(np.median(std))
        # Standardize within a project. This is a review heuristic, not a probability.
        priority=(abs(value-measured)+spread)/max(1e-8,model['baseline'])
        predictions[key]=dict(estimate=value,observed=measured,spread=spread,priority=priority)
    return dict(model=model,groups=len(groups),samples=n,features=L.FEATURES[name],predictions=predictions)


def records(root,name):
    for p in sorted(root.glob(name+'-[0-3].json')):
        batch=json.loads(p.read_text())
        for i,row in enumerate(batch['rows']):
            yield f"{name}-{batch['batch']}-{i}",row


def wise(root,collect=False):
    grouped={}
    queries={}
    for key,r in records(root,'wise'):
        p=np.array(r['points'])
        dates=np.array(r['mjd'])
        examples=[]
        for i in range(2,len(p)):
            dt=dates[i-1]-dates[i-2]
            if dt<=0:continue
            step=p[i-1]-p[i-2]
            gap=dates[i]-dates[i-1]
            err=np.linalg.norm(p[i]-p[i-1]-step*gap/dt)
            row=[r['w2'][i-1],np.linalg.norm(step),gap/365.25,err]
            grouped.setdefault(int(dates[i]//90),[]).append(row)
            examples.append(row)
        if examples:queries[key]=([v[:-1] for v in examples],float(np.median([v[-1] for v in examples])))
    return fit('wise',[grouped[k] for k in sorted(grouped)],queries,collect)


def tess(root,collect=False):
    groups=[]
    queries={}
    for key,r in records(root,'tess'):
        if not r['depths'] or len(r['depths'])!=len(r['rawDepths']):continue
        rows=[[d,24*r['duration'],r['period'],raw] for d,raw in zip(r['depths'],r['rawDepths'])]
        groups.append(rows)
        queries[key]=([v[:-1] for v in rows],float(np.median(r['rawDepths'])))
    return fit('tess',groups,queries,collect)


def image_features(source):
    with Image.open(source) as im:
        a=np.array(im.convert('L'),float)/255
    mid=a[80:160,80:160]
    return [mid.mean(),a.std(),mid.std(),abs(mid-mid[::-1,::-1]).mean()]


def galaxy(root,collect=False):
    cases=list(records(root,'galaxy'))
    exclude={r['title'].split()[-1] for _,r in cases}
    rows=[]
    for path,r in references(root):
        if r['dr7objid'] in exclude:continue
        rows.append([*image_features(path),float(r['t01_smooth_or_features_a02_features_or_disk_fraction'])])
    queries={key:([image_features(io.BytesIO(base64.b64decode(r['image'])))],r['disk']) for key,r in cases}
    return fit('galaxy',blocks(rows,2),queries,collect)


def roman(root,collect=False):
    groups={}
    queries={}
    cases=dict(records(root,'roman'))
    def table(path):
        cols=['label','x_centroid','y_centroid','semimajor','semiminor','kron_flux','kron_flux_err',
              'image_flags','image_flags2','is_extended','warning_flags']
        t=pq.read_table(root/path,columns=cols)
        a=np.array([np.asarray(t[c],float) for c in cols]).T
        ok=np.isfinite(a).all(1)&(a[:,6]>0)&(a[:,5]>20*a[:,6])&(a[:,9]==1)
        return a[ok & (a[:,[7,8,10]]==0).all(1)]
    for files in sorted({tuple(r['files']) for r in cases.values()}):
        a,b=map(table,files)
        sep,idx=cKDTree(b[:,1:3]).query(a[:,1:3])
        band=int(files[0].split('_')[-2][1:])/100
        for row,j in zip(a[sep<2],idx[sep<2]):
            v=[row[3],row[4],np.log10(row[5]),band]
            y=float(b[j,3])
            # Matched sky positions in different bands share a spatial holdout.
            groups.setdefault(int(row[1]//200),[]).append(v+[y])
            for key,r in cases.items():
                if files[0]==r['files'][0] and r['labels']==[row[0],b[j,0]]:
                    queries[key]=([v],y)
    return fit('roman',[groups[k] for k in sorted(groups)],queries,collect)


def red(root,collect=False):
    report=json.loads((root/'report.json').read_text())
    queries={str(i):([[r['psf'][0]]],r['psf'][1]) for i,r in enumerate(report['candidates'])}
    return fit('red',blocks(report['points']),queries,collect)


def build(root):
    output={}
    for fn in (wise,tess,galaxy,roman,red):
        try:
            output[fn.__name__]=fn(root)
        except Exception as exc:
            print(fn.__name__,repr(exc),file=sys.stderr)
            output[fn.__name__]=dict(error='Check sky input files',predictions={})
    temp=root/'sky-models.tmp'
    temp.write_text(json.dumps(output,allow_nan=False))
    temp.replace(root/'sky-models.json')
    return output


if __name__=='__main__':
    for name,report in build(Path(sys.argv[1])).items():
        print(name,report.get('samples'),len(report['predictions']),report.get('model',{}).get('surrogate'))
