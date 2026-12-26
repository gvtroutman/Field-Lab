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
    if 'review' in s:
        r=s['review']
        parts.append(f'<p><b>Exploratory · {r["maturity"]}/10</b> · {escape(r["id"])} · Literature assessment · {escape(r["novelty"])}</p>')
        parts.append('<ul>'+''.join('<li>'+escape(x)+'</li>' for x in r['limitations'])+'</ul>')
        parts.append('<details><summary>Evidence by level</summary><ol>')
        for label,passed in r['evidence'].items():
            status='Documented' if passed else 'Missing or failed' if passed is False else 'Unassessed'
            parts.append(f'<li>{escape(label)} · {status}</li>')
        parts.append('</ol></details>')
        if 'proof' in s:
            proof=s['proof']
            parts.append('<h3>Lean 4 · '+escape(proof['status'])+'</h3>')
            parts.append('<p>Model lemma · '+escape(proof['model'] or 'Unavailable')+'</p>')
            parts.append(f'<p>Case checks ({proof["cases"]}) · '+escape(proof['scope'] or 'Unavailable')+'</p>')
            if proof.get('sha256'):
                parts.append(f'<small>Evidence ZIP · proofs/{escape(name)}.lean · See proofs.json for the axiom audit.</small>')
            if proof.get('log'):
                parts.append('<details><summary>Lean diagnostics</summary><pre style="white-space:pre-wrap">'+escape(proof['log'])+'</pre></details>')
        if 'benchmark' in s:
            b=s['benchmark']
            count=b['total']-b['failed']
            scope=('Known answers, control and leader sensitivity checks' if r['baseline']
                   else 'Synthetic checks of the independent calculation')
            if h and 'challenge' in h:
                scope+=' and archived follow-up designs'
            parts.append(f'<h3>Solver benchmarks · {count}/{b["total"]} passed</h3>'
                         f'<p>{scope}. Absolute tolerance {fmt(b["tolerance"])}. '
                         'See benchmarks.json in the evidence package for individual errors.</p>')
        if r['baseline']:
            parts.append('<p>Score minus '+escape(r['baseline']['label'])+' · '+escape(r['baseline']['condition'])+'</p>')
            parts.append('<table><tr><th>Case</th><th>Original conditions</th><th>Changed conditions</th></tr>')
            for c in r['differences']:
                parts.append(f'<tr><td>{escape(s["ids"][c["case"]])}</td><td>{fmt(c["nominal"])}</td><td>{fmt(c["stressed"])}</td></tr>')
            parts.append('</table>')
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
        t=h.get('challenge')
        if t and t['p'] is not None:
            parts.append(f'<p>Predicted direction in {t["positive"]} of {len(t["batchEffects"])} eligible batches · '
                         f'{len(t["reversals"])} reversed · {len(t["excluded"])} excluded · '
                         f'Holm p = {fmt(t["adjustedP"])} across {t["familySize"]} tests.</p>')
            if t['predictionRange']:
                parts.append(f'<p>Mean batch effect in predicted direction {fmt(t["mean"])} '
                             f'(95% bootstrap interval {interval(t["meanCI95"])}) · Next eligible batch '
                             f'({100*t["coverage"]:.1f}% prediction range) {interval(t["predictionRange"])}</p>')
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
    parts.append('<small>'+escape(refs['query'])+'</small><ul>')
    for source in refs.get('searches',[]):
        parts.append('<li>'+escape(source['source']+' · '+source['status']+' · '+str(source['count'])+
                     ' records · '+source.get('retrieved','')[:10])+'</li>')
    parts.append('</ul>')
    if refs.get('patentSearch'):
        parts.append('<p><a href="'+escape(refs['patentSearch'])+'">Search Google Patents manually</a></p>')
    assessment=s.get('review',{}).get('assessment')
    if assessment:
        parts.append('<p>'+escape(assessment['reviewer']+' · '+assessment['reviewed'][:10]+' · '+assessment['reason'])+'</p>')
        parts.extend('<p>'+escape(link)+'</p>' for link in assessment['citations'])
    parts.append('<ul>')
    for p in refs['papers']:
        url=p.get('url') or 'https://doi.org/'+quote(p['doi'],safe='/')
        words=', '.join(p['featureTerms'] or p['shared'] or p['overlap'])
        providers=', '.join(o['source'] for o in p.get('origins',[]))
        parts.append(f'<li><a href="{escape(url)}">{escape(p["title"])}</a> · '+escape(str(p['year'] or 'undated')+' · '+providers+(' · '+words if words else ''))+'</li>')
    return ''.join(parts)+'</ul></article>'


