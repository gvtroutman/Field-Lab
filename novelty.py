"""Claim-level prior-art triage. Replay uses only the archived literature snapshot."""
import argparse
from fractions import Fraction
from html import escape
import json
from pathlib import Path
import re
from urllib.parse import urlencode

import cross_lab
import prior_art
import theorem_search

LINE = ('OpenStax, Linear Functions',
        'https://math.libretexts.org/Bookshelves/Algebra/College_Algebra_1e_%28OpenStax%29/04%3A_Linear_Functions')
CURVE = ('Wiley, Example 1.58, rectangular hyperbola',
         'https://catalogimages.wiley.com/images/db/pdf/9780470699782.excerpt.pdf#page=46')
TERMS = {
    'thermal': ('heat sink fins', 'isolated surface conductance thermal resistance'),
    'network': ('network robustness', 'ring chord length site failure penalty'),
    'emergence': ('cellular automata', 'initial density turnover boundary prediction'),
}


def family(model, labels):
    """Recognize a line or N1(y)x / (D0(y) + D1(y)x) with D0=b D1."""
    def polynomial(terms, constant):
        result = {(): Fraction(constant)}
        for value, indices in terms:
            q = Fraction(value).limit_denominator(256)
            if float(q) != value or any(i not in range(len(labels)) for i in indices):
                raise ValueError
            key = tuple(sorted(indices))
            result[key] = result.get(key, 0) + q
        return {k:v for k,v in result.items() if v}

    try:
        num = polynomial(model['numerator'], 0)
        den = polynomial(model['denominator'], 1)
    except (ValueError, OverflowError):
        return None
    for i, x in enumerate(labels):
        if den == {():1} and (i,) in num and set(num) <= {(), (i,)}:
            return dict(axis=i, source=LINE[0], url=LINE[1], form='Affine',
                        reason=f"Constant slope {num[(i,)]} in {x}, intercept {num.get((),0)}. Equal steps have zero second difference.")
        if not num or any(k.count(i)!=1 for k in num) or any(k.count(i)>1 or v<0 for k,v in den.items()):
            continue
        if () not in den or (i,) not in den:
            continue
        base = {k:v for k,v in den.items() if i not in k}
        slope = {tuple(j for j in k if j!=i):v for k,v in den.items() if i in k}
        b = base[()] / slope[()]
        if base == {k:b*v for k,v in slope.items()}:
            return dict(axis=i, source=CURVE[0], url=CURVE[1], form='Scaled rectangular hyperbola',
                        reason=f"For fixed remaining inputs, the denominator factors as ({b} + {x}) times its {x} coefficient. "
                               f"The result is A times {x}/({b} + {x}), where A is the ratio of the two {x} coefficients. "
                               "The cited positive-scale form flattens at A = 0 and reverses direction for A < 0.")
    return None


def words(text):
    return {w.removesuffix('s') for w in re.findall('[a-z]+', text.lower()) if len(w)>2}


def leads(refs, topic, focus):
    ranked = {}
    for paper in refs.get('papers', []):
        url = paper['url']
        if not prior_art.valid_url(url):
            continue
        tokens = words(paper['title'])
        specific = tokens & words(focus)
        shared = tokens & words(topic)
        if not specific and len(shared)<2:
            continue
        ranked[url] = dict(title=paper['title'], url=url, terms=sorted(shared | specific),
                           score=3*len(specific)+len(shared),
                           sources=sorted({o['source'] for o in paper.get('origins', [])}))
    return sorted(ranked.values(), key=lambda r:(-r['score'],r['url']))[:3]


def check_review(review, key):
    if (review['id'] != key or review['classification'] not in prior_art.CLASSIFICATIONS
            or not review['reviewer'].strip() or not review['reason'].strip()
            or not review['links'] or not all(prior_art.valid_url(u) for u in review['links'])):
        raise ValueError('Invalid review or changed evidence.')


