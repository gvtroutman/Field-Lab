"""Bounded public archive searches. No volunteer accounts or submissions."""
import base64
import csv
import gzip
import io
import json
import re
import sys
import time
from pathlib import Path
from xml.etree import ElementTree

import numpy as np
import pyarrow.parquet as pq
import requests
from astropy.timeseries import BoxLeastSquares
from astropy.io import fits
from astropy.table import Table
from PIL import Image
from scipy.ndimage import median_filter
from scipy.spatial import cKDTree

ROOT = Path(sys.argv[1]) if __name__=='__main__' and len(sys.argv)>1 else Path('data/sky')
FIELDS = [(133.78,-7.245),(269.45,4.74),(133.84,-7.245),(269.51,4.74)]
TARGETS = [(261136679,1),(307210830,2),(259377017,3),(231670397,1)]
GZ = 'https://gz2hart.s3.amazonaws.com/gz2_hart16.csv.gz'
IRSA = 'https://irsa.ipac.caltech.edu/cgi-bin/Gator/nph-query'


def cache(path, url, limit=10000000):
    if not path.exists():
        with requests.get(url,stream=True,timeout=(10,65)) as r:
            r.raise_for_status()
            data=bytearray()
            for block in r.iter_content(65536):
                data.extend(block)
                if len(data)>limit:raise ValueError('Download exceeds batch limit')
        tmp=path.with_suffix('.part')
        tmp.write_bytes(data)
        tmp.replace(path)
    return path


def lightcurve(tic,sector):
    s=f'{tic:016}'
    folder=f'https://archive.stsci.edu/missions/tess/tid/s{sector:04}/'+'/'.join(s[j:j+4] for j in range(0,16,4))+'/'
    listing=cache(ROOT/f'tess{tic}-{sector}.html',folder).read_text()
    filename=re.findall(r'href="(tess[0-9-]+s[0-9-]+s_lc[.]fits)"',listing)[0]
    path=cache(ROOT/filename,folder+filename)
    with fits.open(path) as h:
        if h[0].header['TICID']!=tic or h[0].header['SECTOR']!=sector:raise ValueError('Target mismatch')
        t=h[1].data
        good=(t['QUALITY']==0)&np.isfinite(t['TIME'])&np.isfinite(t['PDCSAP_FLUX'])&(t['PDCSAP_FLUX']>0)
        x,y=t['TIME'][good].astype(float),t['PDCSAP_FLUX'][good].astype(float)
        raw=t['SAP_FLUX'][good].astype(float)
        ra,dec=h[0].header['RA_OBJ'],h[0].header['DEC_OBJ']
    y/=median_filter(y,size=401,mode='nearest')
    # Bin contiguous cadences into ten minutes, retaining gaps.
    k=np.unique(np.floor(x*144),return_inverse=True)[1]
    n=np.bincount(k)
    tx=np.bincount(k,weights=x)/n
    fy=np.bincount(k,weights=y)/n
    model=BoxLeastSquares(tx,fy)
    res=model.autopower([.06,.10,.15],minimum_period=.8,maximum_period=9,frequency_factor=3)
    ix=res.power.argmax()
    period,epoch,duration=map(float,(res.period[ix],res.transit_time[ix],res.duration[ix]))
    phase=(x-epoch+period/2)%period-period/2
    events=np.rint((x-epoch)/period)
    depths=[]
    raw_depths=[]
    for j in np.unique(events):
        mask=events==j
        inside=y[mask&(abs(phase)<duration/2)]
        outside=y[mask&(abs(phase)>duration)&(abs(phase)<2*duration)]
        if len(inside)>=10 and len(outside)>=10:
            depths.append(round(float((np.median(outside)-np.median(inside))*1e6),1))
            base=np.nanmedian(raw[mask&(abs(phase)>duration)&(abs(phase)<2*duration)])
            dip=np.nanmedian(raw[mask&(abs(phase)<duration/2)])
            if np.isfinite(base+dip) and base>0:raw_depths.append(round(float((1-dip/base)*1e6),1))
    points=[]
    for a in np.linspace(-2,2,61):
        v=y[abs(phase/duration-a)<1/30]
        if len(v):points.append([round(float(a*duration*24),3),round(float((np.median(v)-1)*1e6),1)])
    url="https://exoplanetarchive.ipac.caltech.edu/TAP/sync?query=select+pl_name,pl_orbper+from+pscomppars+where+tic_id='TIC+"+str(tic)+"'&format=csv"
    cat=cache(ROOT/f'tic{tic}.csv',url).read_text()
    if 'pl_orbper' not in cat:raise ValueError('Catalog unavailable')
    known=[r for r in csv.DictReader(io.StringIO(cat)) if r['pl_orbper']]
    matches=[r['pl_name'] for r in known if abs(period/float(r['pl_orbper'])-1)<.01]
    return dict(count=len(x),source=folder+filename,rows=[dict(title=f'TIC {tic} / Sector {sector}',
        ra=ra,dec=dec,period=period,epoch=epoch,duration=duration,points=points,depths=depths,
        catalog=url,known=known,rawDepths=raw_depths,source=folder+filename,metric=f'{period:.4f} days',
        note=f'Dips in {sum(d>0 for d in depths)}/{len(depths)} corrected and {sum(d>0 for d in raw_depths)}/{len(raw_depths)} raw events. '+
        ('Period within 1% of '+', '.join(matches) if matches else 'No direct period match. Check aliases and eclipsing binaries.'))])