def advanced_html(data):
    if not data:
        return ''
    parts=['<section id="advanced" style="margin-top:16px"><h2>Finite element comparisons</h2>']
    def table(headers,rows):
        parts.append('<div class="scroll"><table><thead><tr>'+''.join('<th>'+escape(h)+'</th>' for h in headers)+'</tr></thead><tbody>')
        for row in rows:
            parts.append('<tr>'+''.join('<td>'+escape(str(v))+'</td>' for v in row)+'</tr>')
        parts.append('</tbody></table></div>')
    for key,title in [('thermal','Heat conduction · Gmsh and scikit-fem'),('lattice','Axial stiffness · CalculiX')]:
        if key not in data:
            continue
        item=data[key]
        parts.append('<h3>'+title+' · '+escape(item['status'])+'</h3>')
        if not item.get('rows'):
            parts.append('<p>See advanced.json for the solver diagnostic.</p>')
            continue
        rows=[]
        for row in item['rows']:
            for s in row['settings']:
                if key=='thermal':
                    rows.append([row['label'],s['h'],f"{s['screenPct']:.2f}%",f"{s['gainPct']:.2f}%",
                                 s['levels'][-1]['triangles'],f"{s['refinement']*100:.3f}%"])
                else:
                    rows.append([row['label'],'Spread' if s['site']=='TOP' else 'Upper right',
                                 fmt(s['expected']),fmt(s['score']),f"{s['relativeError']:.2e}"])
        if key=='thermal':
            parts.append('<p>Gain per unit material over the flat control. The 2D model includes base conduction and prescribed surface losses. Airflow and radiation are not resolved.</p>')
            table(['Design','Surface h','Screen','Finite element','Triangles','Last change'],rows)
            parts.append('<p class="muted">Last change compares the two finest of four meshes. Passing requires less than 0.2% change, heat balance and the flat slab reference check.</p>')
        else:
            table(['Design','Load','Screen','CalculiX','Relative error'],rows)
            parts.append('<p class="muted">Each score uses the worse compliance from horizontal and vertical loads. Acceptance requires score relative error at most 0.000001 and each directional compliance within 0.000051 of the four-decimal reference. Axial springs represent ideal pinned members. Joint failure and buckling are outside this model.</p>')
    parts.append('<h2 style="margin-top:24px">Prediction diagnostics</h2>')
    if 'tess' in data:
        parts.append('<h3>TESS · flagged depth comparisons</h3>')
        table(['Target','Corrected ppm','Raw ppm','Events','Omissions clearing flag'],
              [[r['title'],fmt(r['corrected']),fmt(r['raw']),r['events'],
                r['omissionsClearingFlag'] if r['omissionsClearingFlag'] is not None else 'Unavailable'] for r in data['tess']])
        parts.append('<p class="muted">Omit each event in turn and recheck the original tolerance. The sensitivity check preserves every original flag.</p>')
    if 'emergence' in data:
        r=data['emergence']
        parts.append('<h3>Emergence · mean absolute error by observed score</h3>')
        table(['Score band','Rules','Quadratic','Linear','Median'],
              [[b['label'],b['n'],*[fmt(b['mae'][k]) for k in ('model','linear','median')]] for b in r['bands']])
        parts.append(f'<p class="muted">Test median {fmt(r["median"])} · mean {fmt(r["mean"])}. The bands use observed outcomes after scoring. They cannot select a predictor for a new rule.</p>')
    return ''.join(parts)+'</section>'


