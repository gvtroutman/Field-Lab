"""Supporting Lean proofs for assumptions identified in expansion proofs."""
from pathlib import Path
import json
import sys
from html import escape
from hashlib import sha256
from cross_lab import digest
import expansion_proofs as base

THERMAL = r"""
section Grounded
variable {Y E : Type} [Fintype Y] [Fintype E]
variable (D : (Y → ℝ) →ₗ[ℝ] (Y → ℝ))
variable (w : E → ℝ) (drop : E → (Y → ℝ) → ℝ)
variable (hw : ∀ e, 0 ≤ w e)
variable (balance : ∀ y, ∑ i, y i * D y i =
    (∑ i, y i ^ 2) + ∑ e, w e * (drop e y)^2)
include hw balance

theorem grounded_positive (y : Y → ℝ) (hy : y ≠ 0) :
    0 < ∑ i, y i * D y i := by
  rw [balance]
  have h : ∃ i, y i ≠ 0 := by
    by_contra! bad
    exact hy (funext bad)
  obtain ⟨i, hi⟩ := h
  exact add_pos_of_pos_of_nonneg
    (Finset.sum_pos' (fun j _ => sq_nonneg (y j))
      ⟨i, Finset.mem_univ _, sq_pos_of_ne_zero hi⟩)
    (Finset.sum_nonneg (fun e _ => mul_nonneg (hw e) (sq_nonneg _)))

theorem grounded_inverse :
    ∃ R : (Y → ℝ) → Y → ℝ, (∀ y, R (D y) = y) ∧ (∀ z, D (R z) = z) := by
  have inj : Function.Injective D := by
    intro x y h
    by_contra ne
    have pos := grounded_positive D w drop hw balance (x-y) (sub_ne_zero.mpr ne)
    rw [map_sub, h, sub_self] at pos
    simp at pos
  obtain ⟨R, left, right⟩ := Function.bijective_iff_has_inverse.mp
    (show Function.Bijective D from ⟨inj, LinearMap.surjective_of_injective inj⟩)
  exact ⟨R, left, right⟩

theorem grounded_elimination {X : Type}
    (A : (X → ℝ) → X → ℝ) (B : (Y → ℝ) → X → ℝ) (C : (X → ℝ) → Y → ℝ) :
    ∃ R : (Y → ℝ) → Y → ℝ, ∀ x f y,
      (A x - B y = f ∧ D y = C x) ↔ (A x - B (R (C x)) = f ∧ y = R (C x)) := by
  obtain ⟨R, left, right⟩ := grounded_inverse D w drop hw balance
  exact ⟨R, layer_elimination A B C D R left right⟩
end Grounded

section Conductance
variable {Y E : Type} [Fintype Y] [Fintype E]
variable (D : (Y → ℝ) →ₗ[ℝ] (Y → ℝ)) (w : E → ℝ) (b : E → Y → ℝ)
variable (assembly : ∀ y i, D y i = y i + ∑ e, b e i * (w e * (∑ j, b e j * y j)))
include assembly

theorem conductance_energy (y : Y → ℝ) :
    ∑ i, y i * D y i = (∑ i, y i ^ 2) + ∑ e, w e * (∑ j, b e j * y j)^2 := by
  have aux (i : Y) : y i * D y i = y i ^ 2 + ∑ e, (b e i * y i) * (w e * (∑ j, b e j * y j)) := by
    rw [assembly, mul_add, Finset.mul_sum, sq]
    congr 1
    apply Finset.sum_congr rfl
    intro e _
    ring
  simp only [aux, Finset.sum_add_distrib]
  congr 1
  rw [Finset.sum_comm]
  apply Finset.sum_congr rfl
  intro e _
  rw [← Finset.sum_mul]
  ring

theorem conductance_inverse (hw : ∀ e, 0 ≤ w e) :
    ∃ R : (Y → ℝ) → Y → ℝ, (∀ y, R (D y) = y) ∧ (∀ z, D (R z) = z) :=
  grounded_inverse D w (fun e y => ∑ j, b e j * y j) hw (conductance_energy D w b assembly)
end Conductance
"""

