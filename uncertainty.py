"""Finite uncertainty propagation for the frozen R1 paired thermal comparison."""
from fractions import Fraction as Q
from html import escape
from itertools import product
import json
import math
from pathlib import Path
import sys

from cross_lab import digest

DEFAULTS = dict(materialPct=10,environmentPct=20,heightMm=0.2,netPowerPct=1,riseC=0.1)
LIMITS = dict(materialPct=100,environmentPct=100,heightMm=4,netPowerPct=100,riseC=10)
LEVELS = ((-1,1),(0,2),(1,1))
GROUPS = ('Material','Environment','Fin height','Measurement')
COST = 3*3**3


def settings(folder):
    path = folder/'uncertainty.json'
    return parameters(json.loads(path.read_bytes()) if path.is_file() else {})


def parameters(values):
    if not isinstance(values,dict) or set(values)-set(DEFAULTS):
        raise ValueError('Unknown uncertainty parameter.')
    cfg = {**DEFAULTS,**values}
    for k,x in cfg.items():
        if type(x) not in (int,float) or not 0<=x<LIMITS[k]:
            raise ValueError(f'{k} requires a nonnegative number below {LIMITS[k]}.')
    return cfg


def levels(keys):
    for group in product(LEVELS,repeat=keys):
        yield tuple(v for v,w in group),math.prod(w for v,w in group)


def ratio(h,k,z):
    # Six bare faces plus six isolated rectangular ribs. Keep R1 nominal volume.
    area = 1+2*z
    return (1+area/(1+h*area*z/k))/3


def measurement(cfg):
    # Relative errors on paired net power and temperature rise. Common factors cancel.
    power = Q(str(cfg['netPowerPct']))/100
    rise = Q(str(cfg['riseC']))/10
    for (pf,pb,tf,tb),weight in levels(4):
        yield (1+pf*power)*(1+tb*rise)/((1+pb*power)*(1+tf*rise)),weight


def summary(values):
    ordered = sorted(values)
    total = sum(w for _,w in ordered)
    def percentile(n):
        cum = 0
        for x,w in ordered:
            cum += w
            if cum*40>=n*total:
                return float(x)
    return dict(mean=math.fsum(float(x)*w for x,w in ordered)/total,
                interval=[percentile(1),percentile(39)],minimum=float(ordered[0][0]),
                maximum=float(ordered[-1][0]),positive=sum(w for x,w in ordered if x>0)/total,
                tie=sum(w for x,w in ordered if not x)/total)


def sensitivity(nodes):
    """First-order variance shares under the independent scenario weights."""
    total = sum(w for _,_,w in nodes)
    mean = math.fsum(x*w for _,x,w in nodes)/total
    var = math.fsum((x-mean)**2*w for _,x,w in nodes)/total
    if var==0:
        return {k:0. for k in (*GROUPS,'Interactions')}
    shares = {}
    for j,key in enumerate(GROUPS):
        cells = {}
        for indices,x,w in nodes:
            cells.setdefault(indices[j],[]).append(((x-mean)*w,w))
        shares[key] = math.fsum(math.fsum(x for x,w in group)**2/sum(w for x,w in group)
                                 for group in cells.values())/(total*var)
    shares['Interactions'] = max(0.,1-math.fsum(shares.values()))
    return shares


def scenario(label,h,cfg):
    errors = list(measurement(cfg))
    model,observed,nodes,grid = [],[],[],[]
    disagreements = 0
    for (i,j,l),weight in levels(3):
        k = 1+i*Q(str(cfg['materialPct']))/100
        surface = h*(1+j*Q(str(cfg['environmentPct']))/100)
        z = 1+l*Q(str(cfg['heightMm']))/4
        r = ratio(surface,k,z)
        gain = 100*(r-1)
        model.append((gain,weight))
        grid.append(dict(levels=[i,j,l],weight=weight,gainPct=float(gain)))
        for index,(factor,mass) in enumerate(errors):
            reading = 100*(r*factor-1)
            w = weight*mass
            observed.append((reading,w))
            nodes.append(((i,j,l,index),float(reading),w))
            if (reading>0)!=(gain>0):
                disagreements += w
    return dict(label=label,h=str(h),nominal=float(100*(ratio(h,1,1)-1)),model=summary(model),
                observable=summary(observed),decisionChange=disagreements/4**7,
                shares=sensitivity(nodes),grid=grid,combinations=len(nodes))


def analyze(design,cfg):
    flat,finned = (design['parts'][k] for k in ('flat','finned'))
    v = finned['heights']
    if (design['build']!='qwxrk-thermal-r1' or flat['heights']!=[0]*12 or len(v)!=12
            or v.count(1)!=6 or v.count(0)!=6 or any(a*b for a,b in zip(v,v[1:]))
            or flat['volume_mm3']!=9216 or finned['volume_mm3']!=13824
            or flat['scores']!=[.08,.04] or len(finned['scores'])!=2):
        raise ValueError('Unsupported thermal design or nominal settings.')
    conditions = []
    for label,x,y in zip(('R1 nominal','R1 half conductance'),flat['scores'],finned['scores'],strict=True):
        h = Q(str(x))
        if not math.isclose(float(ratio(h,1,1)),y/x,rel_tol=1e-12):
            raise ValueError('R1 control prediction mismatch.')
        conditions.append(scenario(label,h,cfg))
    conditions.append(scenario('Break-even stress test',Q(1,6),cfg))
    return conditions


