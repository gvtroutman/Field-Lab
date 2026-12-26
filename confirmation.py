"""Fixed-sample confirmation of Phase 22 disagreements. No adaptive resampling."""
from hashlib import sha256
import json
import math
from pathlib import Path
from threading import Lock

from scipy.stats import binomtest

import cross_lab as lab
import experiment_design as design
import solver_bench

_runner=Lock()


def compare(target,item,setting,tolerance):
    scores={}
    for v in item['designs']:
        for name,fn in solver_bench.methods(target,v,setting).items():
            scores.setdefault(name,[]).append(float(fn()))
    if not {'primary','independent'}<=scores.keys() or any(len(row)!=2 for row in scores.values()):
        raise ValueError('Missing independent confirmation calculation.')
    for column in zip(*scores.values()):
        if not all(map(math.isfinite,column)) or max(column)-min(column)>tolerance:
            raise ValueError('Confirmation solver disagreement.')
    # All implementations must also agree on the sign across the tie boundary.
    signs=set()
    for a,b in scores.values():
        gain=item['revised']*(a-b)
        signs.add(int(gain>tolerance)-int(gain< -tolerance))
    if len(signs)!=1:
        raise ValueError('Solvers disagree on whether the pair is decisive.')
    return dict(scores=scores,sign=signs.pop())


def decide(wins,losses,spec):
    n=spec['primary']['decisive']
    if wins+losses<n:
        return dict(decision='Unresolved',stop='Reserve exhausted',p=None,adjustedP=None)
    if wins+losses!=n:
        raise ValueError('Confirmation passed its stopping point.')
    # Cross-check SciPy against the two symmetric binomial tails at p=1/2.
    tail=sum(math.comb(n,k) for k in range(min(wins,losses)+1))
    p=min(1.,2*tail/(2**n))
    if not math.isclose(p,binomtest(wins,n,.5).pvalue,rel_tol=1e-10):
        raise ValueError('Confirmation sign test mismatch.')
    adjusted=min(1.,len(spec['settings'])*p)
    significant=adjusted<=spec['familyAlpha']
    if significant!=(max(wins,losses)>=spec['primary']['criticalWins']):
        raise ValueError('Frozen decision boundary mismatch.')
    decision=('Accepted' if wins>losses else 'Rejected') if significant else 'Unresolved'
    return dict(decision=decision,stop='Fixed count reached',p=p,adjustedP=adjusted)


def execute(spec):
    rows=[]
    for entry in spec['settings']:
        setting=entry['setting']
        returns=[]
        wins=losses=0
        for i,item in enumerate(spec['pairs'],1):
            try:
                record=compare(spec['target'],item,setting,spec['tolerance'])
            except (ValueError,ArithmeticError) as exc:
                raise ValueError(f'Confirmation withheld at setting {setting}, pair {i}. {exc}') from exc
            returns.append(record)
            wins+=int(record['sign']==1)
            losses+=int(record['sign']==-1)
            if wins+losses==spec['primary']['decisive']:
                break
        rows.append(dict(setting=setting,returns=returns,wins=wins,losses=losses,
                         ties=len(returns)-wins-losses,unused=spec['cap']-len(returns),
                         **decide(wins,losses,spec)))
    decisions={row['decision'] for row in rows}
    # Only unanimous evidence receives an across-settings directional label.
    verdict=next(iter(decisions)) if len(decisions)==1 else 'Unresolved'
    return dict(verdict=verdict,rows=rows,designEvaluations=2*sum(len(r['returns']) for r in rows))


def binding(data):
    proposal=data['design']
    if (data['result']['state']!='Complete' or not proposal or proposal['status']!='Proposed'
            or proposal!=design.recommend(data) or lab.digest(proposal['protocol'])!=proposal['fingerprint']):
        raise ValueError('Confirmation requires the original complete experimental design.')
    return dict(plan=proposal['fingerprint'],campaign=data['id'],
                code=sha256(Path(__file__).read_bytes()).hexdigest(),
                decision='Test revised win probability above vs below one half on decisive disagreements. Require unanimity for a directional panel verdict.')


def verify(data):
    info=data['confirmation']
    if info['binding']!=binding(data) or info['result']!=execute(data['design']['protocol']):
        raise ValueError('Changed confirmation protocol, scores or decision.')


def run(db,data,replay):
    if not data.get('design') or data['design']['status']!='Proposed':
        return None
    db.commit()
    with _runner:
        lock=binding(data)
        run_id=data['id']
        db.execute('''CREATE TABLE IF NOT EXISTS confirmations(
            run TEXT PRIMARY KEY, frozen TEXT, outcome TEXT, checksum TEXT)''')
        frozen=lab.encode(dict(binding=lock,design=data['design']))
        db.execute('INSERT OR IGNORE INTO confirmations VALUES(?,?,NULL,NULL)',(run_id,frozen))
        db.commit()
        saved,raw,checksum=db.execute('SELECT frozen,outcome,checksum FROM confirmations WHERE run=?',
                                     (run_id,)).fetchone()
        if saved!=frozen:
            raise ValueError('A different confirmation is already frozen for this campaign.')
        if raw is None:
            replay(data)
            result=execute(data['design']['protocol'])
            db.execute('UPDATE confirmations SET outcome=?,checksum=? WHERE run=? AND outcome IS NULL',
                       (lab.encode(result),lab.digest([lock,result]),run_id))
            db.commit()
        else:
            result=json.loads(raw)
            if checksum!=lab.digest([lock,result]):
                raise ValueError('Stored confirmation changed.')
        return dict(binding=lock,result=result)


def summary(data):
    info=data['confirmation']
    result=info['result']
    lines=['# qwxrk lab confirmation','',
           'Local demonstration only.' if data['plan']['demonstration'] else 'Local numerical confirmation.',
           '', 'Plan '+info['binding']['plan'],'',
           'Hypothesis: the revised rule wins more often than it loses on decisive disagreements.',
           'Panel decision: '+result['verdict']+'. Each setting uses the same ordered reserve.',
           'This does not measure population-wide gain or establish physical replication.','',
           '| Setting | Wins | Losses | Ties | Unused | Bonferroni p | Decision |',
           '|---|---|---|---|---|---|---|']
    for r in result['rows']:
        p='withheld' if r['adjustedP'] is None else format(r['adjustedP'],'.6g')
        lines.append(f"| {r['setting']} | {r['wins']} | {r['losses']} | {r['ties']} | {r['unused']} | {p} | {r['decision']} |")
    lines.extend(['','Apply a two-sided exact sign test against 50% at the fixed count only. '
                  'Direction requires adjusted p at most 0.05. A shortfall stays unresolved. '
                  'The panel requires unanimous decisions. No rule is automatically promoted.',''])
    return '\n'.join(lines)
