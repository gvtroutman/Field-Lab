"""Selective decimal thermal solves with independent rational acceptance checks."""
from decimal import Context, Decimal, localcontext
from fractions import Fraction
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import sys

import adversarial
import execution_checks as verify
from cross_lab import digest

DIGITS = (18,34,68)
RETRY = {'score exceeds tolerance','intermediate exceeds tolerance','sign reversed','sign unresolved'}


def factor(a):
    """Symmetric LDL transpose factorization, without a square root."""
    n = len(a)
    lower = [[Decimal(0)]*n for _ in range(n)]
    diagonal = []
    for i in range(n):
        for j in range(i+1):
            value = a[i][j]-sum(lower[i][k]*diagonal[k]*lower[j][k] for k in range(j))
            if i==j:
                if value<=0:
                    raise ArithmeticError('Nonpositive decimal pivot.')
                diagonal.append(value)
                lower[i][i] = Decimal(1)
            else:
                lower[i][j] = value/diagonal[j]
    def solve(rhs):
        y = []
        for i,b in enumerate(rhs):
            y.append(b-sum(lower[i][j]*y[j] for j in range(i)))
        x = [Decimal(0)]*n
        for i in reversed(range(n)):
            x[i] = y[i]/diagonal[i]-sum(lower[j][i]*x[j] for j in range(i+1,n))
        return x
    return solve


def decimal_trace(case,digits):
    """Build and solve the layer equations using only decimal operations."""
    with localcontext(Context(prec=digits)):
        v = case['design']
        h = Decimal(case['setting'])
        events,above = [],[]
        for z in reversed(range(max(v))):
            cols = [j for j,height in enumerate(v) if height>z]
            n = len(cols)
            a = [[Decimal(0)]*n for _ in cols]
            for i,u in enumerate(cols):
                degree = int(u in above)
                for j,w in enumerate(cols):
                    if abs(w-u)==1:
                        degree += 1
                        a[i][j] = Decimal(-1)
                a[i][i] = (1+degree)+(3-degree)*h
            for j,w in enumerate(above):
                response = previous([Decimal(i==j) for i in range(len(above))])
                for u,value in zip(above,response,strict=True):
                    a[cols.index(u)][cols.index(w)] -= value
            events.append(dict(level=z,columns=cols,matrix=[[str(x) for x in row] for row in a]))
            previous,above = factor(a),cols
        temps = previous([Decimal(1)]*len(above))
        events.append(dict(bottom=list(map(str,temps))))
        margin = (sum(1-t for t in temps)-(len(above)+sum(v))*h)/(len(v)+sum(v))
        return dict(score=str(margin),events=events)


def assess(case,trace,tolerance):
    exact,_,checks = verify.thermal(case,trace['events'])
    actual = Fraction(trace['score'])
    error = verify.upper(abs(actual-exact))
    sign = (actual>0)-(actual<0)
    correct = sign==(exact>0)-(exact<0)
    relative = verify.upper(abs((actual-exact)/exact)) if exact else None
    passed = correct and (relative is None or relative<=1e-12) and max(error,checks['intermediateBound'])<=tolerance
    return dict(score=trace['score'],scoreBound=error,intermediateBound=checks['intermediateBound'],
                relativeBound=relative,signCorrect=correct,passed=passed)


def retry(case,initial,tolerance,remaining):
    """Do not turn trace defects or structural failures into precision retries."""
    record = dict(original=initial['status'],attempts=[])
    if initial['status']=='within tolerance':
        return dict(record,status='binary64',score=str(initial['score']))
    if initial['status'] not in RETRY:
        return dict(record,status='requires investigation')
    for digits in DIGITS:
        if len(record['attempts'])>=remaining:
            return dict(record,status='budget deferred')
        try:
            trace = decimal_trace(case,digits)
        except ArithmeticError as exc:
            record['attempts'].append(dict(digits=digits,passed=False,reason=str(exc)))
            continue
        result = assess(case,trace,tolerance)
        record['attempts'].append(dict(result,digits=digits,events=trace['events']))
        if result['passed']:
            return dict(record,status='verified decimal',score=result['score'])
    return dict(record,status='unresolved')


def solve_thermal(heights,conductance,tolerance=1e-9):
    """Return the verified score as text, or no score if precision is inadequate."""
    import math
    v = list(heights)
    if (not v or not all(type(x) is int and x>=0 for x in v) or not any(v)
            or not math.isfinite(conductance) or conductance<=0 or not math.isfinite(tolerance) or tolerance<=0):
        raise ValueError('Expected occupied integer columns and finite positive conductance and tolerance.')
    case = dict(size=len(v),design=v,setting=float(conductance))
    trace = verify.capture('thermal',case)
    initial = adversarial.measure('thermal',case,trace,tolerance)
    return retry(case,initial,tolerance,len(DIGITS))


