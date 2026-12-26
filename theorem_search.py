"""Conjecture search on exact rational score laws. Never execute expression text."""
from fractions import Fraction as Q
from hashlib import sha256
from html import escape
from itertools import product
import json
from pathlib import Path
import subprocess
import sys

import cross_lab as lab
import equation_proofs as laws
import proof_bundle as lean


GRID=tuple(Q(1,k) for k in (24,12,8,6,4,2))+(Q(1),Q(2),Q(4))
STEPS=(Q(1,24),Q(1,4),Q(1))
SIGNS={-1:'negative',0:'zero',1:'positive'}


def exact(model,x):
    def poly(part):
        total=Q(0)
        for coefficient,indices in model[part]:
            v=Q(coefficient).limit_denominator(256)
            for i in indices:
                v*=x[i]
            total+=v
        return total
    return poly('numerator')/(1+poly('denominator'))


def difference(model,x,axis,step,order):
    values=[]
    for offset in range(order+1):
        point=list(x)
        point[axis]+=offset*step
        values.append(exact(model,point))
    return values[1]-values[0] if order==1 else values[2]-2*values[1]+values[0]


def sign(x):
    return int(x>0)-int(x<0)


def probe(model,axis,order):
    """Infer a sign, look for disproof, then try a single split on the other variable."""
    samples=[(x,d,difference(model,x,axis,d,order)) for x in product(GRID,repeat=2) for d in STEPS]
    initial=sign(samples[0][2])
    result=dict(axis=axis,order=order,initial=initial,tests=len(samples),branches=[])
    bad=next((s for s in samples if sign(s[2])!=initial),None)
    if not bad:
        result['branches']=[dict(region='all',sign=initial)]
        return result
    result['counterexample']=dict(inputs=list(map(str,bad[0])),step=str(bad[1]),difference=str(bad[2]))
    other=1-axis
    # Infer candidate roots from opposite-signed coefficients one power apart.
    roots=set()
    for a,i in model['numerator']:
        for b,j in model['numerator']:
            if sorted(i+[other])==sorted(j) and a*b<0:
                roots.add(-Q(a).limit_denominator(256)/Q(b).limit_denominator(256))
    result['cutsTried']=[]
    for cut in sorted(roots):
        result['cutsTried'].append(str(cut))
        groups={k:set() for k in (-1,0,1)}
        for x,step,value in samples:
            groups[sign(x[other]-cut)].add(sign(value))
        if all(len(v)==1 for v in groups.values()):
            result['cut']=str(cut)
            result['branches']=[dict(region=region,sign=next(iter(groups[k])))
                                for k,region in zip((-1,0,1),('below','at','above'))]
            break
    return result


def theorem(model,probe,branch,key):
    axis=probe['axis']
    terms=[]
    for i in range(probe['order']+1):
        labels=['x','y']
        if i:
            labels[axis]=f'({labels[axis]} + {i}*d)'
        terms.append('('+laws.expression(model,labels)+')')
    left,right=terms[0],terms[1]
    if probe['order']==2:
        left,right='2*'+terms[1],terms[0]+' + '+terms[2]
    if branch['sign']<0:
        left,right=right,left
    rel='=' if branch['sign']==0 else '<'
    region=branch['region']
    extra=change=''
    if region!='all':
        var=['y','x'][axis]
        cut=Q(probe['cut'])
        c=f'({cut.numerator} / {cut.denominator} : Real)'
        op={'below':'<','at':'=','above':'>'}[region]
        extra=f' (region : {var} {op} {c})'
        if region=='at':
            change=f'  rw [region]\n'
        elif region=='above':
            change=f'''  obtain ⟨t, ht, rfl⟩ : ∃ t : Real, 0 < t ∧ {var} = {c} + t :=
    ⟨{var} - {c}, by linarith, by ring⟩
'''
        else:
            change=f'''  obtain ⟨t, ht, rfl⟩ : ∃ t : Real, 0 < t ∧ {var} = {c} / (1+t) := by
    refine ⟨({c}-{var})/{var}, div_pos (by linarith) (by positivity), ?_⟩
    have hpos : 0 < ({c}-{var})/{var} := div_pos (by linarith) (by positivity)
    field_simp
    <;> ring
'''
    if rel=='=':
        proof='  field_simp <;> ring'
    else:
        clear='  rw [← mul_div_assoc (2 : Real), div_add_div _ _ (by positivity) (by positivity)]\n' if probe['order']==2 else ''
        clear+='  rw [div_lt_div_iff₀ (by positivity) (by positivity)]\n'
        if region=='below' and probe['order']==2:
            change=clear+'  rw [← sub_pos]\n  ring_nf\n'+change
            clear=''
        proof=clear+'  try field_simp\n  try rw [← sub_pos]\n  ring_nf\n  positivity'
    return f'''
theorem {key} (x y d : Real) (hx : 0 < x) (hy : 0 < y) (hd : 0 < d){extra} :
    {left} {rel} {right} := by
{change}{proof}
#print axioms {key}
'''


def discover(name,model):
    if name not in laws.SCOPES:
        raise ValueError('Unsupported reference law.')
    laws.expression(model,['x','y'])
    axes=sorted({i for part in model.values() for _,term in part for i in term})
    searches=[]
    claims={}
    for axis,order in product(axes,(1,2)):
        search=probe(model,axis,order)
        searches.append(search)
        for branch in search['branches']:
            key=f"delta_{name}_{axis}_{order}_{branch['region']}"
            branch['claim']=key
            claims[key]=theorem(model,search,branch,key)
    return searches,claims