NETWORK = r"""
section Chords
variable {V : Type}

def joinLabels (l : V → Nat) (e : V × V) (x : V) : Nat :=
  if l x = l e.2 then l e.1 else l x

def linked (l : V → Nat) (es : List (V × V)) (x y : V) : Prop :=
  ∀ R : V → V → Prop, Equivalence R → (∀ u v, l u = l v → R u v) →
    (∀ e ∈ es, R e.1 e.2) → R x y

theorem chord_connectivity (es : List (V × V)) (l : V → Nat) (x y : V) :
    es.foldl joinLabels l x = es.foldl joinLabels l y ↔ linked l es x y := by
  induction es generalizing l with
  | nil =>
    constructor
    · exact fun h _ _ initial _ => initial x y h
    · exact fun h => h (fun u v => l u = l v)
        ⟨fun _ => rfl, Eq.symm, Eq.trans⟩ (fun _ _ h => h) (by simp)
  | cons e es ih =>
    rw [List.foldl_cons, ih]
    constructor
    · intro h R eqv initial edges
      apply h R eqv _ (fun f hf => edges f (List.mem_cons_of_mem _ hf))
      intro u v huv
      have he := edges e (by simp)
      simp only [joinLabels] at huv
      split_ifs at huv with hu hv hv
      · exact eqv.trans (initial u e.2 hu) (eqv.symm (initial v e.2 hv))
      · exact eqv.trans (initial u e.2 hu) (eqv.trans (eqv.symm he) (initial e.1 v huv))
      · exact eqv.trans (initial u e.1 huv) (eqv.trans he (eqv.symm (initial v e.2 hv)))
      · exact initial u v huv
    · intro h R eqv initial edges
      apply h R eqv
      · intro u v huv
        apply initial
        simp [joinLabels, huv]
      · intro f hf
        rcases List.mem_cons.mp hf with rfl | tail
        · apply initial
          simp [joinLabels]
        · exact edges f tail

def hits (l : V → Nat) (a : Nat) : List V → Nat
  | [] => 0
  | x :: xs => (if l x = a then 1 else 0) + hits l a xs

def total (l : V → Nat) (ys : List V) : List V → Nat
  | [] => 0
  | x :: xs => hits l (l x) ys + total l ys xs

theorem row_change (l : V → Nat) (e : V × V) (ne : l e.1 ≠ l e.2) (x : V) (ys : List V) :
    hits (joinLabels l e) (joinLabels l e x) ys =
      hits l (l x) ys + (if l x = l e.1 then hits l (l e.2) ys else 0)
        + (if l x = l e.2 then hits l (l e.1) ys else 0) := by
  induction ys with
  | nil => simp [hits]
  | cons y ys ih =>
    simp only [hits, ih]
    simp only [joinLabels]
    split_ifs <;> omega

theorem total_change (l : V → Nat) (e : V × V) (ne : l e.1 ≠ l e.2) (ys xs : List V) :
    total (joinLabels l e) ys xs = total l ys xs +
      hits l (l e.1) xs * hits l (l e.2) ys + hits l (l e.2) xs * hits l (l e.1) ys := by
  induction xs with
  | nil => simp [total, hits]
  | cons x xs ih =>
    simp only [total, ih, row_change l e ne, hits]
    split_ifs <;> ring

def restored (vs : List V) (l : V → Nat) : List (V × V) → Nat
  | [] => 0
  | e :: es => (if l e.1 = l e.2 then 0 else hits l (l e.1) vs * hits l (l e.2) vs)
      + restored vs (joinLabels l e) es

theorem chord_accounting (vs : List V) (es : List (V × V)) (l : V → Nat) :
    total (es.foldl joinLabels l) vs vs = total l vs vs + 2 * restored vs l es := by
  induction es generalizing l with
  | nil => simp [restored]
  | cons e es ih =>
    rw [List.foldl_cons, ih, restored]
    by_cases h : l e.1 = l e.2
    · have same : joinLabels l e = l := by
        funext x
        simp [joinLabels, h]
        exact Eq.symm
      simp [same, h]
    · rw [if_neg h, total_change l e h]
      ring
end Chords
"""


SUPPORT = {
    'thermal':dict(
        target='layer_elimination',body=THERMAL,
        assumptions='Finite real linear layer with a unit link below each cell and nonnegative weighted conductance terms.',
        remaining='Verify the assembly or energy identity for each concrete reduced block, including floating-point solves. Joint positivity in layer_positive remains conditional.',
        claims={
            'conductance_energy':'The grounded conductance assembly has a sum-of-squares energy identity.',
            'grounded_positive':'That energy is strictly positive for every nonzero vector.',
            'grounded_inverse':'A finite linear operator with this energy identity has a two-sided inverse.',
            'conductance_inverse':'The assembled operator therefore has a two-sided inverse.',
            'grounded_elimination':'The Phase 36 elimination equivalence follows without assuming an inverse separately.',
        }),
    'network':dict(
        target='bridge_accounting',body=NETWORK,
        assumptions='Initial labels describe the surviving ring arcs. Use a complete list of distinct surviving sites and chords with surviving endpoints.',
        remaining='Verify outage filtering, initial arc labels, and correspondence of the Python size cache and loop to the formal algorithm.',
        claims={
            'chord_connectivity':'Final label equality is exactly the least equivalence relation containing the initial components and surviving chords.',
            'row_change':'A merged site gains just the sites in the other component.',
            'total_change':'A cross-component merge adds twice the product of the two populations in ordered pairs.',
            'chord_accounting':'Over any finite chord list, including repeated and internal links, the increase in ordered pairs equals twice the accumulated gain.',
        }),
}


