"""Vet periodic dips in public TESS light curves, then scan more stars in small batches.

A dip that survives every check is a lead for closer inspection, never a planet claim.
Run with the sky interpreter:  python transits.py data/sky BATCH
"""
import csv
import io
import json
import re
import sys
import time
from pathlib import Path

import numpy as np
import requests
from astropy.io import fits
from astropy.timeseries import BoxLeastSquares, LombScargle
from scipy.ndimage import median_filter

import citizen

STARS = 8            # New stars per batch
BATCHES = 30         # Batch 0 rechecks the stars from the first survey
SECTORS = 2          # Extra sectors to try for a surviving lead
R_SUN_IN_JUPITER = 9.95
MAST = 'https://mast.stsci.edu/api/v0/invoke'
KNOWN = 'https://exoplanetarchive.ipac.caltech.edu/TAP/sync?query=select+pl_name,pl_orbper+from+pscomppars+where+tic_id=%27TIC+{}%27&format=csv'


def read(path):
    with fits.open(path) as h:
        head = h[0].header
        t = h[1].data
        good = (t['QUALITY'] == 0) & np.isfinite(t['TIME']) & np.isfinite(t['PDCSAP_FLUX']) & (t['PDCSAP_FLUX'] > 0)
        x = t['TIME'][good].astype(float)
        y = t['PDCSAP_FLUX'][good].astype(float)
        star = dict(tic=int(head['TICID']), sector=int(head['SECTOR']), ra=float(head['RA_OBJ']),
                    dec=float(head['DEC_OBJ']), radius=head.get('RADIUS'), mag=head.get('TESSMAG'))
    return x, y / np.median(y), star


def flatten(y):
    return y / median_filter(y, size=401, mode='nearest')


def search(x, y):
    # Ten-minute bins, matching the first survey.
    k = np.unique(np.floor(x * 144), return_inverse=True)[1]
    n = np.bincount(k)
    model = BoxLeastSquares(np.bincount(k, weights=x) / n, np.bincount(k, weights=y) / n)
    r = model.autopower([.06, .10, .15], minimum_period=.8, maximum_period=9, frequency_factor=3)
    i = r.power.argmax()
    return float(r.period[i]), float(r.transit_time[i]), float(r.duration[i])


def noise(x, y, period, epoch, duration):
    """Scatter of dip-length averages away from the dips. Includes slow trends, not only photon noise."""
    phase = (x - epoch + period / 2) % period - period / 2
    out = abs(phase) > duration
    k = np.unique(np.floor(x[out] / duration), return_inverse=True)[1]
    n = np.bincount(k)
    means = np.bincount(k, weights=y[out]) / n
    means = means[n >= .5 * n.max()]
    return float(1.4826 * np.median(abs(means - np.median(means))) * 1e6)


def events(x, y, period, epoch, duration):
    """Depth in ppm of every covered dip, keyed by its orbit number."""
    phase = (x - epoch + period / 2) % period - period / 2
    number = np.rint((x - epoch) / period).astype(int)
    depths = {}
    for j in np.unique(number):
        here = number == j
        inside = y[here & (abs(phase) < duration / 2)]
        outside = y[here & (abs(phase) > duration) & (abs(phase) < 2 * duration)]
        if len(inside) >= 10 and len(outside) >= 10:
            depths[int(j)] = float((np.median(outside) - np.median(inside)) * 1e6)
    return depths


def strength(x, y, found):
    d = list(events(x, y, *found).values())
    return (np.mean(d) / max(noise(x, y, *found), 1e-9) * np.sqrt(len(d))) if d else 0.


def check(name, passed, text):
    # passed: True, False or None when the data cannot decide.
    return dict(name=name, passed=None if passed is None else bool(passed), text=text)


