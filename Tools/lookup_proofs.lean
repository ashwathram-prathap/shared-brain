/- Model of the two parts of Tools/lookup that must not be wrong.
   1. Cutting a file into entries loses, repeats and reorders nothing.
   2. A public lookup can only print entries that are both listed and name nobody,
      whatever the ranking or formatting step selects.
   Tools/test_lookup.py checks that the Python matches this model. -/

/-- Cut `lines` before every line where the flag is true. -/
def chunks {α : Type} : List (Bool × α) → List (List α)
  | [] => []
  | (_, x) :: rest =>
    match rest, chunks rest with
    | (false, _) :: _, c :: cs => (x :: c) :: cs
    | _, cs => [x] :: cs

theorem chunks_lossless {α : Type} (l : List (Bool × α)) :
    (chunks l).flatten = l.map Prod.snd := by
  induction l with
  | nil => rfl
  | cons h t ih =>
    obtain ⟨b, x⟩ := h
    simp only [chunks]
    split
    · rename_i c cs _ hc
      rw [hc] at ih
      simp_all
    · simp [ih]

structure Entry where
  listed : Bool   -- its file or section is on the public list
  named : Bool    -- it matches the never-public pattern
  body : String

def isPublic (e : Entry) : Bool := e.listed && !e.named

/-- `select` stands for search, get, map and corrections. They only pick from the pool. -/
theorem public_only (all : List Entry) (select : List Entry → List Entry)
    (picks_from_pool : ∀ pool e, e ∈ select pool → e ∈ pool)
    (e : Entry) (h : e ∈ select (all.filter isPublic)) :
    e.listed = true ∧ e.named = false := by
  have h' := picks_from_pool _ _ h
  simp [isPublic] at h'
  exact h'.2

-- Every boundary pattern up to 10 lines, printed for the comparison with the Python.
def patterns : Nat → List (List Bool)
  | 0 => [[]]
  | n + 1 => (patterns n).flatMap fun p => [true :: p, false :: p]

def shape (p : List Bool) : String :=
  let lines := p.zip (List.range p.length)
  ";".intercalate ((chunks lines).map fun c => ",".intercalate (c.map toString))

#eval do
  for n in [1, 2, 3, 4, 5, 6, 7, 8, 9, 10] do
    for p in patterns n do
      IO.println s!"{String.ofList (p.map fun (b : Bool) => if b then '1' else '0')} {shape p}"

#print axioms chunks_lossless
#print axioms public_only

-- The task guide partitions ranked matches before any preview limit.
theorem accounted {α : Type} (xs : List α) (fix : α → Bool) (n : Nat) :
    (xs.filter fix).length + ((xs.filter (fun x => !fix x)).take n).length +
    ((xs.filter (fun x => !fix x)).drop n).length = xs.length := by
  have h : (xs.filter fix).length + (xs.filter (fun x => !fix x)).length = xs.length := by
    induction xs with
    | nil => rfl
    | cons a t ih =>
      cases ha : fix a <;> simp [List.filter, ha] <;> omega
  simp only [List.length_take, List.length_drop]
  omega

theorem guarded (listed named hidden : Bool)
    (ok : (listed && !hidden && !named) = true) :
    listed = true ∧ hidden = false ∧ named = false := by
  simp_all
#print axioms accounted
#print axioms guarded
