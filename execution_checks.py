"""Replay the Phase 35 Python solvers and independently check their execution traces."""
from fractions import Fraction as Q
from functools import lru_cache
from hashlib import sha256
from html import escape
from itertools import combinations
import json
import math
from pathlib import Path
import sys

from cross_lab import digest
import theory_expansion as solver

RULES = {'thermal':'layers','network':'components'}


def require(ok,message):
    if not ok:
        raise ValueError(message)


def upper(q):
    return math.nextafter(float(q),math.inf) if q else 0.


def inverse(a):
    """Exact elimination. Positive pivots of symmetric blocks certify positive definiteness."""
    n = len(a)
    require(all(a[i][j]==a[j][i] for i in range(n) for j in range(i)),'Asymmetric exact block.')
    rows = [row+[Q(i==j) for j in range(n)] for i,row in enumerate(a)]
    for i,row in enumerate(rows):
        pivot = row[i]
        require(pivot>0,'Nonpositive thermal pivot.')
        rows[i] = [x/pivot for x in row]
        for j,r in enumerate(rows):
            if i!=j and r[i]:
                rows[j] = [x-r[i]*y for x,y in zip(r,rows[i])]
    return [r[n:] for r in rows]


def thermal(case,events):
    v,h = case['design'],Q(case['setting'])
    require(len(v)==case['size'] and h>0 and len(events)==max(v)+1,'Thermal coverage mismatch.')
    worst = Q(0)
    above = []
    for depth,event in enumerate(events[:-1]):
        level = max(v)-depth-1
        cols = [j for j,height in enumerate(v) if height>level]
        require(event['columns']==cols and event['level']==level,'Incorrect active columns.')
        # Start with one base link and three exposed faces. Replace each shared face by a link.
        a = [[Q(0) for _ in cols] for _ in cols]
        for i,col in enumerate(cols):
            a[i][i] = 1+3*h
            if i and cols[i-1]+1==col:
                a[i][i] += 1-h
                a[i-1][i-1] += 1-h
                a[i-1][i] = a[i][i-1] = Q(-1)
        for i,u in enumerate(above):
            a[cols.index(u)][cols.index(u)] += 1-h
            for j,w in enumerate(above):
                a[cols.index(u)][cols.index(w)] -= inv[i][j]
        for row,actual in zip(a,event['matrix'],strict=True):
            for exact,x in zip(row,actual,strict=True):
                worst = max(worst,abs(exact-Q(x)))
        inv,above = inverse(a),cols
    temps = [sum(r) for r in inv]
    for exact,x in zip(temps,events[-1]['bottom'],strict=True):
        worst = max(worst,abs(exact-Q(x)))
    y = (len(temps)-sum(temps)+v.count(0)*h)/(len(v)+sum(v))-h
    return y,y,dict(layers=max(v),pivots=sum(v),intermediateBound=upper(worst))


# Enclose pi with Machin's identity and alternating-series remainders.
def atan_part(d):
    return sum(Q((-1)**k,(2*k+1)*d**(2*k+1)) for k in range(20))


PI = 16*atan_part(5)-4*atan_part(239)
PI_ERR = Q(16,41*5**41)+Q(4,41*239**41)
SCALE = 10**22


