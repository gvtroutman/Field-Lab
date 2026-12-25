"""Standalone, printable HTML. External titles and data are escaped."""
from html import escape
from urllib.parse import quote

NAMES={'wise':'Backyard Worlds','tess':'Planet Hunters TESS','red':'Roman red sources',
       'roman':'Roman Galaxy Zoo','galaxy':'Galaxy Zoo'}


def fmt(x):
    if isinstance(x,list):return ', '.join(map(fmt,x))
    return f'{x:.5g}'


def interval(ci):
    return 'Too few blocks' if ci is None else ' to '.join(map(fmt,ci))


def plot(rows):
    values=[0]+[v for _,r in rows for v in [r['delta'],*(r['interval'] or [])]]
    low,high=min(values),max(values)
    def x(v):return 180+415*(v-low)/max(1e-14,high-low)
    height=45*len(rows)+24
    svg=f'<svg viewBox="0 0 720 {height}" role="img" aria-label="Mean differences with 95 percent bootstrap intervals"><path stroke="#798c93" stroke-dasharray="4 4" d="M{x(0)} 4v{height-23}"/><text x="{x(0)}" y="{height-3}" text-anchor="middle">0</text>'
    for i,(label,r) in enumerate(rows):
        y=24+45*i
        svg+=f'<text x="0" y="{y+5}">{escape(label)}</text><text x="618" y="{y+5}">{fmt(r["delta"])}</text>'
        if r['interval']:
            a,b=r['interval']
            svg+=f'<line x1="{x(a)}" x2="{x(b)}" y1="{y}" y2="{y}" stroke="#208877" stroke-width="4"/>'
        svg+=f'<circle cx="{x(r["delta"])}" cy="{y}" r="6" fill="#143e52"/>'
    return svg+'</svg>'


def study_html(name,s):
    label=NAMES.get(name,name.title())
    h=s['hypothesis']
    parts=[f'<article id="{name}"><h2>{label}</h2>']
    if h:
        parts.append('<h3>'+escape(h['question'])+'</h3>')
        data=[(title,h[key]) for title,key in [('Selection','train'),('Held out','test'),('Fresh simulation','fresh')] if h.get(key)]
        parts.append(plot(data))
        parts.append('<table><tr><th>Sample</th><th>Above</th><th>At or below</th><th>Difference · 95% interval</th></tr>')
        for title,v in data:
            n,m=v['counts']
            parts.append(f'<tr><td>{title}</td><td>{fmt(v["high"])} (n={n})</td><td>{fmt(v["low"])} (n={m})</td><td>{interval(v["interval"])}</td></tr>')
        parts.append('</table><p>Held-out comparison · <b>'+h['verdict']+'</b>')
        if 'freshVerdict' in h:parts.append(' &nbsp; Fresh simulation · <b>'+h['freshVerdict']+'</b>')
        parts.append('</p>')
    else:parts.append('<p>Insufficient variation or sample size to propose a comparison.</p>')
    checks=s['checks']
    method=next((c for c in checks if 'method' in c),{})
    parts.append('<h3>Replication</h3><p>'+escape(method.get('method','Calculation unavailable'))+
                 ' · absolute tolerance '+fmt(method.get('tolerance',0))+'</p>')
    parts.append('<table><tr><th>Case</th><th>Original</th><th>Second calculation</th><th>Check</th></tr>')
    for label,r in zip(s['ids'],checks):
        if 'error' not in r:
            parts.append('<tr><td>'+escape(label)+'</td><td colspan="3">'+escape(r['reason'])+'</td></tr>')
            continue
        status='Agrees' if r['agrees'] else 'Review'
        parts.append(f'<tr><td>{escape(label)}</td><td>{fmt(r["expected"])}</td><td>{fmt(r["computed"])}</td><td>{status}</td></tr>')
    parts.append('</table><h3>Literature and follow-up</h3><p>'+escape(s['note'])+'</p>')
    refs=s['refs']
    parts.append('<p>'+escape(refs.get('comparison',''))+'</p>')
    parts.append('<small>Crossref · '+escape(refs['query'])+' · '+escape(refs.get('retrieved','Unavailable')[:10])+'</small><ul>')
    for p in refs['papers']:
        url='https://doi.org/'+quote(p['doi'],safe='/')
        words=', '.join(p['featureTerms'] or p['shared'] or p['overlap'])
        parts.append(f'<li><a href="{url}">{escape(p["title"])}</a> ({p["year"] or "undated"}) · '+escape(words)+(' · title and abstract' if p['abstract'] else ' · title only')+'</li>')
    return ''.join(parts)+'</ul></article>'


def html_report(summary):
    t=summary['transfer']
    nav=' '.join(f'<a href="#{k}">{NAMES.get(k,k.title())}</a>' for k in summary['studies'])
    return f"""<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Field Lab · Research report</title><style>
body{{margin:36px auto;padding:0 4%;max-width:880px;color:#193648;font:16px/1.55 system-ui}}
article,section{{border-top:2px solid #287665;margin:28px 0;padding:10px 0}}h1,h2{{letter-spacing:-.04em}}h3{{font-size:17px}}svg{{width:100%;max-width:720px;font-size:15px}}table{{width:100%;font-size:14px;border-collapse:collapse;font-variant-numeric:tabular-nums}}td,th{{border-bottom:1px solid #cddfdc;text-align:left;padding:6px;overflow-wrap:anywhere}}a,b{{color:#116a60}}nav a{{margin-right:14px;display:inline-block}}small{{color:#516b77}}li{{margin:6px 0}}@media print{{article{{break-before:page}}tr,svg{{break-inside:avoid}}nav{{display:none}}}}
</style><small>FIELD LAB &nbsp; / &nbsp; {summary['created']}</small><h1>Research report</h1><nav>{nav}</nav>
<section><h2>Does a network design rule transfer to trusses?</h2>
<p>In {t['n']} pairs per field, compare high and low endpoint coverage among eight draws. Each network uses four extra chords of the same lengths. Each truss uses ten diagonal braces. Unstable trusses score zero.</p>
<p>Network difference <b>{fmt(t['source'])}</b> ({interval(t['sourceCI'])}). Truss difference <b>{fmt(t['target'])}</b> ({interval(t['targetCI'])}). <b>{t['verdict']}</b>.</p>
<p>Each difference is high coverage minus low coverage in that field's own units. The network direction is the prediction tested on trusses. Other layout features vary with coverage.</p></section>
<h2>How to read these results</h2>
<p>Field Lab selects the largest absolute mean difference among feature splits in the first two thirds of the observation blocks. It locks the feature, cutoff and direction before testing the remaining blocks. A cutoff is the median or the next lower unique value when the median is the maximum. The comparison asks about association. Selection, shared ancestry and repeated measurements can bias results.</p>
<p>Dots show the mean above the cutoff minus the mean at or below it. Lines show 95% percentile intervals from resampling whole blocks 1,500 times, or 2,000 paired resamples for transfer. Fewer than five test blocks do not receive an interval. No correction for multiple comparisons is applied. Five engineering labs also use 192 uniform draws per lab from separate fixed streams. Reruns reuse these draws.</p>
<p>Replication checks a specific quantity from the same inputs. TESS compares event medians within the greater of 50 ppm or 25% of the corrected depth. The sky checks share original observations. Crossref matches are based on metadata terms. They do not establish agreement, novelty or real-world performance.</p>
{''.join(study_html(name,s) for name,s in summary['studies'].items())}</html>"""
