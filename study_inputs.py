"""Extract observed sky evidence for the portable replication bundle."""
import csv
import json
import sys
from pathlib import Path
import numpy as np
import pyarrow.parquet as pq


def extract(root):
    output={}
    def records(name):
        for path in sorted(root.glob(name+'-[0-3].json')):
            report=json.loads(path.read_text())
            for r in report['rows']:
                yield dict(r,source=r.get('source',report['source']))
    for name in ('wise','tess','galaxy','roman'):
        cases=list(records(name))
        if not cases:continue
        tables={}
        for r in cases:
            r.pop('image',None)
            if name=='wise':
                r['expected']=float(np.linalg.norm(r['motion']))
            if name=='tess':
                if not r['rawDepths'] or not r['depths']:continue
                r['expected']=float(np.median(r['depths']))
            if name=='galaxy':
                if not tables:
                    with (root/'gz2-sample.csv').open() as f:
                        tables={v['dr7objid']:v for v in csv.DictReader(f)}
                row=tables[r['title'].split()[-1]]
                r['featureCount']=int(row['t01_smooth_or_features_a02_features_or_disk_count'])
                r['responseCount']=sum(int(v) for k,v in row.items() if k.startswith('t01_') and k.endswith('_count'))
                r['expected']=r['disk']
            if name=='roman':
                for file in r['files']:
                    if file not in tables:
                        cols=['label','x_centroid','y_centroid','semimajor']
                        t=pq.read_table(root/file,columns=cols)
                        tables[file]=np.column_stack([np.asarray(t[c]) for c in cols])
                a,b=[tables[file] for file in r['files']]
                first=a[a[:,0]==r['labels'][0]][0]
                r['xy']=first[1:3].tolist()
                # Include all neighbors within 3 pixels, even those rejected by quality cuts.
                close=b[np.max(abs(b[:,1:3]-first[1:3]),axis=1)<=3]
                r['neighbors']=close[:,1:3].tolist()
                r['matched']=int(np.flatnonzero(close[:,0]==r['labels'][1])[0])
                r['expected']=1
        output[name]=[v for v in cases if 'expected' in v]
    if (root/'report.json').exists():
        data=json.loads((root/'report.json').read_text())
        output['red']=[dict(r,expected=r['psf'],files=data['files']) for r in data['candidates']]
    return output


if __name__=='__main__':
    from sky_learning import SPECS
    import sky_learning as sky
    # Use the same observation groups as the dashboard, before model fitting.
    root=Path(sys.argv[1])
    data=extract(root)
    result={}
    for name,rows in data.items():
        if not rows:continue
        groups=getattr(sky,name)(root,collect=True)
        result[name]=dict(cases=rows,groups=groups,features=SPECS[name][0],target=SPECS[name][1])
    Path(sys.argv[2]).write_text(json.dumps(result,allow_nan=False))
