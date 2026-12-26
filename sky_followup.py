"""Independent follow-up screens over cached public observations."""
import csv,json
from pathlib import Path
import numpy as np


def review(folder):
    def read(pattern):
        return [r for p in sorted(folder.glob(pattern)) for r in json.loads(p.read_text())['rows']]
    result={}
    galaxies=[]
    with (folder/'gz2-sample.csv').open() as f:
        for r in csv.DictReader(f):
            a='t01_smooth_or_features_a01_smooth_'
            b='t01_smooth_or_features_a02_features_or_disk_'
            if int(r['total_classifications'])<30:continue
            raw=float(r[a+'fraction'])-float(r[b+'fraction'])
            adjusted=float(r[a+'debiased'])-float(r[b+'debiased'])
            if raw*adjusted<0 and abs(raw-adjusted)>=.2:
                galaxies.append(dict(id=r['dr7objid'],raw=raw,adjusted=adjusted,ra=r['ra'],dec=r['dec']))
    result['Galaxy Zoo']=dict(goal='Find galaxies whose preferred classification flips after debiasing with a margin shift of at least 0.20.',rows=galaxies)
    roman=read('roman-?.json')
    groups={}
    for r in roman:
        for path,index in zip(r['files'],r['labels']):
            groups.setdefault((path,index),[]).append(r)
    result['Roman']=dict(goal='Find extended sources linked through a common detection in two adjacent filter pairs.',
        rows=[dict(file=f,label=i,ra=rs[0]['ra'],dec=rs[0]['dec'],titles=[r['title'] for r in rs]) for (f,i),rs in groups.items() if len({tuple(x['files']) for x in rs})>1])
    wise=[]
    for r in read('wise-?.json'):
        t=np.array(r['mjd'])
        xy=np.array(r['points'])
        fit=np.polyfit(t[:-2]-t[0],xy[:-2],1)
        residual=np.linalg.norm((t[-2:]-t[0])[:,None]*fit[0]+fit[1]-xy[-2:],axis=1)
        if max(residual)<1:
            wise.append(dict(ra=r['ra'],dec=r['dec'],errors=residual.tolist()))
    result['NEOWISE']=dict(goal='Refit saved tracks without the last two visits. Check whether both positions fall within one arcsecond.',rows=wise)
    stars=read('transits-*.json')
    result['TESS']=dict(goal=f'Find periodic dips without a direct catalog match with no failed or missing checks among {len(stars)} light curves.',
        rows=[dict(title=r['title'],period=r['period'],snr=r['snr']) for r in stars if not r['known'] and r['checks'] and all(c['passed'] is True for c in r['checks'])])
    return result


if __name__=='__main__':
    import sys
    folder=Path(sys.argv[1])
    data=review(folder)
    print({k:len(v['rows']) for k,v in data.items()})
    tmp=folder/'followup.tmp'
    tmp.write_text(json.dumps(data,allow_nan=False))
    tmp.replace(folder/'followup.json')
