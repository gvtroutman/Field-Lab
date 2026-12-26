"""Conditional Lean proofs for the selected Phase 35 expansion rules."""
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import subprocess
import sys

from cross_lab import digest
from equation_proofs import HEADER
import proof_bundle as lean


THERMAL = r"""
section Layers
variable {X Y : Type}
variable (A : (X → ℝ) → X → ℝ) (B : (Y → ℝ) → X → ℝ)
variable (C : (X → ℝ) → Y → ℝ) (D R : (Y → ℝ) → Y → ℝ)

theorem layer_elimination (left : ∀ y, R (D y) = y) (right : ∀ z, D (R z) = z)
    (x f : X → ℝ) (y : Y → ℝ) :
    (A x - B y = f ∧ D y = C x) ↔
    (A x - B (R (C x)) = f ∧ y = R (C x)) := by
  constructor
  · rintro ⟨hx, hy⟩
    have e : R (C x) = y := by rw [← hy, left]
    exact ⟨by rw [e, hx], e.symm⟩
  · rintro ⟨hx, rfl⟩
    exact ⟨hx, right _⟩

theorem layer_positive (right : ∀ z, D (R z) = z)
    (p : (X → ℝ) → (X → ℝ) → ℝ) (q : (Y → ℝ) → (Y → ℝ) → ℝ)
    (zero : ∀ y, q y 0 = 0)
    (energy : ∀ x y, x ≠ 0 → 0 < p x (A x - B y) + q y (D y - C x))
    (x : X → ℝ) (hx : x ≠ 0) :
    0 < p x (A x - B (R (C x))) := by
  have h := energy x (R (C x)) hx
  rw [right, sub_self, zero, add_zero] at h
  exact h

theorem layer_gain (w n k h t : ℝ) (hw : 0 < w) (hn : 0 ≤ n) :
    0 < (k-t+(w-k)*h)/(w+n)-h ↔ t < k-(k+n)*h := by
  rw [sub_pos, lt_div_iff₀ (by positivity : 0 < w+n)]
  constructor <;> intro hyp <;> nlinarith
end Layers
"""


NETWORK = r"""
def orderedPairs (n : Nat) := n*(n-1)

theorem bridge_pairs (a b : Nat) :
    orderedPairs (a+b) = orderedPairs a + orderedPairs b + 2*(a*b) := by
  have aux : ∀ n : Nat, orderedPairs n + n = n*n := by
    intro n
    cases n with
    | zero => rfl
    | succ n => simp [orderedPairs]; ring
  have h : (a+b)*(a+b) = a*a + b*b + 2*(a*b) := by ring
  have ha := aux a
  have hb := aux b
  have hab := aux (a+b)
  omega

def pairTotal : List Nat → Nat
  | [] => 0
  | a :: xs => orderedPairs a + pairTotal xs

theorem pair_permutation {xs ys : List Nat} (perm : xs.Perm ys) :
    pairTotal xs = pairTotal ys := by
  induction perm with
  | nil => rfl
  | cons a _ ih => simp only [pairTotal, ih]
  | swap a b l => simp only [pairTotal]; omega
  | trans _ _ h1 h2 => exact h1.trans h2

inductive BridgeTrace : List Nat → List Nat → Nat → Prop where
  | start (xs) : BridgeTrace xs xs 0
  | merge {xs ys rest : List Nat} {a b gain : Nat} :
      BridgeTrace xs ys gain → ys.Perm (a :: b :: rest) →
      BridgeTrace xs ((a+b) :: rest) (gain+a*b)

theorem bridge_accounting {xs ys : List Nat} {gain : Nat} (trace : BridgeTrace xs ys gain) :
    pairTotal ys = pairTotal xs + 2*gain := by
  induction trace with
  | start => simp
  | merge _ perm ih =>
    rw [pair_permutation perm] at ih
    simp only [pairTotal] at ih
    rw [pairTotal, bridge_pairs]
    omega

theorem bridge_threshold (g trials pairs length : ℝ)
    (ht : 0 < trials) (hp : 0 < pairs) :
    0 < g/(trials*pairs) - length/100 ↔ length*(trials*pairs) < 100*g := by
  rw [sub_pos, div_lt_div_iff₀ (by norm_num : (0:ℝ) < 100) (by positivity : 0 < trials*pairs)]
  constructor <;> intro hyp <;> nlinarith
"""

