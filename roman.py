"""Build a reproducible review list from four public Roman WFI catalogs."""
from pathlib import Path
import json
import numpy as np
import pyarrow.parquet as pq
from astropy.coordinates import SkyCoord
import astropy.units as u

BANDS = ['f062','f087','f106','f129']
CELL = '160m57x49y36'
ROOT = Path(__file__).resolve().parent/'data'/'sky'


def catalogs(folder=None, extra=()):
    root = ROOT if folder is None else folder
    root.mkdir(parents=True,exist_ok=True)
    paths = [list(root.glob(f'r01059_*_{CELL}_{b}_cat.parquet')) for b in BANDS]
    if not all(paths):
        if folder is not None:
            raise FileNotFoundError("Missing Roman catalog")
        from astroquery.mast import MastMissions
        mast = MastMissions(mission='roman_wfi')
        obs = mast.query_criteria(program='01059',skycell_name=CELL,limit=100)
        products = mast.get_product_list(obs[[str(x).lower() in BANDS for x in obs['optical_element']]])
        cats = products[[str(x).endswith('_cat.parquet') for x in products['filename']]]
        if len(cats)!=4:raise ValueError('Expected four Roman catalogs')
        mast.download_products(cats,download_dir=str(ROOT),flat=True)
        paths = [list(root.glob(f'r01059_*_{CELL}_{b}_cat.parquet')) for b in BANDS]
    for (path,) in paths:
        t = pq.read_table(path)
        assert t.schema.metadata[b'roman.meta.telescope']==b'ROMAN'
        cols = ['label','ra','dec','nn_distance','is_extended','image_flags','image_flags2',
                'warning_flags','psf_flags','psf_flux','psf_flux_err','aper04_flux','aper04_flux_err']
        yield path.name,{k:np.array(t[k]) for k in [*cols, *extra]}


def scan():
    files, tables = zip(*catalogs())
    coords = [SkyCoord(t['ra']*u.deg,t['dec']*u.deg) for t in tables]
    ids = np.arange(len(coords[0]))
    valid = np.ones(len(ids),bool)
    matched = []
    offsets = []
    for t,c in zip(tables,coords):
        idx,sep,_ = coords[0].match_to_catalog_sky(c)
        back = c.match_to_catalog_sky(coords[0])[0]
        valid &= (back[idx]==ids) & (sep.arcsec<.12)
        offsets.append(sep.arcsec)
        row = {k:v[idx] for k,v in t.items()}
        valid &= (row['nn_distance']>1) & (row['is_extended']==0)
        for k in ['image_flags','image_flags2','warning_flags','psf_flags']:
            valid &= row[k]==0
        for k in ['psf_flux','aper04_flux']:
            err = row[k+'_err']
            valid &= (err>0) & (row[k]>=10*err) & np.isfinite(row[k])
        matched.append(row)
    ix = ids[valid]
    if len(ix)<30:raise ValueError('Too few usable matches')
    def colors(key):
        flux = np.array([t[key][ix] for t in matched],float)
        mag = -2.5*np.log10(flux)
        color = mag[::2]-mag[1::2]
        med = np.median(color,axis=1,keepdims=True)
        scale = 1.4826*np.median(abs(color-med),axis=1,keepdims=True)
        return color,(color-med)/scale,med.ravel().tolist(),scale.ravel().tolist()
    psf,z,median,scale = colors('psf_flux')
    ap,za,amed,ascale = colors('aper04_flux')
    score = np.minimum(z,za).min(axis=0)
    rows = []
    for k in np.argsort(-score):
        if score[k]<2:break
        i = ix[k]
        rows.append(dict(ra=float(tables[0]['ra'][i]),dec=float(tables[0]['dec'][i]),
            labels=[int(t['label'][i]) for t in matched],score=float(score[k]),
            maxOffset=float(np.max(np.array(offsets)[:,i])),
            psf=psf[:,k].tolist(),aperture=ap[:,k].tolist(),
            flux=[float(t['psf_flux'][i]) for t in matched],
            error=[float(t['psf_flux_err'][i]) for t in matched]))
    return dict(files=files,cell=CELL,bands=BANDS,count=len(ix),candidates=rows,
                median=median,scale=scale,apertureMedian=amed,apertureScale=ascale,
                points=psf.T.round(4).tolist())


if __name__=='__main__':
    report=scan()
    print(report['count'],len(report['candidates']),report['candidates'][:1])
    tmp=ROOT/'report.tmp'
    tmp.write_text(json.dumps(report,allow_nan=False))
    tmp.replace(ROOT/'report.json')
