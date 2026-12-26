-- Faces count transitions. Contacts count adjacent occupied pairs along a ray.
def occupied (r : List Bool) : Nat := (r.filter id).length

def links : Bool -> List Bool -> Nat
  | _, [] => 0
  | p, b :: bs => bit (p && b) + links b bs

theorem occupiedSplit (r : List Bool) (p : Bool) :
    occupied r = runs p r + links p r := by
  induction r generalizing p with
  | nil => simp [occupied, runs, links]
  | cons b bs ih =>
    have h := ih b
    rw [runs, links]
    cases b <;> cases p <;> simp [occupied, bit] at * <;> omega

def contacts := total (links false)

theorem contactCount (rs : Rays) :
    area rs + 2 * contacts rs = 2 * total occupied rs := by
  induction rs with
  | nil => rfl
  | cons r rs ih =>
    have h := boundaries r false
    have v := occupiedSplit r false
    simp only [area, contacts, total, List.map_cons, List.sum_cons] at *
    simp only [bit, Bool.false_eq_true, if_false] at h
    omega