def vet(x, raw, star):
    """Each check tries to explain the dip as something other than a planet."""
    y = flatten(raw)
    # A single glitch can outshine a real repeating dip. Mask it and look again, twice at most.
    for _ in range(3):
        found = period, epoch, duration = search(x, y)
        depths = events(x, y, *found)
        d = np.array(list(depths.values()))
        if _ == 2 or len(d) < 3 or d.max() * len(d) < 2.5 * d.clip(0).sum():
            break
        keep = abs(x - epoch - list(depths)[int(d.argmax())] * period) > duration
        x, y, raw = x[keep], y[keep], raw[keep]
    d = np.array(list(depths.values()))
    sigma = noise(x, y, *found)
    snr = strength(x, y, found)
    checks = []
    upside = 2 - y
    false = strength(x, upside, search(x, upside))
    checks.append(check('Stronger than noise', snr >= 7 and snr > 1.25 * false,
        f'Dip strength {snr:.1f}. The strongest upward blip scores {false:.1f}. Needs 7 or more and a clear lead.'))
    checks.append(check('Seen at least three times', len(d) >= 3 or None,
        f'{len(d)} complete dips in this sector.' + ('' if len(d) >= 3 else ' More data is needed.')))
    freq = np.linspace(1 / 13, 10, 12000)
    # Remove the dips before measuring how the star itself varies.
    phase = (x - epoch + period / 2) % period - period / 2
    quiet = abs(phase) > .75 * duration
    power = LombScargle(x[quiet], raw[quiet]).power(freq)
    i = int(power.argmax())
    spin = 1 / freq[i]
    near = min((abs(period / (spin * m) - 1), m) for m in (.5, 1, 2))
    linked = power[i] > .1 and near[0] < .05
    checks.append(check('Not the star itself varying', not linked,
        f'Brightness varies smoothly every {spin:.2f} days (strength {power[i]:.2f} of 1), ' +
        ('which matches the dip period.' if linked else 'unrelated to the dips.')))
    odd = np.array([v for k, v in depths.items() if k % 2])
    even = np.array([v for k, v in depths.items() if not k % 2])
    if len(odd) and len(even):
        gap = abs(odd.mean() - even.mean()) / (sigma * np.sqrt(1 / len(odd) + 1 / len(even)))
        # Confirmed giants can differ slightly from detrending, so also need a sizable difference.
        checks.append(check('Alternate dips match', gap < 3 or abs(odd.mean() - even.mean()) < .2 * abs(d.mean()),
            f'Odd {odd.mean():.0f} ppm, even {even.mean():.0f} ppm ({gap:.1f} sigma apart). Unequal dips suggest two stars.'))
    else:
        checks.append(check('Alternate dips match', None, 'Only odd or only even dips were covered.'))
    other = events(x, y, period, epoch + period / 2, duration)
    if other:
        v = np.mean(list(other.values()))
        s = v / (sigma / np.sqrt(len(other)))
        checks.append(check('No second eclipse', s < 4 or v < .1 * d.mean() if len(d) else None,
            f'Halfway between dips the change is {v:.0f} ppm ({s:.1f} sigma). A second dip suggests two stars.'))
    if len(d) >= 3:
        share = d.max() / max(d.clip(0).sum(), 1e-9) * len(d)
        steady = np.mean(d > .3 * np.median(d))
        checks.append(check('Every dip contributes', steady >= .75 and share < 2.5,
            'One dip supplies most of the signal.' if share >= 2.5 else
            f'{int(np.sum(d > .3 * np.median(d)))} of {len(d)} dips have similar depth.'))
    radius = star['radius']
    size = None
    if radius and np.isfinite(radius) and len(d) and d.mean() > 0:
        size = float(radius * np.sqrt(d.mean() / 1e6) * R_SUN_IN_JUPITER)
        checks.append(check('Planet-sized', size < 2, f'About {size:.2f} times Jupiter\'s width if it orbits this star.'))
    else:
        checks.append(check('Planet-sized', None, 'The star\'s size is not listed.'))
    # Folded curve for the dashboard.
    points = []
    for a in np.linspace(-2, 2, 61):
        v = y[abs(phase / duration - a) < 1 / 30]
        if len(v):
            points.append([round(float(a * duration * 24), 3), round(float((np.median(v) - 1) * 1e6), 1)])
    return dict(period=period, epoch=epoch, duration=duration, depth=float(d.mean()) if len(d) else 0.,
                snr=float(snr), size=size, points=points, checks=checks)