TEMPLATES = {
    ('thermal','layers'):(THERMAL,{
        'layer_elimination':('Eliminating an upper layer preserves both balance equations when its temperature is reconstructed.',
                             'The upper balance operator D has a two-sided inverse R. The upper equation is D y = C x with no extra heat source.'),
        'layer_positive':('The reduced balance has positive energy at every nonzero lower temperature vector.',
                          'The joint energy is positive whenever the lower vector is nonzero. The upper inverse is a right inverse and zero residual contributes zero energy.'),
        'layer_gain':('The score beats the flat base exactly when the bottom temperature sum t is below k - (k + n) h.',
                      'Use the normalized unit-link score. Width w is positive, total cell count n is nonnegative and k is the occupied column count.'),
    }),
    ('network','components'):(NETWORK,{
        'bridge_pairs':('Merging components of sizes a and b restores a times b unordered pairs.',
                        'Component sizes are natural numbers. The proof counts both directions for each distinct pair.'),
        'pair_permutation':('Reordering component sizes preserves the connected pair total.',
                            'The lists contain the same component sizes with multiplicities.'),
        'bridge_accounting':('After any finite merge trace, the increase in ordered connected pairs is twice the accumulated gain.',
                             'Each recorded merge combines two distinct component entries. Internal and failed links must be skipped.'),
        'bridge_threshold':('The score improves exactly when 100 times the accumulated restored pairs exceeds length times outage count times surviving pairs per outage.',
                            'Outages have equal weight with a positive count and a fixed positive pair denominator. Extra length costs 0.01 per unit.'),
    }),
}
LIMIT = ('Conditional mathematics only. The proofs do not verify Python execution, floating-point accuracy, '
         'physical validity or originality.')


def prepare(agenda):
    modules,files = {},{}
    for exp in agenda['expansion']['experiments']:
        p,r = exp['plan'],exp['result']
        name = p['module']
        if name in modules or exp['id']!=digest(p):
            raise ValueError('Duplicate or changed expansion plan.')
        row = modules[name] = dict(plan=exp['id'],result=digest(r),rule=p['selected'],simulation=r['verdict'])
        template = TEMPLATES.get((name,p['selected']))
        if not template or r['verdict']!='Supported on sampled simulations':
            row.update(status='ineligible')
            continue
        body,claims = template
        key = 'expansion_'+name
        code = (HEADER+'-- Expansion plan '+exp['id']+'\n'+body+
                ''.join('#print axioms '+claim+'\n' for claim in claims))
        files[key] = code
        row.update(status='unavailable',file='proofs/'+key+'.lean',sha256=sha256(code.encode()).hexdigest(),
                   claims={k:dict(statement=v[0],assumptions=v[1]) for k,v in claims.items()})
    return modules,files


def build(agenda):
    modules,files = prepare(agenda)
    return compile_modules(modules,files,'expansion_')


def compile_modules(modules,files,prefix):
    try:
        env = lean.environment() if files else None
    except (OSError,subprocess.SubprocessError):
        env = None
    if env:
        for name,row in modules.items():
            if 'file' not in row:
                continue
            try:
                axioms,log = lean.compile_claims(files[prefix+name],list(row['claims']))
            except (OSError,subprocess.SubprocessError):
                continue
            if axioms is None:
                row.update(status='unproved',log=log[:2000])
            else:
                row.update(status='checked',axioms=axioms)
    return dict(modules=modules,environment=env),files


