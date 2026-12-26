"""Produce Lean claims only from typed equation terms and fixed model assumptions."""
from fractions import Fraction
from hashlib import sha256
from html import escape
import json
import math
from pathlib import Path
import subprocess
import sys

import proof_bundle as lean
import cross_lab as lab
import equation_search

HEADER="""import Mathlib.Data.Real.Basic
import Mathlib.Tactic.FieldSimp
import Mathlib.Tactic.Ring
import Mathlib.Tactic.Positivity
import Mathlib.Tactic.Linarith
set_option maxHeartbeats 1000000
"""

SCOPES={
    'thermal':'Isolated one-cell fins on a 12-column base. Each cell has unit base conductance and three exposed faces. The normalized heat balance is assumed. Touching fins are excluded.',
    'network':'12-site ring after one site fails. Each surviving pair is connected along the remaining path. The score assumes a length penalty of 1/100 per unit. Multiple failures are excluded.'
}


def expression(model,labels):
    if not isinstance(model,dict) or set(model)!={'numerator','denominator'}:
        raise ValueError('Invalid equation.')
    def terms(key,limit):
        values=model[key]
        if not isinstance(values,list) or len(values)>limit:
            raise ValueError('Invalid term count.')
        parsed=[]
        for value in values:
            if not isinstance(value,list) or len(value)!=2:
                raise ValueError('Invalid term.')
            coefficient,indices=value
            if type(coefficient) not in (int,float) or not math.isfinite(coefficient) or abs(coefficient)>10000:
                raise ValueError('Invalid coefficient.')
            fraction=Fraction(coefficient).limit_denominator(256)
            if float(fraction)!=coefficient:
                raise ValueError('No exact small rational representation.')
            if (not isinstance(indices,list) or len(indices)>3 or
                    any(type(i) is not int or i<0 or i>=len(labels) for i in indices)):
                raise ValueError('Invalid variable.')
            parsed.append((fraction,indices))
        return parsed
    top=terms('numerator',2)
    bottom=terms('denominator',3)
    if any(c<=0 for c,_ in bottom):
        raise ValueError('Denominator outside supported positive family.')
    scale=math.lcm(*(c.denominator for c,_ in top+bottom))
    def poly(values):
        return ' + '.join(' * '.join([f'({int(c*scale)})']+[labels[i] for i in indices])
                          for c,indices in values) or '0'
    return f"({poly(top)}) / ({scale} + {poly(bottom)})"


def generate(name,model):
    if name=='thermal':
        expr=expression(model,['n','h'])
        claims={
            'fin_score':f"""(n h t : Real) (hn : 0 < n) (hh : 0 < h)
    (balance : t + 3*h*t = 1) :
    ((12-n)*h + n*(1-t))/(12+n) - h = {expr} := by
  have ht : t = 1 / (1+3*h) := by
    apply (eq_div_iff (by positivity : (1+3*h : Real) != 0)).2
    linarith
  rw [ht]
  field_simp
  <;> ring""",
            'fin_threshold':f"""(n h : Real) (hn : 0 < n) (hh : 0 < h) :
    0 < {expr} <-> h < 1/6 := by
  rw [div_pos_iff_of_pos_right (by positivity)]
  have factor : n*h + (-6)*n*h*h = n*h*(1-6*h) := by ring
  rw [show (1 : Real)*n*h + (-6)*n*h*h = n*h*(1-6*h) by linarith [factor]]
  rw [mul_pos_iff_of_pos_left (by positivity : 0 < n*h)]
  constructor <;> intro hyp <;> linarith"""}
    elif name=='network':
        expr=expression(model,['s','l'])
        claims={
            'ring_survivors':r"""(f v : Nat) (hf : f < 12) (hv : v < 12) (alive : v != f) :
    Exists fun i : Nat => i < 11 /\ (f + 1 + i) % 12 = v := by
  by_cases h : f < v
  · exact ⟨v - f - 1, by omega, by omega⟩
  · exact ⟨11 - f + v, by omega, by omega⟩""",
            'ring_path':r"""(f i : Nat) (hf : f < 12) (hi : i < 11) :
    (f+1+i) % 12 != f /\ ((f+1+i) % 12 + 1) % 12 = (f+1+(i+1)) % 12 := by
  omega""",
            'chord_score':f"""(b l s : Real) (hl : 0 < l) (hs : 0 < s) :
    (1-(b+l)/100) - (1-b/100) = {expr} := by
  field_simp
  <;> ring""",
            'chord_penalty':f"""(l s : Real) (hl : 0 < l) (hs : 0 < s) :
    {expr} < 0 := by
  apply div_neg_of_neg_of_pos
  · nlinarith
  · positivity"""}
    else:
        raise ValueError('No reference law.')
    code=HEADER+''.join(f'\ntheorem {key} {body}\n#print axioms {key}\n' for key,body in claims.items())
    return code.replace(' != ',' ≠ '),list(claims)


