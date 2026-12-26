"""Generate local scientific drafts only from the selected review round's pinned evidence."""
import argparse
from contextlib import closing
import csv
import io
import json
import math
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
from zipfile import ZipFile

from scientific_review import catalog, check, digest, encode, request

ROOT=Path(__file__).resolve().parent


def verify_pairs(pairs,picks,stats):
    check(len(pairs)==len(picks)>0 and all(x in (-1,0,1) for x in picks),'Invalid design choices.')
    gaps=[choice*(a-b) for choice,(a,b) in zip(picks,pairs)]
    wins=sum(x>1e-8 for x in gaps)
    losses=sum(x< -1e-8 for x in gaps)
    n=wins+losses
    p=min(1.,2*sum(math.comb(n,k) for k in range(min(wins,losses)+1))/2**n)
    check((wins,losses,len(pairs)-n)==(stats['wins'],stats['losses'],stats['ties'])
          and math.isclose(p,stats['p'],abs_tol=1e-14)
          and math.isclose(math.fsum(gaps)/(2*len(gaps)),stats['advantage'],abs_tol=1e-13),
          'Paired results do not reproduce.')
    return gaps


def transfer(meta,cross,director):
    job_id,src=meta['finding'].split('/')
    job=next(j for j in director['jobs'] if j['id']==job_id)
    plan=job['plan']
    dst=plan['target']
    source=cross['plan']['sources'][src]
    rule=source['rule']
    check(rule==plan['rules'][src] and plan['origin']==cross['commitment'],'Different source rules.')
    study=next(r for r in cross['result']['comparisons'] if r['source']==src and r['target']==dst)
    final=job['result']['comparisons'][src]
    initial=study['nominal']
    picks=cross['plan']['picks'][src][dst]
    rows=[]
    for label,scores,choices,stats in [
        ('Initial',cross['result']['observations'][dst]['nominal'],picks,initial),
        ('Stress',cross['result']['observations'][dst]['stress'],picks,study['stress']),
        ('Follow-up',job['result']['scores'],plan['picks'][src],final)]:
        gaps=verify_pairs(scores,choices,stats)
        rows.extend([[label,i+1,*pair,choices[i],gaps[i]/2] for i,pair in enumerate(scores)])
    check(math.isclose(final['adjustedP'],min(1,12*final['p'])),'Adjusted probability mismatch.')
    p=cross['plan']['protocol']
    feature=p['features'][rule['index']]
    preference=('fewer' if feature=='occupied sites' else 'lower') if rule['direction']<0 else 'higher'
    name=preference+' '+feature
    same=picks==cross['plan']['picks'][dst][dst]
    comparator=(f'The {dst} training sample yielded the same rule. Both rules made identical choices on the initial pairs, so the transfer gave no advantage over the local rule.'
                if same and rule['index']==cross['plan']['sources'][dst]['rule']['index'] else
                f"The target lab’s own rule gained {cross['result']['local'][dst]['nominal']['advantage']:.6f} over random selection in the initial sample.")
    head=f'{src.title()} to {dst.title()}'
    title=('Fin placement at fixed volume in a thermal simulation' if dst=='thermal' and rule['index']==0
           else f'{head} design transfer at fixed cost')
    decisive=final['wins']+final['losses']
    abstract=(f"Could a rule learned from {src} simulations select better {dst} designs? The rule favored {name}. "
              f"In {len(gaps)} new pairs, it won {final['wins']} of {decisive} decisive comparisons "
              f"({final['wins']/decisive:.1%}) and tied or abstained on {final['ties']}. "
              f"The mean advantage over uniform random choice was {final['advantage']:.6f} in model score units. {comparator}")
    def line(label,m,adjustment):
        return [label,str(m['wins']),str(m['losses']),str(m['ties']),f"{m['advantage']:+.6f}",adjustment]
    table=[['Sample','Wins','Losses','Ties','Mean gain','Adjusted p'],
           line('Initial',initial,f"{study['adjustedP']:.6f}"),
           line('Stress',study['stress'],'Descriptive'),
           line('Follow-up',final,f"{final['adjustedP']:.6f}")]
    low,high=final['interval']
    budget={'lattice':'Each truss had ten equal-length diagonal braces. Site load counted brace endpoints at each joint. Unstable trusses scored zero.',
            'thermal':'Each design distributed twelve fin cells across twelve columns. A column counted as occupied if it held at least one cell.',
            'network':'Each network added four chords spanning two, three, four and five steps. Site load counted endpoints at each node.',
            'water':'Each row had two left and two right bends. Site load counted bends in each column.'}
    methods=(f"We compared {p['trainingPairs']} pairs of {src} designs. {budget[src]} "
             f"We tested the number of occupied sites, the sum of squared loads and peak load. "
             f"The largest absolute difference in wins determined the rule. Favoring {name} won by {abs(rule['votes'][rule['index']])} pairs.")
    pairtext=(f"{budget[dst]} "
              f"The initial test used {p['testPairs']} pairs. The follow-up excluded the original training and test identities, including their modeled symmetries. The rule was locked before scoring.")
    if dst=='thermal':
        pairtext+=' The score was heat flux per modeled cell at unit base temperature and zero ambient temperature. Surface conductance was 0.08 in both tests and 0.04 in the stress retest.'
    tests=('For each pair the rule selected one design. Its advantage was half the selected score minus half the alternative score. An abstention contributed zero. Differences within 0.00000001 counted as ties. '
           'Two-sided exact sign tests excluded ties. The initial family used Holm correction and the follow-up used Bonferroni correction, each over 12 transfers.')
    i=final['worstPair']
    miss='No decisive loss occurred in this follow-up.'
    if i:
        choice=0 if plan['picks'][src][i-1]==1 else 1
        pair=job['result']['scores'][i-1]
        miss=f"Pair {i} had the largest loss. The rule selected a score of {pair[choice]:.6f} over {pair[1-choice]:.6f}."
        if dst=='thermal':
            designs=plan['pairs'][i-1]
            miss+=' The selected and alternative column heights were '+', '.join(map(str,designs[choice]))+' and '+', '.join(map(str,designs[1-choice]))+', respectively.'
    competitors=[r for r in cross['result']['comparisons'] if r['target']==dst and r['source']!=src]
    contrast=' '.join(f"The {r['source']} rule won {r['nominal']['wins']} pairs and lost {r['nominal']['losses']} against the same initial designs (adjusted p = {r['adjustedP']:.4g})." for r in competitors)
    pages=[
      [('title',title),('small',head+'   /   Computational study   /   qwxrk lab'),
       ('h','Abstract'),('p',abstract),('h','Design and methods'),('p',methods),('p',pairtext),('p',tests)],
      [('h','Results'),('table',table),('small','Table 1. The stress retest reused the initial designs. The final column adjusts the sign test, not the mean gain.'),
       ('plot',sorted(x[-1] for x in rows if x[0]=='Follow-up')),
       ('small','Figure 1. Follow-up score advantage over random choice, ordered from lowest to highest. Each bar represents one pair. Flat positions include ties and abstentions.'),
       ('p',f"The follow-up sign test gave an unadjusted p of {final['p']:.7g}. The descriptive 95% percentile interval for mean gain was {low:.6f} to {high:.6f} across 2,000 paired bootstrap samples. This interval has no multiplicity adjustment."),
       ('h','Where the rule failed'),('p',miss)],
      [('h','Interpretation and limits'),('p',contrast),
       ('p','These comparisons measure a selection heuristic under a particular generator. Other layout features vary alongside the chosen descriptor. Shared pairs and identical rankings across rules make the transfer results dependent.'),
       ('p','The follow-up uses the same simulators and sampling assumptions. Independent researchers would need to test other samples and check the numerical models. Physical performance remains untested in this study.'),
       ('h','Evidence and reproducibility'),
       ('p','The qwxrk lab evidence archive contains the source rules and paired scores in cross_lab.json and the locked follow-up in director.json. The accompanying pairs.csv lists both scores and each choice. A choice of 1 selects the first design, −1 the second, and 0 neither.'),
       ('code','python cross_lab.py --replay cross_lab.json\npython director.py --replay .\npython external_replay.py')]]
    if i and dst=='thermal':
        pages[1][-1]=('p',miss.split(' The selected and alternative')[0])
        pages[1].extend([('profiles',[designs[choice],designs[1-choice]]),
                         ('small','Figure 2. Each profile contains twelve fin cells. The rule ignores height and spacing.')])
    return pages,[['sample','pair','score_one','score_two','choice','gain_over_random'],*rows]