def build(agenda):
    remaining = agenda['policy']['budget']-agenda['spent']-sum(
        agenda[k]['spent'] for k in ('validation','refinement','generalization','expansion','adversarial'))
    report,files = dict(spent=0,modules={}),{}
    for name,source in agenda['adversarial']['modules'].items():
        module = report['modules'][name] = dict(parent=digest(source),tolerance=source['tolerance'],
                    binary64=len(source['trials'])-len(source['findings']),cases=[])
        for i in source['findings']:
            trial = source['trials'][i]
            case,initial = trial['plan']['case'],trial['result']
            if name=='thermal' and name not in agenda['policy']['disabled']:
                row = retry(case,initial,source['tolerance'],remaining-report['spent'])
            else:
                row = dict(status='requires investigation',attempts=[],original=initial['status'])
            for attempt in row['attempts']:
                if 'events' in attempt:
                    path = f"precision/{name}_{i:03}_{attempt['digits']}.json"
                    data = dict(input=case,score=attempt['score'],events=attempt.pop('events'))
                    raw = json.dumps(data,sort_keys=True,separators=(',',':')).encode()
                    files[path] = raw
                    attempt.update(file=path,sha256=sha256(raw).hexdigest())
            report['spent'] += len(row['attempts'])
            row.update(index=i,trial=trial['id'],layout=case['layout'],setting=case['setting'],
                       binaryScore=initial.get('score'),binaryBound=initial.get('scoreBound'),
                       binaryIntermediate=initial.get('intermediateBound'))
            module['cases'].append(row)
    return report,files


def validate(agenda,read):
    report,files = build(agenda)
    verify.require(digest(report)==digest(agenda['precision']),'Changed precision decisions or error bounds.')
    for path,raw in files.items():
        verify.require(read(path)==raw,'Changed decimal trace '+path)


def panel(report):
    out = ['<h2>Adaptive precision</h2>',
           f"<p>{report['spent']} decimal solves. Original stress findings remain in the archive. "
           "A thermal retry must match the exact score sign and pass both absolute error checks. "
           "Nonzero decimal results also require relative error at most 1e-12. The bounds cover stored binary inputs only.</p>"]
    for name,m in report['modules'].items():
        rows = m['cases']
        passed = sum(r['status']=='verified decimal' for r in rows)
        out.append(f"<h3>{escape(name.title())}</h3><p>{m['binary64']} passed in binary64. "
                    + (f"{passed} of {len(rows)} findings resolved. {len(rows)-passed} outstanding.</p>" if rows else 'No retries needed.</p>'))
        for r in rows:
            label = f"Trial {r['index']} / {r['layout']} / {r['original']} / {r['status']}"
            out.append('<details><summary>'+escape(label)+'</summary><p>Setting '+str(r['setting'])+
                       ' &middot; binary64 score '+str(r['binaryScore'])+'</p>')
            for t in r['attempts']:
                out.append(f"<p><b>{t['digits']} digits</b> &middot; "+('Accepted' if t['passed'] else 'Rejected')+'</p>')
                if 'file' in t:
                    out.append(f"<p>Score <code>{escape(t['score'])}</code><br>Score error bound {t['scoreBound']:.5g} "
                               f"&middot; intermediate bound {t['intermediateBound']:.5g} &middot; "
                               f"relative bound {t['relativeBound'] if t['relativeBound'] is not None else 'not applicable'} &middot; "
                               f"sign {'correct' if t['signCorrect'] else 'incorrect'}<br>{escape(t['file'])}</p>")
                else:
                    out.append('<p>'+escape(t['reason'])+'</p>')
            out.append('</details>')
    return ''.join(out)


def page(report):
    return ('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            '<title>qwxrk lab | Adaptive precision</title><style>body{max-width:62rem;margin:3rem auto;padding:0 1rem;'
            'font:16px/1.55 system-ui;color:#193533;background:#f5f8f7;overflow-wrap:anywhere}'
            'details{background:white;padding:.7rem 1rem;margin:.4rem 0;border:1px solid #cfdfda;border-radius:8px}'
            'summary,h3{color:#086a5e}summary{cursor:pointer;font-weight:600}</style>qwxrk lab &middot; Phase 40'+panel(report))


if __name__=='__main__':
    def read(name):
        return json.loads(Path(name+'.json').read_bytes())
    a = read('director')
    commitments = read('challenges')
    for key in ('adversarial','precision'):
        verify.require(read(key)==a[key] and digest(a[key])==commitments[key+'SHA256'],'Changed '+key+' evidence.')
    load = lambda path:Path(path).read_bytes()
    adversarial.validate(a,load)
    validate(a,load)
    rows = [r for m in a['precision']['modules'].values() for r in m['cases']]
    passed = sum(r['status']=='verified decimal' for r in rows)
    print(len(rows),'findings replayed,',passed,'verified decimal corrections.')
    sys.exit(0 if a['precision']['modules'] and passed==len(rows) else 1)
