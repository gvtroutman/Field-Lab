"""Offline wavelength comparisons. All thresholds are screening heuristics."""
import json
from pathlib import Path
import sys
import numpy as np
from astropy.coordinates import SkyCoord
import roman

BANDS = roman.BANDS
DESCRIPTIONS = {
    'Reversals': 'Nearby sources swap brightness order by at least 5σ in both bands and both flux estimates. Variability needs repeat observations.',
    'Companions': 'Resolved neighbors within 5″ gain at least 4× in relative brightness. Proximity alone cannot establish a bound system.',
    'Fading': 'An interior band falls below half its adjacent-band geometric mean by 5σ in both flux estimates. Missing detections have no measured upper limit.',
    'Transits': 'Paired light curves with a depth difference of at least 5σ. Check contamination and stellar variability.',
    'Rings and dust': 'Excess light in an outer aperture relative to isolated stars. Check blends and PSF variation. Only image tests measure annular structure.',
    'Size outliers': 'Unusual aperture flux among extended sources of similar apparent width. Angular width is a proxy, not an independent physical radius.'
}


def reversal(a, b, ea, eb):
    z = (a-b)/np.hypot(ea, eb)
    return np.minimum(z.max(axis=-1), -z.min(axis=-1))


def weak_contrast(blue, blue_err, red, red_err, primary_blue, pb_err, primary_red, pr_err):
    upper = (np.maximum(0,blue)+3*blue_err)/(primary_blue-3*pb_err)
    lower = (red-3*red_err)/(primary_red+3*pr_err)
    return upper, lower/upper


def fading(f, e):
    ref = np.sqrt(f[..., :-2]*f[..., 2:])
    err = .5*ref*np.hypot(e[..., :-2]/f[..., :-2], e[..., 2:]/f[..., 2:])
    mid = f[..., 1:-1]
    return np.where(mid < .5*ref, (ref-mid)/np.hypot(err, e[..., 1:-1]), 0)


def depth_test(flux, error, inside):
    f, e, mask = np.asarray(flux, float), np.asarray(error, float), np.asarray(inside)
    if (f.ndim != 2 or f.shape[0] != 2 or e.shape != f.shape or mask.shape != (f.shape[1],)
            or mask.dtype.kind != 'b' or min(mask.sum(), (~mask).sum()) < 10
            or not np.all(np.isfinite(f) & np.isfinite(e) & (e > 0) & (f > 0))):
        raise ValueError('Need two positive flux and error series and a shared boolean transit mask with ≥10 samples per state')
    def mean(m):
        w = e[:, m]**-2
        return (f[:, m]*w).sum(1)/w.sum(1), w.sum(1)**-.5
    a, sa = mean(mask)
    b, sb = mean(~mask)
    d = 1-a/b
    sd = np.hypot(sa/b, a*sb/b**2)
    return dict(depthPPM=(d*1e6).tolist(), errorPPM=(sd*1e6).tolist(),
                score=float(abs(d[0]-d[1])/np.linalg.norm(sd)), dip=bool(np.max(d/sd)>=5))


def ring_test(image, psf):
    """Subtract a centered reference star and compare annuli with adjacent sky."""
    im, p = np.asarray(image, float), np.asarray(psf, float)
    if (im.ndim != 2 or im.shape != p.shape or im.shape[0] != im.shape[1] or
            len(im)%2 != 1 or len(im)<33 or not np.isfinite(im+p).all()):
        raise ValueError('Expected aligned, odd square cutouts ≥33 pixels')
    y, x = np.indices(im.shape)-len(im)//2
    r = np.hypot(x, y)
    sky = r > len(im)*.44
    p = p-np.median(p[sky])
    im = im-np.median(im[sky])
    core = r < 3
    if np.sum(p[core])<=0:
        raise ValueError('Reference needs a positive core')
    residual = im-p*im[core].sum()/p[core].sum()
    noise = max(1e-12, 1.4826*np.median(abs(residual[sky]-np.median(residual[sky]))))
    scores = []
    for i in range(5, int(len(im)*.4)):
        ann = abs(r-i)<1
        outer = (abs(r-i)>=2)&(abs(r-i)<4)
        scores.append((float((np.median(residual[ann])-np.median(residual[outer]))/noise), i))
    score, radius = max(scores)
    return dict(score=score, radiusPixels=radius)