def prepare(agenda):
    modules,files = {},{}
    for name,parent in agenda['expansionProofs']['modules'].items():
        spec = SUPPORT.get(name)
        row = modules[name] = dict(parent=digest(parent),status='ineligible')
        if not spec or parent['status']!='checked':
            continue
        target = spec['target']
        if target not in parent['claims']:
            raise ValueError('Missing parent theorem.')
        source = base.TEMPLATES[name,parent['rule']][0]
        key = 'completion_'+name
        imports = 'import Mathlib.LinearAlgebra.FiniteDimensional.Basic\n' if name=='thermal' else ''
        code = (imports+base.HEADER+'-- Parent proof '+row['parent']+'\n'+source+spec['body']+
                ''.join('#print axioms '+claim+'\n' for claim in spec['claims']))
        files[key] = code
        row.update(status='unavailable',file='proofs/'+key+'.lean',sha256=sha256(code.encode()).hexdigest(),
                   target=target,original=parent['claims'][target]['assumptions'],
                   assumptions=spec['assumptions'],remaining=spec['remaining'],claims=spec['claims'].copy())
    return modules,files


def build(agenda):
    modules,files = prepare(agenda)
    return base.compile_modules(modules,files,'completion_')


def validate(agenda,read):
    modules,files = prepare(agenda)
    base.validate_modules(modules,files,agenda['proofCompletion'],read,'completion_')


def panel(report):
    count = sum(len(r['claims']) for r in report['modules'].values() if r['status']=='checked')
    out = ['<h2>Proof completion</h2>',f'<p>{count} supporting theorems checked. Each result applies under the listed assumptions. '
           'No physical measurements or software certification are implied.</p>']
    for name,row in report['modules'].items():
        out.append('<h3>'+escape(name.title()+' / '+row['status'])+'</h3>')
        if row['status']=='ineligible':
            out.append('<p>No eligible checked parent theorem.</p>')
            continue
        out.append('<p><b>Parent theorem</b> &middot; '+escape(row['target'])+'<br>'+escape(row['original'])+'</p>'
                   '<p><b>Supporting assumptions</b> &middot; '+escape(row['assumptions'])+'</p>')
        for claim,statement in row['claims'].items():
            out.append('<details><summary>'+escape(statement)+'</summary><p>'+escape(row['file']+' / '+claim)+'</p>')
            if row['status']=='checked':
                out.append('<p>Audited axioms &middot; '+escape(', '.join(row['axioms'][claim]) or 'none')+'</p>')
            out.append('</details>')
        out.append('<p><b>Still open</b> &middot; '+escape(row['remaining'])+'</p>')
        if row.get('log'):
            out.append('<pre>'+escape(row['log'])+'</pre>')
    return ''.join(out)


def page(report):
    return ('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            '<title>qwxrk lab | Proof completion</title><style>body{max-width:56rem;margin:3rem auto;padding:0 1rem;'
            'font:16px/1.55 system-ui;color:#193533;background:#f5f8f7;overflow-wrap:anywhere}'
            'details{background:white;padding:1rem;margin:.6rem 0;border:1px solid #cfdfda;border-radius:10px}'
            'summary,h3{color:#086a5e}summary{cursor:pointer;font-weight:600}pre{white-space:pre-wrap}'
            '</style>qwxrk lab &middot; Phase 37'+panel(report))


def replay(folder):
    if not base.replay(folder):
        return False
    def read(name):
        return json.loads((folder/(name+'.json')).read_bytes())
    agenda = read('director')
    report = agenda['proofCompletion']
    if digest(report)!=read('challenges')['proofCompletionSHA256'] or report!=read('proof_completion'):
        raise ValueError('Changed proof completion evidence.')
    validate(agenda,lambda path:(folder/path).read_bytes())
    fresh,files = build(agenda)
    for name,row in fresh['modules'].items():
        print(name,'supporting proofs',row['status'])
    return bool(files) and fresh==report and all(r['status']=='checked' for r in fresh['modules'].values())


if __name__=='__main__':
    sys.exit(0 if replay(Path(__file__).resolve().parent) else 1)