def module(meta,summary,audit):
    name=next(k for k,v in summary['studies'].items() if v['review']['id']==meta['finding'])
    study=summary['studies'][name]
    report=audit['modules'][name]
    h=study.get('hypothesis') or {}
    scores=[['case','absolute_error','tolerance','agreement']]
    for label,c in zip(study['ids'],study['checks']):
        scores.append([label,c.get('error'),c.get('tolerance'),c['agrees']])
    pages=[[('title',name.title()+' · '+study['target']),('small','Exploratory numerical study   /   qwxrk lab'),
            ('h','Research question'),('p',meta['claim']),('h','Methods'),
            ('p','The analysis compared archived case values with a second calculation. '+study['checks'][0].get('method','See results.json for individual methods.')+'.'),
            ('h','Results'),('p',f"Of {len(scores)-1} numerical comparisons, {len(report['flagged'])} showed disagreement. The reported held-out verdict was {h.get('verdict','unavailable')}."),
            ('plot',[float(row[1] or 0) for row in scores[1:] if row[1] is not None]),
            ('small','Figure 1. Absolute numerical errors in archive order. Cases without a computed value are omitted. See cases.csv for tolerances.')],
           [('h','Uncertainty and limitations'),('p',study['note'])]]
    if report.get('interval'):
        pages[1].append(('p','Held-out contrast, 95% interval from '+' to '.join(f'{x:.6g}' for x in report['interval'])+'.'))
    if report.get('adjustedP') is not None:
        pages[1].append(('p',f"Holm-adjusted p for the fresh directional test was {report['adjustedP']:.6g}."))
    pages[1].extend([('p',' '.join(report['warnings']+report['errors']) or 'Independent confirmation remains necessary.'),
                     ('h','Evidence and reproducibility'),('p','Consult the qwxrk lab evidence archive, especially inputs.json, results.json and audit.json.'),
                     ('code','python external_replay.py')])
    return pages,scores


