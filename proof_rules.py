# Universal model lemmas, independent of any one ranked design.
REPORT_MODELS = {
 'shape': ('Euler and double edge incidence imply the handle count identity for a connected closed orientable triangulation',
    '(v e f g : Nat) (h : v + f + 2*g = e + 2) (t : 3*f = 2*e) : 2*v + 4*g = f + 4'),
 'wise': ('Shifting both observation times by the same epoch preserves elapsed time in integer ticks',
    '(a b epoch : Int) : (b - epoch) - (a - epoch) = b - a'),
 'tess': ('With positive duration shorter than the period, consecutive transit windows are disjoint in integer ticks',
    '(start duration period : Int) (hd : 0 < duration) (hp : duration < period) : start + duration < start + period'),
 'galaxy': ('Adding a positive feature vote preserves the upper bound of one on the vote fraction',
    '(yes total : Nat) (h : yes <= total) : yes + 1 <= total + 1'),
 'roman': ('Two strictly closest sources in a list of integer distances must have the same index',
    '(d : Nat -> Nat) (i j : Nat) (a : ∀ k, k ≠ i -> d i < d k) (b : ∀ k, k ≠ j -> d j < d k) : i = j'),
 'red': ('Common positive scaling preserves the two-band flux ratio by cross multiplication in integer units',
    '(a b scale : Nat) (ha : 0 < a) (hs : 0 < scale) : 0 < a * scale ∧ (b * scale) * a = b * (a * scale)')
}

REPORT_TACTICS = {
 'roman':'by_contra h\n  exact Nat.lt_asymm (a j (Ne.symm h)) (b i h)',
 'red':'exact ⟨Nat.mul_pos ha hs, by rw [Nat.mul_assoc, Nat.mul_comm scale a]⟩',
}

MODELS = {
 'color': ('Linear cone response stays within the input bound (thousandths)',
    '(r g b m : Nat) (hr : r <= m) (hg : g <= m) (hb : b <= m) :\n'
    '    314*r + 640*g + 46*b <= 1000*m'),
 'water': ('One capped routing step cannot increase inflow plus rain (integer units)',
    '(flow rain cap rate : Nat) (h : rate <= 100) :\n'
    '    min (flow + rain) cap * rate <= (flow + rain) * 100'),
 'thermal': ('Base plus twelve fins of height at most nine occupy at most 120 cells',
    '(hs : List Nat) (n : hs.length = 12) (h : forall x, x \u2208 hs -> x <= 9) :\n'
    '    12 + hs.sum <= 120'),
 'network': ('A site with more distinct neighbors than failures retains a neighbor',
    '(degree failed lost : Nat) (h : failed < degree) (k : lost <= failed) :\n'
    '    0 < degree - lost'),
 'lattice': ('The worse of two positive load compliances bounds both (scaled units)',
    '(a b length : Nat) : length * a <= length * max a b /\\ length * b <= length * max a b'),
 'acoustic': ('Nonnegative conductance bounds reflected power by incident power (scaled impedance ratio)',
    '(g y : Int) (h : 0 <= g) :\n'
    '    (1-g)*(1-g) + y*y <= (1+g)*(1+g) + y*y'),
 'emergence': ('An empty neighborhood stays empty forever under a zero-birth-free uniform update',
    '(step : Bool -> Bool) (h : step false = false) (n : Nat) :\n'
    '    Nat.rec false (fun _ x => step x) n = false')
}
SPECIAL = {
 'water':'exact Nat.mul_le_mul (min_le_left _ _) h',
 'lattice':'exact And.intro (Nat.mul_le_mul_left _ (le_max_left _ _)) (Nat.mul_le_mul_left _ (le_max_right _ _))',
 'emergence':'induction n with\n  | zero => rfl\n  | succ n ih => simp [ih, h]',
 'thermal':'''have bound : forall xs : List Nat, (forall x, x \u2208 xs -> x <= 9) -> xs.sum <= 9 * xs.length := by
    intro xs
    induction xs with
    | nil => simp
    | cons x xs ih =>
      intro hx
      have a := hx x (by simp)
      have b := ih (fun y hy => hx y (by simp [hy]))
      simp only [List.sum_cons, List.length_cons]
      omega
  have := bound hs h
  omega''',
 'acoustic':'simp only [Int.sub_mul, Int.mul_sub, Int.add_mul, Int.mul_add, Int.one_mul, Int.mul_one]\n  omega'
}