def verdict(checks, known):
    if known:
        return 'Known planet'
    if any(c['passed'] is False for c in checks):
        return 'Set aside'
    if any(c['passed'] is None for c in checks):
        return 'Needs more data'
    return 'Worth a closer look'


def catalog(tic):
    text = citizen.cache(citizen.ROOT / f'tic{tic}.csv', KNOWN.format(tic)).read_text()
    if 'pl_orbper' not in text:
        raise ValueError('Catalog unavailable')
    return [r for r in csv.DictReader(io.StringIO(text)) if r['pl_orbper']]


def sectors(tic):
    """Two-minute SPOC light curves available for one star, newest catalog wins."""
    query = dict(service='Mast.Caom.Filtered', format='json', pagesize=200, page=1, params=dict(
        columns='obs_id,sequence_number,dataproduct_type',
        filters=[dict(paramName='target_name', values=[str(tic)]), dict(paramName='obs_collection', values=['TESS']),
                 dict(paramName='provenance_name', values=['SPOC']), dict(paramName='dataproduct_type', values=['timeseries'])]))
    r = requests.post(MAST, data={'request': json.dumps(query)}, timeout=(10, 65))
    r.raise_for_status()
    found = {int(v['sequence_number']): v['obs_id'] for v in r.json().get('data', [])
             if v['obs_id'].endswith('-s') and v['sequence_number'] is not None}
    return dict(sorted(found.items()))