def robust(v):
    med = np.median(v)
    return (v-med)/max(1e-8, 1.4826*np.median(abs(v-med)))


def survey(root, results, info):
    files, tables = zip(*roman.catalogs(root, ['aper08_flux','aper08_flux_err','fwhm']))
    info['files'] = files
    coords = [SkyCoord(t['ra'], t['dec'], unit='deg') for t in tables]
    base = coords[-1]
    matches, clean, offsets = [], [], []
    for c, t in zip(coords, tables):
        idx, sep, _ = base.match_to_catalog_sky(c)
        back = c.match_to_catalog_sky(base)[0]
        m = {k:v[idx] for k,v in t.items()}
        good = (sep.arcsec<.12)&(back[idx]==np.arange(len(base)))&(m['nn_distance']>1)
        for key in ['image_flags','image_flags2','warning_flags','psf_flags']:
            good &= m[key]==0
        matches.append(m)
        clean.append(good)
        offsets.append(sep.arcsec)
    def col(k):
        return np.column_stack([m[k] for m in matches]).astype(float)
    f, e, a, u, wide, we = map(col, ['psf_flux','psf_flux_err','aper04_flux','aper04_flux_err','aper08_flux','aper08_flux_err'])
    valid = np.column_stack(clean)&(col('is_extended')==0)&np.isfinite(f+e+a+u)&(e>0)&(u>0)
    # At low S/N allow noise to dominate. At high S/N veto severe
    # disagreements between the aperture and fitted point-source photometry.
    consistent = abs(f-a) <= .35*np.maximum(abs(f),abs(a))+3*np.hypot(e,u)
    info['disagreements'] = int((valid&~consistent).sum())
    valid &= consistent
    strong = valid&(f>=10*e)&(a>=10*u)
    ids = np.flatnonzero(strong.all(1))
    info['fourBandStars'] = len(ids)
    def source(i):
        return dict(label=int(matches[-1]['label'][i]), ra=float(base.ra.deg[i]), dec=float(base.dec.deg[i]))
    def details(i):
        return dict(**source(i), flux=f[i].tolist(), error=e[i].tolist(), aperture=a[i].tolist(),
                    apertureError=u[i].tolist(), maxOffsetArcsec=float(np.max(np.array(offsets)[:,i])))
    if len(ids)>1:
        left, right, sep, _ = base[ids].search_around_sky(base[ids], 10*roman.u.arcsec)
        keep = (left<right)&(sep.arcsec>1)
        l, h = ids[left[keep]], ids[right[keep]]
        distances = sep.arcsec[keep]
        info['pairs'] = len(l)
        score = np.minimum(reversal(f[l],f[h],e[l],e[h]), reversal(a[l],a[h],u[l],u[h]))
        for k,(i,j) in enumerate(zip(l,h)):
            ratio, ap = f[i]/f[j], a[i]/a[j]
            pair = dict(**details(i), neighbor=details(j), separation=float(distances[k]), ratios=ratio.tolist())
            lo, hi = ratio.argmin(), ratio.argmax()
            agreement = min((a[j,lo]-a[i,lo])/np.hypot(u[i,lo],u[j,lo]),
                            (a[i,hi]-a[j,hi])/np.hypot(u[i,hi],u[j,hi]),
                            (f[j,lo]-f[i,lo])/np.hypot(e[i,lo],e[j,lo]),
                            (f[i,hi]-f[j,hi])/np.hypot(e[i,hi],e[j,hi]))
            if score[k]>=5 and agreement>=5:
                results['Reversals'].append(dict(**pair, score=float(ratio[hi]/ratio[lo]), significance=float(agreement)))
            gain = min(ratio[hi]/ratio[lo], ap[hi]/ap[lo])
            if distances[k]<=5 and gain>=4 and (ratio[lo]<=.1 or ratio[hi]>=10):
                results['Companions'].append(dict(**pair, score=float(gain)))
    # A companion can fall below the four-band cut. Use measured faint flux
    # and a conservative upper bound, never substitute zero for a missing match.
    red = np.flatnonzero(strong[:,-1]&strong[:,-2]&valid[:,0]&~strong[:,0])
    if len(ids) and len(red):
        x,y,d,_ = base[red].search_around_sky(base[ids],5*roman.u.arcsec)
        for i,j,sep in zip(ids[x],red[y],d.arcsec):
            if sep<=1:continue
            bounds = []
            for flux,err in [(f,e),(a,u)]:
                bounds.append(weak_contrast(flux[j,0],err[j,0],flux[j,-1],err[j,-1],
                                            flux[i,0],err[i,0],flux[i,-1],err[i,-1]))
            gain = min(v[1] for v in bounds)
            if max(v[0] for v in bounds)<=.1 and gain>=4:
                results['Companions'].append(dict(**source(j),neighbor=details(i),score=float(gain),
                    separation=float(sep),weakBlue=True,upperRatio=float(max(v[0] for v in bounds)),
                    redRatio=float(f[j,-1]/f[i,-1])))
    for j in (1,2):
        use = strong[:,j-1]&strong[:,j+1]&valid[:,j]
        ix = np.flatnonzero(use)
        scores = np.minimum(fading(f[ix,j-1:j+2],e[ix,j-1:j+2]), fading(a[ix,j-1:j+2],u[ix,j-1:j+2]))[:,0]
        for i,s in zip(ix,scores):
            if s>=5:
                results['Fading'].append(dict(**source(i),band=BANDS[j],score=float(s),
                    flux=f[i,j-1:j+2].tolist(),error=e[i,j-1:j+2].tolist(),
                    aperture=a[i,j-1:j+2].tolist(),apertureError=u[i,j-1:j+2].tolist()))
    for j,m in enumerate(matches):
        ok = strong[:,j]&(m['nn_distance']>2)&np.isfinite(wide[:,j]+we[:,j])&(we[:,j]>0)&(wide[:,j]>10*we[:,j])
        ix = np.flatnonzero(ok)
        if len(ix)>=30:
            ratio = wide[ix,j]/a[ix,j]
            z = robust(np.log(ratio))
            err = np.hypot(we[ix,j]/wide[ix,j],u[ix,j]/a[ix,j])
            for i,s,q in zip(ix,np.minimum(z,np.log(ratio/np.median(ratio))/err),ratio):
                if s>=5:
                    results['Rings and dust'].append(dict(**source(i),score=float(s),band=BANDS[j],outerRatio=float(q)))
    t = tables[-1]
    width = t['fwhm'].astype(float)
    good = (t['is_extended']==1)&(t['nn_distance']>1)&np.isfinite(width)&(width>0)
    for key in ['image_flags','image_flags2','warning_flags']:
        good &= t[key]==0
    good &= (u[:,-1]>0)&(a[:,-1]>10*u[:,-1])&np.isfinite(a[:,-1])
    ix = np.flatnonzero(good)
    info['extended'] = len(ix)
    for i in ix:
        peers = ix[(abs(width[ix]/width[i]-1)<.1)&(ix!=i)]
        if len(peers)<30:continue
        ref = np.log(a[peers,-1])
        z = (np.log(a[i,-1])-np.median(ref))/max(.01,1.4826*np.median(abs(ref-np.median(ref))))
        if abs(z)>=4:
            results['Size outliers'].append(dict(**source(i),band=BANDS[-1],score=float(abs(z)),width=float(width[i]),
                flux=float(a[i,-1]),peerMedian=float(np.exp(np.median(ref))),peers=len(peers)))