def validate(agenda,read):
    expected,files = prepare(agenda)
    validate_modules(expected,files,agenda['expansionProofs'],read,'expansion_')


def validate_modules(expected,files,report,read,prefix):
    if set(report['modules'])!=set(expected):
        raise ValueError('Expansion proof coverage mismatch.')
    for name,base in expected.items():
        row = report['modules'][name]
        if 'file' in base:
            if read(base['file'])!=files[prefix+name].encode():
                raise ValueError('Expansion proof source mismatch.')
            if row['status']=='checked':
                axioms = row['axioms']
                if (not report['environment'] or set(axioms)!=set(base['claims']) or
                        any(not isinstance(v,list) or not set(v)<=lean.ALLOWED for v in axioms.values())):
                    raise ValueError('Expansion proof axiom audit failed.')
                base.update(status='checked',axioms=axioms)
            elif row['status']=='unproved' and report['environment']:
                base.update(status='unproved',log=row['log'])
        if row!=base:
            raise ValueError('Expansion proof metadata mismatch.')


def panel(report):
    count = sum(len(r['claims']) for r in report['modules'].values() if r['status']=='checked')
    out = [f'<h2>Mathematical proofs for expanded models</h2><p>{count} Lean theorems checked. {LIMIT}</p>']
    if report['environment']:
        out.append('<p>'+escape(report['environment']['lean'])+'</p>')
    for name,row in report['modules'].items():
        out.append('<h3>'+escape(name.title()+' / '+row['rule'])+'</h3><p>Simulation &middot; '+
                   escape(row['simulation'])+'<br>Lean &middot; '+escape(row['status'])+'</p>')
        for claim,c in row.get('claims',{}).items():
            out.append('<details><summary>'+escape(c['statement'])+'</summary><p><b>Assumptions</b> &middot; '+
                       escape(c['assumptions'])+'</p><p><code>'+escape(row['file']+' / '+claim)+'</code></p>')
            if row['status']=='checked':
                out.append('<p>Audited axioms &middot; '+escape(', '.join(row['axioms'][claim]) or 'none')+'</p>')
            out.append('</details>')
        if row.get('log'):
            out.append('<pre>'+escape(row['log'])+'</pre>')
    return ''.join(out)


def page(report):
    return ('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            '<title>qwxrk lab | Expansion proofs</title><style>body{max-width:56rem;margin:3rem auto;padding:0 1rem;'
            'font:16px/1.55 system-ui;color:#193533;background:#f5f8f7;overflow-wrap:anywhere}'
            'details{background:white;padding:1rem;margin:.6rem 0;border:1px solid #cfdfda;border-radius:10px}'
            'summary,h3{color:#086a5e}summary{cursor:pointer;font-weight:600}pre{white-space:pre-wrap}'
            '</style>qwxrk lab &middot; Phase 36'+panel(report))


def replay(folder):
    import theory_expansion
    def read(name):
        return json.loads((folder/(name+'.json')).read_bytes())
    agenda,commitments = read('director'),read('challenges')
    archived = agenda['expansionProofs']
    if (digest(agenda['expansion'])!=commitments['expansionSHA256'] or
            digest(archived)!=commitments['expansionProofSHA256'] or
            read('expansion_proofs')!=archived or read('expansion')!=agenda['expansion']):
        raise ValueError('Expansion evidence changed.')
    theory_expansion.validate(agenda)
    validate(agenda,lambda path:(folder/path).read_bytes())
    fresh,files = build(agenda)
    for name,row in fresh['modules'].items():
        print(name,row['status'])
    if fresh['environment']!=archived['environment']:
        print('Toolchain mismatch. Recorded',archived['environment'],'Current',fresh['environment'])
    return bool(files) and fresh==archived and all(row['status']=='checked' for row in fresh['modules'].values())


if __name__=='__main__':
    sys.exit(0 if replay(Path(__file__).resolve().parent) else 1)