def near(x, y, period, duration):
    """Best repeating dip within 1% of a period, scored by its median so one glitch cannot win."""
    step = duration / 4
    k = np.floor((x - x[0]) / step).astype(int)
    size = k[-1] + 1
    n = np.concatenate([[0], np.cumsum(np.bincount(k, minlength=size))])
    f = np.concatenate([[0], np.cumsum(np.bincount(k, weights=y, minlength=size))])
    def box(lo, hi):
        lo, hi = lo.clip(0, size), hi.clip(0, size)
        c = n[hi] - n[lo]
        return np.where(c >= 10, (f[hi] - f[lo]) / np.maximum(c, 1), np.nan)
    i = np.arange(size)
    # Two steps each side of the center for the dip, four to eight for its surroundings.
    depth = ((box(i - 8, i - 4) + box(i + 4, i + 8)) / 2 - box(i - 2, i + 2)) * 1e6
    best = (0., 0., period, 0)
    for p in np.linspace(.99, 1.01, 81) * period:
        starts = np.arange(int(p / step))
        orbits = np.arange(int(size * step / p) + 1)
        index = np.rint(starts[:, None] + orbits * p / step).astype(int)
        d = np.where(index < size, depth[index.clip(0, size - 1)], np.nan)
        count = np.isfinite(d).sum(1)
        ok = count >= 2
        if not ok.any():
            continue
        # The lower middle value: at least half of the dips must be this deep.
        d = np.sort(d[ok], axis=1)
        middle = d[np.arange(len(d)), (count[ok] - 1) // 2]
        score = middle * np.sqrt(count[ok])
        j = score.argmax()
        if score[j] > best[0]:
            best = float(score[j]), float(middle[j]), p, x[0] + starts[ok][j] * step
    return best[1], best[0] / noise(x, y, best[2], best[3], duration)


def repeat(row, star):
    """Look for the same dip in other sectors at the period already found."""
    names = {s: o for s, o in sectors(star['tic']).items() if s != star['sector']}
    seen = []
    for sector, name in list(names.items())[:SECTORS]:
        path = citizen.ROOT / (name + '_lc.fits')
        url = 'https://mast.stsci.edu/api/v0.1/Download/file?uri=mast:TESS/product/' + path.name
        citizen.cache(path, url)
        x, raw, _ = read(path)
        path.unlink()
        y = flatten(raw)
        depth, power = near(x, y, row['period'], row['duration'])
        seen.append((sector, power >= 7, depth))
    if not seen:
        return check('Repeats in another sector', None, 'No other two-minute sector is available.')
    hits = [s for s, ok, depth in seen if ok and .5 < depth / row['depth'] < 2]
    # A real dip should return every time. A split result needs more sectors.
    return check('Repeats in another sector', True if len(hits) == len(seen) else None if hits else False,
                 'Checked sector ' + ', '.join(str(s) for s, _, _ in seen) + '. ' +
                 ('Same dip found in ' + ', '.join(map(str, hits)) + '.' if hits else 'The dip did not return.'))


def examine(path, extra=True):
    x, raw, star = read(path)
    row = vet(x, raw, star)
    planets = [r['pl_name'] for r in catalog(star['tic']) if abs(row['period'] / float(r['pl_orbper']) - 1) < .01]
    if extra and not planets and verdict(row['checks'], []) != 'Set aside':
        row['checks'].append(repeat(row, star))
        # Several sectors can supply the dips that one sector lacked.
        if row['checks'][-1]['passed']:
            for c in row['checks']:
                if c['name'] == 'Seen at least three times':
                    c.update(passed=True, text=c['text'].replace(' More data is needed.', '') + ' Another sector adds more.')
    row.update(star, known=planets, verdict=verdict(row['checks'], planets),
               title=f"TIC {star['tic']} / Sector {star['sector']}")
    return row


def listing(tic, sector):
    s = f'{tic:016}'
    return f'https://archive.stsci.edu/missions/tess/tid/s{sector:04}/' + '/'.join(s[j:j + 4] for j in range(0, 16, 4)) + '/'


def targets(done, folder_limit=40):
    """Neighbors of the first survey's stars in the archive directories, then the next directories along."""
    for tic, sector in citizen.TARGETS:
        root = listing(tic, sector).rsplit('/', 3)[0] + '/'
        page = citizen.cache(citizen.ROOT / f'folders-{tic // 10**8}-{sector}.html', root).read_text()
        folders = sorted({int(v) for v in re.findall('href="([0-9]{4})/"', page)}, key=lambda v: abs(v - tic // 10000 % 10000))
        for folder in folders[:folder_limit]:
            base = tic // 10**8 * 10**8 + folder * 10000
            cache_path = citizen.ROOT / f'stars-{base // 10000}-{sector}.html'
            if not cache_path.exists():
                time.sleep(.4)
            page = citizen.cache(cache_path, root + f'{folder:04}/').read_text()
            for v in re.findall('href="([0-9]{4})/"', page):
                if (base + int(v), sector) not in done:
                    yield base + int(v), sector
            if folder_limit is not None:
                time.sleep(.3)


def batch(i):
    root = citizen.ROOT
    out = root / f'transits-{i}.json'
    if out.exists():
        return
    rows, failed = [], []
    if i == 0:
        jobs = [(p, None) for p in sorted(root.glob('tess*_lc.fits'))]
    else:
        done = {(r['tic'], r['sector']) for p in root.glob('transits-*.json') for r in json.loads(p.read_text())['rows']}
        picks = targets(done)
        from itertools import islice
        jobs = [(None, pick) for pick in islice(picks, STARS)]
    for path, pick in jobs:
        try:
            if pick:
                folder = listing(*pick)
                page = requests.get(folder, timeout=(10, 65))
                page.raise_for_status()
                name = re.findall(r'href="(tess[0-9-]+s[0-9-]+s_lc[.]fits)"', page.text)[0]
                path = citizen.cache(root / name, folder + name)
            row = examine(path)
            row['source'] = listing(row['tic'], row['sector'])
            rows.append(row)
            print(row['title'], row['verdict'], flush=True)
        except Exception as exc:
            failed.append(dict(target=str(pick or path.name), reason=type(exc).__name__))
            print(pick or path.name, repr(exc)[:200], file=sys.stderr, flush=True)
        finally:
            if pick and path:
                path.unlink(missing_ok=True)   # Keep results, not two megabytes per star.
                time.sleep(.5)
    if not rows:
        raise SystemExit('No light curves could be read')
    tmp = out.with_suffix('.tmp')
    tmp.write_text(json.dumps(dict(batch=i, created=time.time(), rows=rows, failed=failed), allow_nan=False))
    tmp.replace(out)


if __name__ == '__main__':
    citizen.ROOT = Path(sys.argv[1])
    batch(int(sys.argv[2]))