def tess(i):
    tic,sector=TARGETS[i]
    result=lightcurve(tic,sector)
    parent=result['source'].rsplit('/',2)[0]+'/'
    listing=cache(ROOT/f'group{i}.html',parent).read_text()
    others=[tic//10000*10000+int(v) for v in re.findall('href="([0-9]{4})/"',listing)]
    for other in [v for v in others if v!=tic][:2]:
        extra=lightcurve(other,sector)
        result['rows'].extend(extra['rows'])
        result['count']+=extra['count']
    return result


def galaxy(i):
    path=ROOT/'gz2-sample.csv'
    if not path.exists():
        with requests.get(GZ,stream=True,timeout=40) as r:
            r.raise_for_status()
            with gzip.GzipFile(fileobj=r.raw) as g:
                sample=b''.join(g.readline() for _ in range(4001))
        path.write_bytes(sample)
    data=list(csv.DictReader(path.open()))[1000*i:1000*(i+1)]
    rows=[]
    for v in data:
        smooth=float(v['t01_smooth_or_features_a01_smooth_fraction'])
        disk=float(v['t01_smooth_or_features_a02_features_or_disk_fraction'])
        votes=int(v['total_classifications'])
        if votes<30 or smooth+disk<.95:continue
        rows.append(dict(title='SDSS '+v['dr7objid'],ra=float(v['ra']),dec=float(v['dec']),
            smooth=smooth,disk=disk,votes=votes,metric=f'{votes} classifications',
            note=f'Smooth {smooth:.0%} / Features or disk {disk:.0%}. Inspect the SDSS image for faint structure.'))
    rows=sorted(rows,key=lambda r:abs(r['smooth']-r['disk']))[:4]
    for r in rows:
        url=f"https://skyserver.sdss.org/dr18/SkyServerWS/ImgCutout/getjpeg?ra={r['ra']:.6f}&dec={r['dec']:.6f}&scale=0.4&width=240&height=240"
        image=cache(ROOT/(r['title'][5:]+'.jpg'),url)
        with Image.open(image) as im:im.verify()
        r.update(image=base64.b64encode(image.read_bytes()).decode(),cutout=url)
    return dict(count=len(data),source=GZ,rows=rows)


def wise(i):
    ra,dec=FIELDS[i]
    path=ROOT/f'wise{i}.tbl'
    params=dict(catalog='neowiser_p1bs_psd',spatial='Cone',objstr=f'{ra} {dec}',radius='85',
                radunits='arcsec',outfmt='6',selcols='ra,dec,mjd,w2mpro,w2snr,cc_flags,scan_id')
    url=requests.Request('GET',IRSA,params=params).prepare().url
    if not path.exists():
        response=requests.get(url,timeout=(10,100))
        response.raise_for_status()
        link=ElementTree.fromstring(response.content).findtext('output/outASCII','').strip()
        if not re.match(r'https://irsa[.]ipac[.]caltech[.]edu(:443)?/workspace/',link):raise ValueError('IRSA unavailable')
        cache(path,link)
    t=Table.read(path,format='ascii.ipac')
    clean=t[(t['w2snr']>=6)&(t['cc_flags']=='0000')&(~np.ma.getmaskarray(t['w2mpro']))]
    clean.sort('mjd')
    factor=3600*np.cos(np.deg2rad(dec))
    xy=np.column_stack([(clean['ra']-ra)*factor,(clean['dec']-dec)*3600])
    epochs=[]
    for ids in np.split(np.arange(len(clean)),np.flatnonzero(np.diff(clean['mjd'])>45)+1):
        if len(ids)<3:continue
        tree=cKDTree(xy[ids])
        clusters=[]
        for j in tree.query_ball_tree(tree,1.5):
            if len(j)<3:continue
            group=ids[j]
            pos=np.median(xy[group],axis=0)
            if any(np.linalg.norm(pos-v[:2])<2 for v in clusters):continue
            clusters.append(np.r_[pos,np.median(np.asarray(clean['w2mpro'][group])),np.median(clean['mjd'][group])])
        if clusters:epochs.append(np.array(clusters))
    rows=[]
    if len(epochs)>=6:
        # Infer a line from two visits and require supporting detections on other visits.
        for a in epochs[0]:
            for b in epochs[-1]:
                vel=(b[:2]-a[:2])*365.25/(b[3]-a[3])
                if not 0.7<np.linalg.norm(vel)<12 or abs(a[2]-b[2])>.6:continue
                track=[]
                for e in epochs:
                    err=np.linalg.norm(e[:,:2]-a[:2]-(e[:,3:]-a[3])*vel/365.25,axis=1)
                    k=err.argmin()
                    if err[k]<1.8 and abs(e[k,2]-a[2])<.65:track.append(e[k])
                if len(track)<max(6,.55*len(epochs)):continue
                v=np.array(track)
                years=(v[:,3]-v[0,3])/365.25
                slope,intercept=np.polyfit(years,v[:,:2],1)
                residual=np.linalg.norm(v[:,:2]-intercept-years[:,None]*slope,axis=1)
                speed=float(np.linalg.norm(slope))
                if np.median(residual)>.85:continue
                rows.append(dict(title=f'Field {ra}, {dec}',ra=ra+a[0]/factor,dec=dec+a[1]/3600,
                    metric=f'{speed:.2f} arcsec/yr',points=v[:,:2].round(3).tolist(),mjd=v[:,3].tolist(),
                    w2=v[:,2].tolist(),motion=slope.tolist(),residual=residual.tolist(),
                    note=f'{len(v)} of {len(epochs)} visits align. Median residual {np.median(residual):.2f} arcsec. Check parallax, blending and known movers.'))
    return dict(count=len(t),source=url,rows=sorted(rows,key=lambda r:-len(r['points']))[:5],epochs=len(epochs))


def roman_zoo(i):
    # Use paired measurements in a second band to reject single-filter artifacts.
    bands=['f129','f106','f087','f062']
    paths=[next(ROOT.glob(f'r01059_*_160m57x49y36_{b}_cat.parquet')) for b in [bands[i],bands[(i+1)%4]]]
    filename=paths[0].name.replace('_cat.parquet','_preview.png')
    dataset=filename[:-12]
    url='https://mast.stsci.edu/search/roman_wfi/api/v0.1/retrieve_product?product_name='+dataset+'%2F'+filename
    image=cache(ROOT/filename,url)
    with Image.open(image) as im:
        assert im.width==im.height
        im.verify()
    def read(path):
        t=pq.read_table(path)
        assert t.schema.metadata[b'roman.meta.wcsinfo.image_shape.0']==b'5000'
        keys=['label','ra','dec','x_centroid','y_centroid','image_flags','image_flags2','warning_flags',
              'is_extended','nn_distance','semimajor','semiminor','kron_flux','kron_flux_err']
        a={k:np.array(t[k]) for k in keys}
        good=(a['is_extended']==1)&(a['nn_distance']>1.5)&(a['kron_flux_err']>0)&(a['kron_flux']>20*a['kron_flux_err'])
        for key in ['image_flags','image_flags2','warning_flags']:good &= a[key]==0
        for key in ['x_centroid','y_centroid']:good &= (a[key]>160)&(a[key]<4840)
        return len(t),{k:v[good] for k,v in a.items()}
    count,a=read(paths[0])
    _,b=read(paths[1])
    def pos(t):return np.c_[t['x_centroid'],t['y_centroid']]
    sep,idx=cKDTree(pos(b)).query(pos(a))
    rows=[]
    for k in np.argsort(-a['semimajor']):
        if sep[k]>2:continue
        j=idx[k]
        if not .5<a['semimajor'][k]/b['semimajor'][j]<2:continue
        rows.append(dict(title=f"{bands[i].upper()} source {a['label'][k]}",ra=float(a['ra'][k]),dec=float(a['dec'][k]),
              metric=f"{a['semimajor'][k]:.2f} arcsec",x=float(a['x_centroid'][k])/5000,y=1-float(a['y_centroid'][k])/5000,
              preview=filename,files=[p.name for p in paths],labels=[int(a['label'][k]),int(b['label'][j])],
              note=f"Extended in both {bands[i].upper()} and {bands[(i+1)%4].upper()}. Semimajor axis shown. Blends and nebulosity can mimic galaxies."))
        if len(rows)==5:break
    return dict(count=count,rows=rows,source=url)


SEARCHES={'wise':wise,'tess':tess,'galaxy':galaxy,'roman':roman_zoo}


def batch(i):
    ROOT.mkdir(parents=True,exist_ok=True)
    for name,fn in SEARCHES.items():
        path=ROOT/f'{name}-{i}.json'
        if path.exists():continue
        try:
            report=fn(i)
            report.update(batch=i+1,created=time.time())
            tmp=path.with_suffix('.tmp')
            tmp.write_text(json.dumps(report,allow_nan=False))
            tmp.replace(path)
            print(name,report['count'],len(report['rows']),flush=True)
        except Exception as exc:
            print(name,type(exc).__name__,str(exc)[:200],file=sys.stderr,flush=True)


if __name__=='__main__':
    batch(int(sys.argv[2]) if len(sys.argv)>2 else 0)
    from sky_learning import build
    build(ROOT)