def controls():
    rng = np.random.default_rng(7421)
    n = 200
    # Illustrative ranks only. JPEG pixel values cannot supply calibrated fluxes.
    reference = reversal(np.array([1.,3.]),np.array([3.,1.]),.1,.1)
    error = np.ones((n,4))
    primary = np.full((n,4),500.)
    secondary = np.full((n,4),30.)
    secondary[:,0] = rng.uniform(1,16,n)
    secondary[:,-1] = rng.uniform(60,240,n)
    measured = secondary+rng.normal(size=secondary.shape)
    clean = (measured>=10).all(1)
    ratio = measured/primary
    weak, gain = weak_contrast(measured[:,0],1,measured[:,-1],1,500,1,500,1)
    recovered = (clean & (ratio[:,-1]>=4*ratio[:,0])) | (~clean & (weak<=.1)&(gain>=4))
    continuum = np.full((n,4),30.)
    absorbed = continuum.copy()
    absorbed[:,1] *= rng.uniform(.05,.45,n)
    observed = absorbed+rng.normal(size=absorbed.shape)
    null = continuum+rng.normal(size=continuum.shape)
    mask = np.arange(100)<25
    series = np.ones((2,100))
    series[:,mask] -= np.array([[.01],[.015]])
    err = np.full_like(series,.001)
    y,x = np.indices((51,51))-25
    r = np.hypot(x,y)
    psf = 1000*np.exp(-r**2/5)
    sky = psf+rng.normal(size=r.shape)
    return dict(seed=7421, trials=n, neptuneTritonOrderSwap=bool(reference>=5),
        reference='Illustrative visible/infrared ordering only, no calibrated Neptune photometry.',
        companionMissedByFourBandCut=int((~clean).sum()), companionRecovered=int(recovered.sum()),
        absorptionMissedByFourBandCut=int((observed<10).any(1).sum()),
        absorptionRecovered=int((fading(observed,error)[:,0]>=5).sum()),
        continuumFalseFlags=int((fading(null,error)>=5).any(1).sum()),
        transit=depth_test(series,err,mask),ring=ring_test(sky+10*np.exp(-.5*(r-12)**2),psf),
        noRing=ring_test(sky,psf))