def build(folder,rid):
    review=request(folder,dict(op='view',id=rid))
    m=review['meta']
    with closing(sqlite3.connect(folder/'reviews.sqlite')) as db:
        raw=db.execute('SELECT evidence FROM rounds WHERE id=?',(rid,)).fetchone()[0]
    info=catalog(raw)
    check(all(m[k]==info[k] for k in ('package','manifest','snapshot')) and
          any(f['finding']==m['finding'] for f in info['findings']),'Round and evidence differ.')
    with ZipFile(io.BytesIO(raw)) as z:
        def read(n):return json.loads(z.read(n+'.json'))
        if m['nomination']:
            pages,rows=transfer(m,read('cross_lab'),read('director'))
        else:
            pages,rows=module(m,read('summary'),read('audit'))
    received=sum(bool(s['received']) for s in review['slots'])
    status=('Closed' if review['closed'] else 'Open')+f" review round with {received} of {len(review['slots'])} assessments received."
    if not review['closed']:
        status+=' Responses remain sealed.'
    else:
        reviews=[s['assessment'] for s in review['slots'] if s['received']]
        status+=f" Reviewers submitted {sum(len(v['objections']) for v in reviews)} objections. Private text and identities are withheld."
    pages[-1].extend([('small','In a fresh extraction, inspect the scripts and install the pinned requirements before running the commands above.'),
                      ('small','Evidence snapshot · '+m['snapshot']),('h','Review status and disclosures'),
                      ('p',status+' This draft has no publication approval. Authorship, funding, competing interests, literature coverage and data rights require confirmation before submission.')])
    if review['closed']:
        quotes=[]
        for s in review['slots']:
            a=s.get('assessment')
            if not a or a['permission']=='Private only':continue
            for o in a['objections']:
                quotes.extend([('h',f"Reviewer {s['slot']} · {o['severity']} objection"),('p',o['evidence']),('p','Requested change · '+o['change'])])
        if quotes:pages.append([('title','Review appendix'),('small','Quotations require a manual disclosure check before circulation.'),*quotes])
    return pages,rows,{k:m[k] for k in ('snapshot','package','manifest','round','finding','nomination')}


def download(folder,rid):
    with tempfile.TemporaryDirectory() as tmp:
        cmd=[sys.executable,str(Path(__file__).resolve()),rid,
             '--data',str(folder.resolve()),'--out',tmp]
        try:
            subprocess.run(cmd,check=True,timeout=60,capture_output=True)
        except subprocess.SubprocessError as exc:
            raise ValueError('Draft could not be generated. Check pinned evidence and manuscript dependencies.') from exc
        return (Path(tmp)/'manuscript.zip').read_bytes()


if __name__=='__main__':
    import manuscript_render
    parser=argparse.ArgumentParser()
    parser.add_argument('round')
    parser.add_argument('--data',type=Path,default=ROOT/'data')
    parser.add_argument('--out',type=Path,default=ROOT/'manuscript-output')
    args=parser.parse_args()
    pages,rows,record=build(args.data,args.round)
    args.out.mkdir(parents=True,exist_ok=True)
    manuscript_render.render(args.out,pages,rows,record)
