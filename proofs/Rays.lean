-- Each ray starts and ends outside. Faces count changes, runs count entries.
def bit (b : Bool) : Nat := if b then 1 else 0

def faces : Bool -> List Bool -> Nat
  | prev, [] => bit prev
  | prev, b :: bs => bit (prev != b) + faces b bs

def runs : Bool -> List Bool -> Nat
  | _, [] => 0
  | prev, b :: bs => bit (!prev && b) + runs b bs

def pixel (r : List Bool) : Nat := bit (r.any id)
def gaps (r : List Bool) : Nat := runs false r - 1

theorem boundaries (r : List Bool) (p : Bool) :
    faces p r = 2 * runs p r + bit p := by
  induction r generalizing p with
  | nil => simp [faces, runs]
  | cons b bs ih =>
    rw [faces, runs, ih]
    cases p <;> cases b <;> simp [bit] <;> omega

theorem visibility (r : List Bool) :
    runs false r = pixel r + gaps r := by
  unfold gaps pixel
  induction r with
  | nil => decide
  | cons b bs ih =>
    cases b <;> simp [runs, bit, List.any_cons] at * <;> omega

abbrev Rays := List (List Bool)
def total (f : List Bool -> Nat) (rs : Rays) : Nat := (rs.map f).sum
def area := total (faces false)
def footprint := total pixel
def extra := total gaps

theorem rayIdentity (rs : Rays) : area rs = 2 * footprint rs + 2 * extra rs := by
  induction rs with
  | nil => rfl
  | cons r rs ih =>
    have h := boundaries r false
    have v := visibility r
    simp only [area, footprint, extra, total, List.map_cons, List.sum_cons] at *
    simp only [bit, Bool.false_eq_true, if_false] at h
    omega
#print axioms rayIdentity
