"""Prospective R1 design comparison from the archived Phase 41 scenario grid."""
import csv
from fractions import Fraction as Q
from html import escape
import io
import json
import math
from pathlib import Path
import sys

from cross_lab import digest
from uncertainty import levels, measurement, parameters

PAIRS = (6,8,10,12,18,24)
SCALES = (1.,.5,.25)
COST = 3*len(PAIRS)*len(SCALES)
PRIOR = list(levels(2))


def settings(folder):
    path = folder/'experimental_design.json'
    data = json.loads(path.read_bytes()) if path.is_file() else {}
    if not isinstance(data,dict) or set(data)-{'targetRMSE'}:
        raise ValueError('Expected only targetRMSE in experimental_design.json.')
    return target(data.get('targetRMSE',1.))


def target(x):
    if type(x) not in (int,float) or not math.isfinite(x) or x<=0:
        raise ValueError('The planning target must be positive in percentage points.')
    return x


def moments(condition):
    """Mean and within-pair variation conditional on material and surface setting."""
    grid = {tuple(row['levels']):Q(str(row['gainPct'])) for row in condition['grid']}
    if len(grid)!=27 or len(condition['grid'])!=27:
        raise ValueError('Incomplete R1 uncertainty grid.')
    means = {}
    within = Q(0)
    for key,w in PRIOR:
        cells = [(grid[key+z],mass) for z,mass in levels(1)]
        mu = sum(x*m for x,m in cells)/4
        means[key] = mu
        within += w*sum(m*(x-mu)**2 for x,m in cells)/64
    avg = sum(means[k]*w for k,w in PRIOR)/16
    return dict(mean=avg,within=within,centered={k:x-avg for k,x in means.items()},
                between=sum((means[k]-avg)**2*w for k,w in PRIOR)/16)


def covariance(a,b,transfer):
    if transfer:
        return sum(w*a[k]*b[k] for k,w in PRIOR)/16
    # Different operating conditions may share only the material lot.
    return sum(w*sum(m*a[i+j] for j,m in levels(1))*sum(m*b[i+j] for j,m in levels(1))
               for i,w in levels(1))/64


def meter(cfg,scale):
    limits = {k:cfg[k]*scale for k in ('netPowerPct','riseC')}
    factors = list(measurement(limits))
    mu = sum(x*w for x,w in factors)/256
    var = sum(w*(x-mu)**2 for x,w in factors)/256
    return limits,mu,var


def estimate(prior,condition,cov,mu,var,n,shared):
    """Minimum mean square error among affine predictors of nominal mean gain."""
    # E[Y|theta] = mu*(100 + gain(theta)) - 100.
    signal = mu**2*condition['between']
    height = (mu**2+var)*condition['within']/n
    noise = var*((100+condition['mean'])**2+condition['between'])/(1 if shared else n)
    spread = signal+height+noise
    slope = mu*cov/spread if spread else Q(0)
    mse = prior['between']-slope*mu*cov
    if mse<0:
        raise ValueError('Invalid planning covariance.')
    return dict(rmse=math.sqrt(mse),slope=float(slope),
                intercept=float(prior['mean']-slope*(mu*(100+condition['mean'])-100)),
                varianceReduction=float(1-mse/prior['between']) if prior['between'] else 0.)