@lru_cache(maxsize=256)
def point(n,i,ratio):
    turn = Q(2*(i if i<=n//2 else i-n),n)
    angle = Q(round(PI*turn*SCALE),SCALE)
    # |angle| <= 4. Both degree-44 Taylor remainders are bounded by 4^45/45!.
    err = PI_ERR+Q(1,SCALE)+Q(4**45,math.factorial(45))
    x,y = Q(1),Q(0)
    term = Q(1)
    for k in range(1,45):
        term *= angle/k
        if k%2:
            y += (-1)**(k//2)*term
        else:
            x += (-1)**(k//2)*term
    return x,y*ratio,err*(1+abs(ratio))


@lru_cache(maxsize=256)
def length(n,u,v,ratio):
    x,y,e = point(n,u,ratio)
    a,b,f = point(n,v,ratio)
    # Reverse triangle inequality plus an integer square-root enclosure.
    lower = Q(math.isqrt(int(((x-a)**2+(y-b)**2)*SCALE**2)),SCALE)
    return lower-e-f,lower+Q(1,SCALE)+e+f


def outage(n,edges,cuts,event):
    given,labels,sizes,merges,final,gain = event
    require(given==list(cuts),'Outage enumeration mismatch.')
    # Walk clockwise from the first outage. Consecutive cuts create empty groups.
    groups = [set() for _ in cuts]
    slot = 0
    for step in range(1,n):
        site = (cuts[0]+step)%n
        if site in cuts:
            slot += 1
        else:
            groups[slot].add(site)
    def assignment():
        result = [-1]*n
        for i,g in enumerate(groups):
            for site in g:
                result[site] = i
        return result
    def pairs():
        return sum(math.comb(len(g),2) for g in groups)
    require(labels==assignment() and sizes==list(map(len,groups)),'Initial arc or size mismatch.')
    old = pairs()
    count = 0
    for index,(u,v) in enumerate(edges):
        if u in cuts or v in cuts:
            continue
        a = next(i for i,g in enumerate(groups) if u in g)
        b = next(i for i,g in enumerate(groups) if v in g)
        if a==b:
            continue
        require(count<len(merges) and merges[count]==[index,a,b,len(groups[a]),len(groups[b])],
                'Merge endpoints or cached populations disagree.')
        groups[a].update(groups[b])
        groups[b].clear()
        count += 1
    require(count==len(merges) and final==assignment() and gain==pairs()-old,'Final connectivity or pair gain mismatch.')
    return gain,count


def network(case,events):
    n,k,edges = case['size'],case['setting'],case['design']
    trials = math.comb(n,k)
    require(len(events)==trials+1,'Missing or repeated outage.')
    recovered = merges = 0
    for index,cuts in enumerate(combinations(range(n),k)):
        try:
            gain,count = outage(n,edges,cuts,events[index])
        except ValueError as exc:
            raise ValueError(f'Outage {cuts} / {exc}') from exc
        recovered += gain
        merges += count
    require(events[-1]['restored']==recovered,'Incorrect aggregate restored pairs.')
    lo = hi = Q(0)
    for u,v in edges:
        a,b = length(n,u,v,Q(case['ratio']))
        lo -= b/100
        hi -= a/100
    cost = Q(events[-1]['cost'])
    recovery = Q(recovered,trials*math.comb(n-k,2))
    return recovery+lo,recovery+hi,dict(outages=trials,merges=merges,pairs=recovered,
                                      intermediateBound=upper(max(abs(cost-lo),abs(cost-hi))))


def capture(name,c):
    events = []
    if name=='thermal':
        score = solver.thermal(c['design'],c['setting'],'layers',trace=events)
    else:
        score = solver.network(c['size'],c['design'],c['ratio'],c['setting'],'components',trace=events)
    return dict(score=score,events=events)


def check(name,c,trace,observed,tol):
    lo,hi,details = (thermal if name=='thermal' else network)(c,trace['events'])
    def bound(value):
        return upper(max(abs(Q(value)-lo),abs(Q(value)-hi)))
    details.update(scoreBound=bound(trace['score']),predictionBound=bound(c['prediction']),
                   simulationBound=bound(observed))
    require(round(trace['score'],12)==c['prediction'],'Executed score differs from locked prediction.')
    for k in ('intermediateBound','scoreBound','predictionBound','simulationBound'):
        require(details[k]<=tol,f'{k} exceeds tolerance ({details[k]:.4g}).')
    return details


def build(agenda,read=None):
    report,files = dict(modules={}),{}
    for exp in agenda['expansion']['experiments']:
        p = exp['plan']
        name = p['module']
        require(digest(p)==exp['id'] and name not in report['modules'],'Changed or duplicate expansion.')
        proof = agenda['proofCompletion']['modules'].get(name,{})
        module = report['modules'][name] = dict(parent=exp['id'],proof=digest(proof),cases=[],
                    status='ineligible',tolerance=p['tolerance'])
        if (name not in RULES or p['selected']!=RULES[name] or proof.get('status')!='checked'
                or exp['result']['verdict']!='Supported on sampled simulations'):
            continue
        module['theorems'] = sorted(proof['claims'])
        for i,(c,r) in enumerate(zip(p['cases'],exp['result']['rows'],strict=True)):
            path = f'traces/{name}_{i:02}.json'
            row = dict(index=i,size=c['size'],setting=c['setting'],file=path,input=digest(c))
            if read is None:
                try:
                    trace = capture(name,c)
                    raw = json.dumps(trace,separators=(',',':'),allow_nan=False).encode()
                except (ArithmeticError,ValueError) as exc:
                    trace = dict(failure=str(exc))
                    raw = json.dumps(trace).encode()
                files[path] = raw
            else:
                raw = read(path)
                trace = json.loads(raw)
            row['sha256'] = sha256(raw).hexdigest()
            try:
                if 'failure' in trace:
                    raise ValueError(trace['failure'])
                row.update(check(name,c,trace,r['observed'],p['tolerance']))
                row['status'] = 'checked'
            except (ArithmeticError,ValueError,KeyError,IndexError,TypeError,StopIteration) as exc:
                row.update(status='discrepancy',reason=str(exc))
            module['cases'].append(row)
        module['status'] = ('checked' if module['cases'] and all(r['status']=='checked' for r in module['cases'])
                            else 'discrepancy')
    return report,files


def validate(agenda,read):
    report,_ = build(agenda,read)
    require(digest(report)==digest(agenda['executionChecks']),'Changed execution evidence or trace.')
    for name,m in report['modules'].items():
        require(m['status']!='discrepancy',name+' execution discrepancy.')


def panel(report):
    out = ['<h2>Verified scientific computing</h2>',
           '<p>Checks cover the executed expansion cases only. Bounds use the stored binary inputs. '
           'They exclude model and measurement uncertainty and do not prove all Python executions correct.</p>']
    for name,m in report['modules'].items():
        out.append('<h3>'+escape(name.title()+' / '+m['status'])+'</h3>')
        if m['status']=='ineligible':
            out.append('<p>Requires a supported expansion with checked parent theorems.</p>')
            continue
        passed = [r for r in m['cases'] if r['status']=='checked']
        if name=='thermal':
            description = f"{sum(r['pivots'] for r in passed)} positive rational pivots across {sum(r['layers'] for r in passed)} layer matrices."
        else:
            description = f"{sum(r['outages'] for r in passed):,} outage sets and {sum(r['merges'] for r in passed):,} component merges."
        out.append(f"<p>{len(passed)} of {len(m['cases'])} cases checked. {description} Absolute tolerance {m['tolerance']}.</p>")
        for r in m['cases']:
            if r['status']!='checked':
                out.append('<p><b>'+escape(r['file'])+'</b> &middot; '+escape(r['reason'])+'</p>')
        if passed:
            out.append(f"<p>Largest solver error bound {max(r['scoreBound'] for r in passed):.4g} before report rounding.</p>")
        out.append('<details><summary>Trace files and absolute error bounds</summary><p>'+escape(', '.join(m['theorems']))+
                   '</p><table><tr><th>ZIP entry</th><th>Size</th><th>h or outages</th><th>Intermediate</th>'
                   '<th>Solver</th><th>Forecast</th><th>Simulation</th></tr>')
        for r in passed:
            out.append('<tr><td>'+escape(r['file'])+f"</td><td>{r['size']}</td><td>{r['setting']}</td>"+
                       ''.join(f'<td>{r[k]:.4g}</td>' for k in ('intermediateBound','scoreBound','predictionBound','simulationBound'))+'</tr>')
        out.append('</table></details>')
    return ''.join(out)


def page(report):
    return ('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            '<title>qwxrk lab | Execution checks</title><style>body{max-width:64rem;margin:3rem auto;padding:0 1rem;'
            'font:16px/1.55 system-ui;color:#193533;background:#f5f8f7;overflow-wrap:anywhere}'
            'details{background:white;padding:1rem;overflow:auto}summary,h3{color:#086a5e}summary{cursor:pointer}'
            'td,th{padding:.5rem;text-align:left;border-bottom:1px solid #ccc}th{background:#deeee9}'
            '</style>qwxrk lab &middot; Phase 38'+panel(report))


def replay(folder):
    def read(name):
        return json.loads((folder/(name+'.json')).read_bytes())
    agenda = read('director')
    commitments = read('challenges')
    for key,file,commitment in [('expansion','expansion','expansionSHA256'),
                                ('proofCompletion','proof_completion','proofCompletionSHA256'),
                                ('executionChecks','execution_checks','executionChecksSHA256')]:
        require(digest(agenda[key])==commitments[commitment] and agenda[key]==read(file),'Changed '+file)
    solver.validate(agenda)
    validate(agenda,lambda path:(folder/path).read_bytes())
    fresh,_ = build(agenda)
    for name,m in fresh['modules'].items():
        print(name,m['status'],len(m['cases']),'cases')
    return bool(fresh['modules']) and all(m['status']=='checked' for m in fresh['modules'].values())


if __name__=='__main__':
    sys.exit(0 if replay(Path(__file__).resolve().parent) else 1)