def prepare(agenda):
    modules={}
    claims={}
    rows=agenda['equationProofs']['modules']
    for job in agenda['jobs']:
        if job['plan']['kind']!='equation':
            continue
        name=job['name']
        proof=rows[name]
        if proof['status']!='checked':
            continue
        plan=job['plan']
        winner=plan['search']['leaders'][0]
        model=winner['model']
        if (name not in laws.SCOPES or lab.digest(plan)!=proof['job'] or proof['job']!=job['id']
                or lab.digest(model)!=proof['modelSHA256']):
            raise ValueError('Changed theorem input.')
        searches,generated=discover(name,model)
        claims.update(generated)
        modules[name]=dict(job=job['id'],variables=plan['labels'],equation=winner['equation'],
                           scope=laws.SCOPES[name],searches=searches)
    return modules,claims


def source(claims):
    return laws.HEADER+''.join(claims.values())


def build(agenda):
    modules,claims=prepare(agenda)
    results={}
    try:
        env=lean.environment() if claims else None
    except (OSError,subprocess.SubprocessError):
        env=None

    def prove(group):
        if not group:
            return
        if env:
            try:
                found,log=lean.compile_claims(source(group),list(group))
            except (OSError,subprocess.SubprocessError):
                found,log=None,None
        else:
            found,log=None,None
        if found is not None:
            for k in group:
                results[k]=dict(status='checked',axioms=found[k])
        elif log is None:
            for k in group:
                results[k]=dict(status='unavailable')
        elif len(group)==1:
            results[next(iter(group))]=dict(status='unproved',log=log[:2000])
        else:
            items=list(group.items())
            mid=len(items)//2
            prove(dict(items[:mid]))
            prove(dict(items[mid:]))
    prove(claims)
    files={'conjectures':source(claims)} if claims else {}
    report=dict(modules=modules,results=results,environment=env,
                hashes={k:sha256(v.encode()).hexdigest() for k,v in files.items()})
    return report,files


def validate(agenda,read):
    report=agenda['theoremSearch']
    modules,claims=prepare(agenda)
    if report['modules']!=modules or set(report['results'])!=set(claims):
        raise ValueError('Changed conjectures or counterexamples.')
    expected={'conjectures':sha256(source(claims).encode()).hexdigest()} if claims else {}
    if expected!=report['hashes'] or (claims and read('proofs/conjectures.lean')!=source(claims).encode()):
        raise ValueError('Changed conjecture source.')
    for row in report['results'].values():
        if row['status'] not in ('checked','unproved','unavailable'):
            raise ValueError('Unknown theorem status.')
        if row['status']=='checked' and (not report['environment'] or not set(row['axioms'])<=lean.ALLOWED):
            raise ValueError('Unapproved theorem axioms.')


def replay(folder):
    if not laws.replay(folder):
        return False
    agenda=json.loads((folder/'director.json').read_bytes())
    commitments=json.loads((folder/'challenges.json').read_bytes())
    if lab.digest(agenda['theoremSearch'])!=commitments['theoremSearchSHA256']:
        raise ValueError('Changed theorem evidence.')
    validate(agenda,lambda path:(folder/path).read_bytes())
    fresh,_=build(agenda)
    for k,r in fresh['results'].items():
        print(k,r['status'])
    return (bool(fresh['results']) and fresh==agenda['theoremSearch']
            and all(r['status']=='checked' for r in fresh['results'].values()))


def statement(module,search,branch):
    axis=search['axis']
    label=module['variables'][axis]
    words={1:['decreases','stays constant','increases'],
           2:['gets smaller','stays constant','gets larger']}
    start='The score difference' if search['order']==1 else 'The change in score difference per equal step'
    text=f"{start} {words[search['order']][1+branch['sign']]} as {label} increases"
    if branch['region']!='all':
        text+=f" with {module['variables'][1-axis]} {branch['region']} {search['cut']}"
    return text+'.'


def panel(report):
    if not report['modules']:
        return ''
    out=['<h3>Autonomous theorem discovery</h3><p>Exact rational probes suggest signs of first and second differences. Only checked branches have Lean proofs. The algebra uses positive real inputs and equal positive steps, holding the other variable fixed. Apply it only to feasible designs.</p>']
    for name,module in report['modules'].items():
        out.append('<h4>'+escape(name.title())+' / '+escape(module['equation'])+'</h4><p>'+escape(module['scope'])+'</p>')
        for search in module['searches']:
            for branch in search['branches']:
                status=report['results'][branch['claim']]['status']
                out.append('<p><b>'+escape(status.title())+'</b> / '+escape(statement(module,search,branch))+'</p>')
            if 'counterexample' in search:
                c=search['counterexample']
                values=', '.join(k+'='+v for k,v in zip(module['variables'],c['inputs']))
                order='First' if search['order']==1 else 'Second'
                summary=f"{order} difference in {module['variables'][search['axis']]} was not always {SIGNS[search['initial']]}."
                text=f"{values}, step {c['step']}, exact difference {c['difference']}. "
                text+='Refined by splitting the domain.' if search['branches'] else 'No supported refinement found.'
                out.append('<details><summary>'+escape(summary)+'</summary><p>'+escape(text)+'</p></details>')
    return ''.join(out)


if __name__=='__main__':
    sys.exit(0 if replay(Path(__file__).resolve().parent) else 1)