def build(agenda,design,cfg):
    cfg = parameters(cfg)
    source = agenda['precision']['modules'].get('thermal')
    left = agenda['policy']['budget']-agenda['spent']-sum(
        agenda[k]['spent'] for k in ('validation','refinement','generalization','expansion','adversarial','precision'))
    plan = dict(design=digest(design),parent=digest(source),assumptions=cfg,levels=list(map(list,LEVELS)),
                cost=COST,scope='R1 planning scenarios only. No measured input distributions.')
    report = dict(plan=plan,id=digest(plan),spent=0,conditions=[])
    if 'thermal' in agenda['policy']['disabled'] or not source or not source['binary64']:
        report['status'] = 'Thermal verification inactive'
    elif any(r['status']!='verified decimal' for r in source['cases']):
        report['status'] = 'Outstanding numerical findings'
    elif left<COST:
        report['status'] = 'Insufficient director budget'
    else:
        report.update(status='Planning scenarios',spent=COST,conditions=analyze(design,cfg))
    return report


def validate(agenda,read):
    report = agenda['uncertainty']
    design = json.loads(read('thermal_lab/design.json'))
    fresh = build(agenda,design,report['plan']['assumptions'])
    if digest(fresh)!=digest(report):
        raise ValueError('Changed uncertainty inputs or results.')


def panel(report):
    cfg = report['plan']['assumptions']
    out = ['<h2>Thermal uncertainty</h2><p><b>'+escape(report['status'])+'</b> &middot; '+
           escape(report['plan']['scope'])+'</p>']
    if not report['conditions']:
        return ''.join(out)
    out.append('<p>Paired gain in heat transfer per nominal volume versus the flat plate. Each range covers the '
               'central 95% of the assumed discrete distribution. It is not a confidence interval or a measured success rate.</p>')
    out.append(f"<p>Assumed excursions &middot; material conductivity &plusmn;{cfg['materialPct']}%, surface conductance "
               f"&plusmn;{cfg['environmentPct']}%, fin height &plusmn;{cfg['heightMm']} mm, net power "
               f"&plusmn;{cfg['netPowerPct']}%, temperature rise &plusmn;{cfg['riseC']} &deg;C at 10 &deg;C.</p>")
    def interval(s):
        lo,hi = s['interval']
        return f'{lo:+.2f}% to {hi:+.2f}%'
    out.append('<table><tr><th>Condition</th><th>Nominal gain</th><th>Model range</th><th>With measurement error</th>'
               '<th>Positive reading weight</th></tr>')
    for c in report['conditions']:
        out.append(f"<tr><td>{escape(c['label'])}</td><td>{c['nominal']:+.2f}%</td><td>{interval(c['model'])}</td>"
                   f"<td>{interval(c['observable'])}</td><td>{c['observable']['positive']:.2%}</td></tr>")
    out.append('</table><p>Each input takes low, center and high values with weights 25%, 50% and 25%. '
               'Power and rise errors vary independently for each part. The break-even setting is a diagnostic scenario.</p>')
    for c in report['conditions']:
        m = c['observable']
        out.append(f"<details><summary>{escape(c['label'])} / h = {c['h']} / {c['combinations']:,} combinations</summary>"
                   f"<p>Full reading range {m['minimum']:+.2f}% to {m['maximum']:+.2f}%. Measurement error changes the "
                   f"positive versus nonpositive classification in {c['decisionChange']:.2%} of the weighted scenarios.</p>"
                   "<p>Share of reading variance from each factor under these assumptions</p><ul>")
        for key,share in sorted(c['shares'].items(),key=lambda item:-item[1]):
            out.append(f'<li>{escape(key)} &middot; {share:.2%}</li>')
        out.append('</ul></details>')
    return ''.join(out)


def page(report):
    return ('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            '<title>qwxrk lab | Thermal uncertainty</title><style>body{max-width:66rem;margin:3rem auto;padding:0 1rem;'
            'font:16px/1.55 system-ui;color:#193533;background:#f5f8f7;overflow-wrap:anywhere}'
            'details{background:white;padding:1rem;margin:.6rem 0;border:1px solid #cfdfda;border-radius:8px}'
            'summary{color:#086a5e;cursor:pointer;font-weight:600}table{width:100%;background:white;border-collapse:collapse}'
            'td,th{text-align:left;padding:.65rem;border-bottom:1px solid #ccc}th{background:#deeee9}'
            '@media(max-width:640px){table{font-size:.8rem}td,th{padding:.2rem}}'
            '</style>qwxrk lab &middot; Phase 41'+panel(report))


if __name__=='__main__':
    def read(name):
        return json.loads(Path(name+'.json').read_bytes())
    a = read('director')
    commitments = read('challenges')
    if any(read(k)!=a[k] or digest(a[k])!=commitments[k+'SHA256'] for k in ('precision','uncertainty')):
        raise ValueError('Changed uncertainty evidence.')
    validate(a,lambda path:Path(path).read_bytes())
    for c in a['uncertainty']['conditions']:
        print(c['label'],c['combinations'],'weighted scenarios reproduced.')
    sys.exit(0 if a['uncertainty']['conditions'] else 1)