def html_report(summary,evidence=None):
    panel=''
    if evidence:
        embedded=evidence.replace('href="report.html"','href="report.html" target="_top"')
        panel=('<iframe id="evidence" title="Scientific maturity dashboard" '
               'sandbox="allow-scripts allow-downloads allow-top-navigation-by-user-activation" '
               'srcdoc="'+escape(embedded)+'"></iframe>')
    t=summary['transfer']
    nav=' '.join(f'<a href="#{k}">{NAMES.get(k,k.title())}</a>' for k in summary['studies'])
    return f"""<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>qwxrk lab · Research report</title><style>
body{{margin:36px auto;padding:0 4%;max-width:880px;color:#193648;font:16px/1.55 system-ui}}
article,section{{border-top:2px solid #287665;margin:28px 0;padding:10px 0}}h1,h2{{letter-spacing:-.04em}}h3{{font-size:17px}}svg{{width:100%;max-width:720px;font-size:15px}}table{{width:100%;font-size:14px;border-collapse:collapse;font-variant-numeric:tabular-nums}}td,th{{border-bottom:1px solid #cddfdc;text-align:left;padding:6px;overflow-wrap:anywhere}}a,b{{color:#116a60}}nav a{{margin-right:14px;display:inline-block}}small{{color:#516b77}}li{{margin:6px 0}}@media print{{article{{break-before:page}}tr,svg{{break-inside:avoid}}nav{{display:none}}}}
#evidence{{display:none}}@media screen{{#evidence:target{{display:block;position:fixed;inset:0;width:100%;height:100%;z-index:10;border:0;background:white}}body:has(#evidence:target){{overflow:hidden}}}}
</style>{panel}<small>qwxrk lab &nbsp; / &nbsp; {summary['created']}</small><h1>Research report</h1><nav><a href="{'#evidence' if panel else 'evidence.html'}">Scientific maturity ↗</a>{nav}</nav>
{advanced_html(summary.get('advanced'))}
<section><h2>Does a network design rule transfer to trusses?</h2>
<p>In {t['n']} pairs per field, compare high and low endpoint coverage among eight draws. Each network uses four extra chords of the same lengths. Each truss uses ten diagonal braces. Unstable trusses score zero.</p>
<p>Network difference <b>{fmt(t['source'])}</b> ({interval(t['sourceCI'])}). Truss difference <b>{fmt(t['target'])}</b> ({interval(t['targetCI'])}). <b>{t['verdict']}</b>.</p>
<p>Each difference is high coverage minus low coverage in that field's own units. The network direction is the prediction tested on trusses. Other layout features vary with coverage.</p></section>
<h2>How to read these results</h2>
<p>Lean checks the stated mathematical properties and selected input constraints. These checks do not prove the study hypothesis, numerical implementation or physical model. They do not raise maturity.</p>
<p>qwxrk lab selects the largest absolute mean difference among feature splits in the first two thirds of the observation blocks. It locks the feature, cutoff and direction before testing the remaining blocks. A cutoff is the median or the next lower unique value when the median is the maximum. The comparison asks about association. Selection, shared ancestry and repeated measurements can bias results.</p>
<p>Dots show the mean above the cutoff minus the mean at or below it. Lines show unadjusted 95% percentile intervals from 1,500 whole-block resamples. Transfer and batch means use 2,000 resamples. Maturity counts consecutive documented levels for this snapshot. Verification covers only the quantities checked. Physical validity and external replication remain unassessed.</p>
<p>Engineering follow-ups reuse 192 seeded draws per eligible module. The one-sided sign test counts ties as failures and excludes batches with fewer than two designs on either side. Holm adjustment covers fresh tests in this report only. It does not cover the search or repeated reports. The observed range predicts one more exchangeable eligible batch. Shared inputs and adaptive selection limit inference.</p>
<p>Replication checks a specific quantity from the same inputs. TESS compares event medians within the greater of 50 ppm or 25% of the corrected depth. The sky checks share original observations. Literature matches are based on metadata terms. They do not establish agreement, novelty or real-world performance.</p>
{''.join(study_html(name,s) for name,s in summary['studies'].items())}</html>"""