def build(agenda, studies, folder=None, reviews=None):
    items, coverage = [], {}
    discovery = agenda['theoremSearch']
    for job in agenda['jobs']:
        plan, name = job['plan'], job['name']
        if plan['kind'] != 'equation':
            continue
        refs = studies[name]['refs']
        fingerprint = prior_art.fingerprint(refs)
        coverage[name] = dict(records=len(refs['papers']), searches=refs['searches'], fingerprint=fingerprint)
        leader = plan['search']['leaders'][0]
        match = family(leader['model'], plan['labels'])
        proof = agenda['equationProofs']['modules'][name]
        module = discovery['modules'].get(name)
        claims = [('equation',leader['equation'],proof['status'],None,0)]
        if module:
            for search in module['searches']:
                for branch in search['branches']:
                    lemma = branch['claim']
                    claims.append((lemma, theorem_search.statement(module,search,branch),
                                   discovery['results'][lemma]['status'],search['axis'],search['order']))
        for lemma, claim, status, axis, order in claims:
            related = match if match and axis in (None,match['axis']) else None
            topic, focus = TERMS.get(name,(name,''))
            if name=='thermal' and axis is None:
                focus += ' fin count'
            if order:
                focus += ' ' + ('monotonicity' if order==1 else 'curvature')
                if name=='thermal':
                    focus += ' ' + ('fin count spacing' if axis==0 else 'convection coefficient')
            verdict = job['result'].get('verdict','Incomplete')
            query = topic+' '+focus
            row = dict(module=name, job=job['id'], lemma=lemma, claim=claim, equation=leader['equation'],
                       scope=plan['scope']+' '+proof['scope'], proof=status, verdict=verdict,
                       family=related, literature=fingerprint, leads=leads(refs,topic,focus),
                       query=query, patents='https://patents.google.com/?'+urlencode({'q':query}),
                       crossref='https://search.crossref.org/?'+urlencode({'q':query}))
            key = row['id'] = prior_art.fingerprint(row)
            review = (reviews or {}).get(key)
            if folder is not None:
                path = folder/'literature'/'claim-reviews'/(key+'.json')
                if path.exists():
                    review = json.loads(path.read_text(encoding='utf8'))
            if review is not None:
                check_review(review,key)
            classification = review['classification'] if review else 'Unresolved'
            if verdict != 'Matches within tolerance':
                priority, action = 4, 'Retain the numerical outcome. Resolve performance before investigating novelty.'
            elif status != 'checked':
                priority, action = 3, 'Verify the claim independently before drawing conclusions.'
            elif classification == 'Potentially original':
                priority, action = 0, 'Seek independent replication and challenge the cited comparison.'
            elif classification != 'Unresolved':
                priority, action = 5, 'Reviewed. Retain the comparison for audit.'
            elif related:
                priority, action = 2, 'Check whether published work uses the same assumptions and obtains this result.'
            else:
                priority, action = 1, 'Compare full texts and patents for the same relationship, conditions and counterexamples.'
            items.append(dict(row, priority=priority, action=action, review=review, classification=classification))
    return dict(coverage=coverage, items=sorted(items,key=lambda r:(r['priority'],r['module'],r['lemma'])))


def validate(agenda, studies):
    report = agenda['novelty']
    reviews = {r['id']:r['review'] for r in report['items'] if r['review'] is not None}
    if build(agenda,studies,reviews=reviews) != report:
        raise ValueError('Novelty assessment differs from archived claims or literature.')