def prepare(agenda):
    rows={}
    files={}
    for job in agenda['jobs']:
        p=job['plan']
        if p['kind']!='equation':
            continue
        name=job['name']
        if name in rows or name!=p['name'] or lab.digest(p)!=job['id']:
            raise ValueError('Mismatched equation commitment.')
        leader=p['search']['leaders'][0]
        row=rows[name]=dict(job=job['id'],modelSHA256=lab.digest(leader['model']),
                            scope=SCOPES.get(name,'Empirical association. No supported analytical reference law.'))
        if job['state']!='Recorded' or 'error' in job['result']:
            row.update(status='incomplete')
        elif name not in SCOPES:
            row.update(status='empirical only')
        elif job['result']['verdict']!='Matches within tolerance':
            row.update(status='numerical mismatch')
        else:
            try:
                code,claims=generate(name,leader['model'])
            except ValueError as exc:
                row.update(status='unsupported',reason=str(exc))
                continue
            labels=['n','h'] if name=='thermal' else ['S','L']
            if p['labels']!=labels or leader['equation']!=equation_search.equation(leader['model'],labels):
                raise ValueError('Equation display or variables changed.')
            files[name]=code
            row.update(status='unavailable',claims=claims,sha256=sha256(code.encode()).hexdigest())
    return rows,files


def build(agenda):
    rows,files=prepare(agenda)
    try:
        env=lean.environment() if files else None
    except (OSError,subprocess.SubprocessError):
        env=None
    if env:
        for name,code in files.items():
            row=rows[name]
            try:
                axioms,log=lean.compile_claims(code,row['claims'])
            except (OSError,subprocess.SubprocessError):
                continue
            if axioms is None:
                row.update(status='failed',log=log[:2500])
            else:
                row.update(status='checked',axioms=axioms)
    return dict(environment=env,modules=rows),files


def validate(agenda,read):
    report=agenda['equationProofs']
    rows,files=prepare(agenda)
    if set(report['modules'])!=set(rows):
        raise ValueError('Equation proof coverage mismatch.')
    for name,expected in rows.items():
        row=report['modules'][name]
        if name not in files:
            if row!=expected:
                raise ValueError('Unsupported equation presented as verified.')
            continue
        if read('proofs/equation_'+name+'.lean')!=files[name].encode():
            raise ValueError('Equation proof source mismatch.')
        if row['status'] not in ('unavailable','checked','failed') or any(
                row.get(k)!=v for k,v in expected.items() if k!='status'):
            raise ValueError('Equation proof metadata mismatch.')
        if row['status']=='checked':
            axioms=row['axioms']
            if (not report['environment'] or set(axioms)!=set(expected['claims']) or
                    any(not set(a)<=lean.ALLOWED for a in axioms.values())):
                raise ValueError('Equation proof axiom audit failed.')


def replay(folder):
    import director
    agenda=json.loads((folder/'director.json').read_bytes())
    commitments=json.loads((folder/'challenges.json').read_bytes())
    if (director.identity(agenda)!=commitments['directorSHA256'] or
            lab.digest(agenda['equationProofs'])!=commitments['equationProofSHA256']):
        raise ValueError('Changed equation evidence.')
    validate(agenda,lambda path:(folder/path).read_bytes())
    result,files=build(agenda)
    for name,row in result['modules'].items():
        print(name,row['status'])
    if result['environment']!=agenda['equationProofs']['environment']:
        print('Toolchain mismatch. Recorded',agenda['equationProofs']['environment'],'Current',result['environment'])
    return bool(files) and result==agenda['equationProofs'] and all(
        result['modules'][name]['status']=='checked' for name in files)


def panel(report):
    if not report['modules']:
        return ''
    out=['<h3>Formal equation checks</h3><p>Lean checks the algebra under the stated model assumptions. '
         'It does not verify physical performance, the simulation implementation or originality.</p>']
    for name,row in report['modules'].items():
        out.append('<details><summary>'+escape(name.title())+' / '+escape(row['status'])+'</summary><p>'+
                   escape(row['scope'])+'</p>')
        if row.get('claims'):
            out.append('<p>Claims / '+escape(', '.join(row['claims']))+'</p>')
        if row.get('axioms'):
            out.append('<p>Audited axioms / '+escape(', '.join(sorted(set().union(*row['axioms'].values()))))+'</p>')
        if row.get('reason'):
            out.append('<p>'+escape(row['reason'])+'</p>')
        out.append('</details>')
    return ''.join(out)


if __name__=='__main__':
    sys.exit(0 if replay(Path(__file__).resolve().parent) else 1)