def rank(conditions,cfg,goal):
    if len(conditions)!=3 or [Q(c['h']) for c in conditions]!=[Q(2,25),Q(1,25),Q(1,6)]:
        raise ValueError('Expected the three archived R1 conditions.')
    samples = [moments(c) for c in conditions]
    prior = samples[0]
    candidates = []
    for scale in SCALES:
        limits,mu,var = meter(cfg,scale)
        for index,(c,s) in enumerate(zip(conditions,samples)):
            same = covariance(prior['centered'],s['centered'],True)
            separate = covariance(prior['centered'],s['centered'],index==0)
            for n in PAIRS:
                scenarios = {}
                for label,cov in [('shared',same),('separate',separate)]:
                    for persistent in (False,True):
                        key = label+('Persistent' if persistent else 'Independent')
                        scenarios[key] = estimate(prior,s,cov,mu,var,n,persistent)
                worst = max(x['rmse'] for x in scenarios.values())
                candidates.append(dict(condition=c['label'],h=c['h'],pairs=n,scale=scale,limits=limits,
                                       scenarios=scenarios,worst=worst,meets=worst<=goal))
    # Prioritize fewer pairs, then less stringent metrology, then smaller worst-case error.
    candidates.sort(key=lambda d:(not d['meets'],0 if d['meets'] else d['worst'],d['pairs'],-d['scale'],d['worst']))
    return math.sqrt(prior['between']),candidates