def run(root):
    results = {name:[] for name in DESCRIPTIONS}
    info = dict(bands=BANDS, warnings=[], pairedCurves=0, images=0)
    try:
        survey(root,results,info)
    except FileNotFoundError:
        info['warnings'].append('Roman catalogs unavailable. Only supplied inputs and controls ran.')
    for path in sorted((root/'spectral-input').glob('*.json')):
        try:
            d = json.loads(path.read_text(encoding='utf-8-sig'))
            if d['kind']=='transit':
                row = depth_test(d['flux'],d['error'],d['inside'])
                info['pairedCurves'] += 1
                if row['dip'] and row['score']>=5:
                    results['Transits'].append(dict(row,file=path.name))
            elif d['kind']=='image':
                row = ring_test(d['image'],d['psf'])
                info['images'] += 1
                if row['score']>=5:
                    results['Rings and dust'].append(dict(row,file=path.name))
            elif d['kind']=='size':
                radius, flux, expected, sigma = (float(d[k]) for k in ('angularRadius','flux','expectedPerArea','sigma'))
                if not all(np.isfinite(v) and v>0 for v in (radius,flux,expected,sigma)):
                    raise ValueError('Expected positive finite size inputs')
                prediction = np.pi*radius**2*expected
                score = abs(flux-prediction)/sigma
                if score>=5:
                    results['Size outliers'].append(dict(file=path.name,score=score,expected=prediction,flux=flux,radius=radius))
                info['sizes'] = info.get('sizes',0)+1
            else:
                raise ValueError('Unknown input type')
        except (ValueError,KeyError,TypeError,OSError,OverflowError) as exc:
            info['warnings'].append(f'{path.name}: {exc}')
    for rows in results.values():
        rows.sort(key=lambda row:-row['score'])
    from datetime import datetime, timezone
    return dict(created=datetime.now(timezone.utc).isoformat(), info=info, descriptions=DESCRIPTIONS,
                results=results, controls=controls())


if __name__=='__main__':
    root = Path(sys.argv[1])
    report = run(root)
    tmp = root/'spectral.tmp'
    tmp.write_text(json.dumps(report,allow_nan=False))
    tmp.replace(root/'spectral.json')
    print({k:len(v) for k,v in report['results'].items()},report['controls'])