def panel(report):
    def link(url,title):
        return f'<a href="{escape(url)}">{escape(title)}</a>'
    rows = report['items']
    out = ['<h2>Novelty assessment</h2>',
           f"<p>{len(rows)} claims &middot; {sum(bool(r['family']) for r in rows)} known mathematical forms or consequences "
           f"&middot; {sum(bool(r['review']) for r in rows)} human assessments</p>",
           '<p>Ordered for independent investigation. A shared formula does not establish prior publication of the application. '
           'Title matches are leads only. Empty searches leave originality unresolved. Patent searches require manual review.</p>']
    for name,c in sorted(report['coverage'].items()):
        info = ', '.join(f"{s['source']} {s['status']} ({s['count']})" for s in c['searches'])
        out.append(f"<p><b>{escape(name)}</b> &middot; {c['records']} records &middot; {escape(info)}</p>")
    for r in rows:
        out.append('<details><summary>'+escape(' / '.join([r['module'],r['classification'],r['claim']]))+'</summary>')
        out.append('<p>'+escape(r['action'])+'</p><p>'+escape(' / '.join([r['verdict'],r['proof'],r['equation']]))+'</p><p>'+escape(r['scope'])+'</p>')
        f = r['family']
        if f:
            out.append('<p>'+escape(f['form']+'. '+f['reason'])+' '+link(f['url'],f['source'])+'</p>')
        else:
            out.append('<p>No applicable comparison in the two-form catalog.</p>')
        for lead in r['leads']:
            out.append('<p>'+link(lead['url'],lead['title'])+' &middot; '+escape(', '.join(lead['terms']))+'</p>')
        if r['review']:
            v = r['review']
            out.append('<p>'+escape(v['reviewer']+' / '+v['reason'])+' '+' '.join(link(u,'Citation') for u in v['links'])+'</p>')
        out.append('<p>Suggested search &middot; '+escape(r['query'])+'</p>')
        out.append(link(r['crossref'],'Search Crossref')+' &middot; '+link(r['patents'],'Search Google Patents')+'<p><code>'+r['id']+'</code></p></details>')
    return ''.join(out)


def page(report):
    return ('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            '<title>qwxrk lab | Novelty assessment</title><style>body{max-width:58rem;margin:3rem auto;padding:0 1rem;'
            'font:16px/1.55 system-ui;color:#193533;background:#f5f8f7;overflow-wrap:anywhere}'
            'details{background:white;padding:1rem;margin:.6rem 0;border:1px solid #cfdfda;border-radius:10px}'
            'summary,a{color:#086a5e}summary{cursor:pointer;font-weight:600}</style>qwxrk lab &middot; Phase 31'+panel(report))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--review', nargs='+', metavar='FIELD', help='claim ID, classification, reviewer, reason, HTTPS citations')
    args = parser.parse_args()
    root = args.folder/'reports' if args.review else args.folder
    def read(name):
        return json.loads((root/(name+'.json')).read_text(encoding='utf8'))
    agenda = read('director')
    studies = read('summary')['studies']
    validate(agenda, studies)
    if not args.review and (root/'challenges.json').exists():
        if cross_lab.digest(agenda['novelty']) != read('challenges')['noveltySHA256']:
            raise ValueError('Assessment differs from the archived commitment.')
        if read('literature') != {k:dict(refs=s['refs'],review=s['review'].get('assessment'))
                                  for k,s in studies.items()}:
            raise ValueError('Archived literature differs from study metadata.')
    rows = agenda['novelty']['items']
    if args.review:
        if len(args.review)<5 or args.review[0] not in {r['id'] for r in rows}:
            parser.error('Expected current claim ID, classification, reviewer, reason and citations.')
        key, classification, reviewer, reason, *links = args.review
        review = dict(id=key, classification=classification, reviewer=reviewer, reason=reason, links=links, recorded=prior_art.now())
        check_review(review,key)
        path = args.folder/'literature'/'claim-reviews'/(key+'.json')
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('x', encoding='utf8') as out:
            json.dump(review,out,indent=2)
        print('Review recorded. Rebuild studies to include it.')
    else:
        if read('novelty') != agenda['novelty']:
            raise ValueError('Standalone assessment differs.')
        print(len(rows),'claim assessments reproduced offline.')