def schedule(key,n):
    # A deterministic balanced draft, never a station registration.
    sequence = sorted(range(1,n+1),key=lambda i:digest([key,i]))
    return [dict(pair=i,first='flat' if i in sequence[:n//2] else 'finned') for i in range(1,n+1)]


def build(agenda,goal):
    source = agenda['uncertainty']
    plan = dict(parent=digest(source),targetRMSE=target(goal),pairs=list(PAIRS),scales=list(SCALES),
                objective='Predict the nominal R1 mean gain over fin height variation.',
                assumptions=parameters(source['plan']['assumptions']),cost=COST)
    report = dict(plan=plan,id=digest(plan),spent=0,candidates=[],schedule=[],selected=None)
    remaining = agenda['policy']['budget']-agenda['spent']-sum(
        agenda[k]['spent'] for k in ('validation','refinement','generalization','expansion',
                                    'adversarial','precision','uncertainty'))
    if 'thermal' in agenda['policy']['disabled'] or source['status']!='Planning scenarios':
        report['status'] = 'Thermal uncertainty analysis unavailable'
    elif remaining<COST:
        report['status'] = 'Insufficient remaining budget'
    else:
        prior,rows = rank(source['conditions'],plan['assumptions'],goal)
        report.update(spent=COST,candidates=rows,priorRMSE=prior)
        if prior<=goal:
            report['status'] = 'Prior already meets the planning target'
        elif not rows[0]['meets']:
            report['status'] = 'No tested design meets the target'
        else:
            best = rows[0]
            report.update(status='Draft follow-up / equipment pending',selected=best,
                          schedule=schedule(report['id'],best['pairs']))
    return report


def worksheet(report):
    stream = io.StringIO()
    writer = csv.writer(stream,lineterminator='\n')
    writer.writerow(['draft_id','pair','order','part','minute','specimen','base_C','ambient_C','power_W','loss_W','notes'])
    for row in report['schedule']:
        parts = ['flat','finned'] if row['first']=='flat' else ['finned','flat']
        for order,part in enumerate(parts,1):
            for minute in range(5):
                writer.writerow([report['id'],row['pair'],order,part,minute,'','','','','',''])
    return stream.getvalue()


def validate(agenda,read):
    report = agenda['experimentalDesign']
    fresh = build(agenda,report['plan']['targetRMSE'])
    if digest(fresh)!=digest(report):
        raise ValueError('Changed design ranking, precision requirements or schedule.')
    if report['selected'] and read('draft_followup.csv')!=worksheet(report).encode():
        raise ValueError('Changed draft follow-up worksheet.')


def panel(report):
    goal = report['plan']['targetRMSE']
    out = ['<h2>Thermal experiment priorities</h2><p><b>'+escape(report['status'])+'</b></p>',
           '<p>Plan a separate R1 follow-up. The registered six-pair pilot stays unchanged. '
           'All error estimates use assumed distributions. No equipment settings have been calibrated.</p>']
    if not report['candidates']:
        return ''.join(out)
    out.append(f"<p>Target &middot; predict the nominal mean gain within {goal:g} percentage points of root mean square error "
               f"(RMSE). Prior RMSE {report['priorRMSE']:.3f} points. Compared {report['spent']} designs.</p>")
    best = report['selected']
    if best:
        out.append(f"<h3>{escape(best['condition'])} / {best['pairs']} independent pairs</h3>"
                   f"<p>Plan for net power errors within &plusmn;{best['limits']['netPowerPct']:g}% and rise errors within "
                   f"&plusmn;{best['limits']['riseC']:g} &deg;C at a 10 &deg;C rise. Largest modeled RMSE across "
                   f"four scenarios &middot; {best['worst']:.3f} points.</p>"
                   '<p>First verify fixture losses, paired sensor accuracy and the mapping to model conductance. '
                   'Register a separate follow-up before collecting observations. The ZIP contains a blank draft_followup.csv.</p>')
    out.append('<p>Each design allows independent or persistent measurement error and shared or separate environmental '
               'variation across settings. Lower RMSE is better. Among designs meeting the target, fewer pairs come first, '
               'then looser accuracy requirements. These are scenario-specific planning estimates.</p>')
    out.append('<details open><summary>Operating conditions and baseline comparison</summary>')
    def table(rows):
        out.append('<table><tr><th>Setting</th><th>Pairs</th><th>Power (&plusmn;%)</th><th>Rise (&plusmn;&deg;C)</th>'
                   '<th>Worst RMSE</th><th>Meets target</th></tr>')
        for d in rows:
            out.append(f"<tr><td>{escape(d['condition'])} / h = {d['h']}</td><td>{d['pairs']}</td>"
                       f"<td>{d['limits']['netPowerPct']:g}</td><td>{d['limits']['riseC']:g}</td>"
                       f"<td>{d['worst']:.3f}</td><td>"+('Yes' if d['meets'] else 'No')+'</td></tr>')
        out.append('</table>')
    table([c for c in report['candidates'] if c['scale']==1 and c['pairs']==6])
    out.append('</details><details><summary>All candidate designs in priority order</summary>')
    table(report['candidates'])
    out.append('</details>')
    if best:
        out.append('<details><summary>Draft specimen order</summary><p>Five one-minute averages for each part. '
                   'Each independent pair uses two fresh specimens.</p><ol>')
        for row in report['schedule']:
            out.append('<li>'+('Flat then finned' if row['first']=='flat' else 'Finned then flat')+'</li>')
        out.append('</ol></details>')
    return ''.join(out)


def page(report):
    return ('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            '<title>qwxrk lab | Experimental design</title><style>body{max-width:66rem;margin:3rem auto;padding:0 1rem;'
            'font:16px/1.55 system-ui;color:#193533;background:#f5f8f7;overflow-wrap:anywhere}'
            'details{background:white;padding:1rem;margin:.6rem 0;overflow:auto;border:1px solid #cfdfda;border-radius:10px}'
            'summary,h3{color:#086a5e}summary{cursor:pointer;font-weight:600}table{margin-top:1rem;width:100%;border-collapse:collapse}'
            'td,th{text-align:left;padding:.65rem;border-bottom:1px solid #ccc}th{background:#deeee9}'
            '</style>qwxrk lab &middot; Phase 42'+panel(report))


if __name__=='__main__':
    import uncertainty
    def read(name):
        return json.loads(Path(name+'.json').read_bytes())
    a = read('director')
    commitments = read('challenges')
    for key,file in (('uncertainty','uncertainty'),('experimentalDesign','experimental_design')):
        if read(file)!=a[key] or digest(a[key])!=commitments[key+'SHA256']:
            raise ValueError('Changed experimental design evidence.')
    load = lambda path:Path(path).read_bytes()
    uncertainty.validate(a,load)
    validate(a,load)
    report = a['experimentalDesign']
    print(report['status'],len(report['candidates']),'designs reproduced.')
    sys.exit(0 if report['candidates'] else 1)
