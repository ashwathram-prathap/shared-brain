/-! Model of `claim` in ~/.local/share/creator-relay/relay.py.
Any number of callers, any interleaving, callers may crash at any point.
Assumed, not proven: `flock` gives one lock holder at a time, the append is all or nothing,
and nothing else removes lines from the claims file. A last line left without its newline is
closed by the next claim. Keys are written by `enc`, which keeps different keys different. -/

abbrev Key := String
abbrev Ledger := List (Key × Nat)          -- (stop, owner)

inductive Pc | idle | locked | checked | done

structure State where
  ledger : Ledger
  lock : Option Nat
  pc : Nat → Pc

def keys (l : Ledger) : List Key := l.map Prod.fst

def upd (f : Nat → Pc) (p : Nat) (v : Pc) : Nat → Pc := fun q => if q = p then v else f q

inductive Step (want : Nat → Key) : State → State → Prop
  | acquire (s p) : s.pc p = .idle → s.lock = none →
      Step want s { s with lock := some p, pc := upd s.pc p .locked }
  | found (s p) : s.lock = some p → s.pc p = .locked → want p ∈ keys s.ledger →
      Step want s { s with lock := none, pc := upd s.pc p .done }
  | absent (s p) : s.lock = some p → s.pc p = .locked → want p ∉ keys s.ledger →
      Step want s { s with pc := upd s.pc p .checked }
  | append (s p) : s.lock = some p → s.pc p = .checked →
      Step want s { ledger := (want p, p) :: s.ledger, lock := none, pc := upd s.pc p .done }
  | crash (s p) :
      Step want s { s with lock := if s.lock = some p then none else s.lock, pc := upd s.pc p .done }

inductive Reachable (want : Nat → Key) (start : Ledger) : State → Prop
  | init : Reachable want start ⟨start, none, fun _ => .idle⟩
  | step {s t} : Reachable want start s → Step want s t → Reachable want start t

def ClaimInv (want : Nat → Key) (s : State) : Prop :=
  (keys s.ledger).Nodup ∧ ∀ p, s.pc p = .checked → s.lock = some p ∧ want p ∉ keys s.ledger

theorem set_checked {f : Nat → Pc} {p q : Nat} {v : Pc} (hv : v ≠ .checked)
    (h : upd f p v q = .checked) : q ≠ p ∧ f q = .checked := by
  unfold upd at h
  split at h
  · exact absurd h hv
  · exact ⟨by assumption, h⟩

theorem inv_step {want s t} (h : ClaimInv want s) (st : Step want s t) : ClaimInv want t := by
  obtain ⟨nd, hc⟩ := h
  cases st with
  | acquire p _ free =>
    refine ⟨nd, fun q hq => ?_⟩
    have ⟨_, old⟩ := set_checked (by simp) hq
    have := (hc q old).1
    simp [free] at this
  | found p held _ _ =>
    refine ⟨nd, fun q hq => ?_⟩
    have ⟨ne, old⟩ := set_checked (by simp) hq
    have := (hc q old).1
    rw [held] at this
    exact absurd (Option.some.inj this).symm ne
  | absent p held _ fresh =>
    refine ⟨nd, fun q hq => ?_⟩
    by_cases e : q = p
    · subst e; exact ⟨held, fresh⟩
    · simp [upd, e] at hq
      exact hc q hq
  | append p held ready =>
    refine ⟨?_, fun q hq => ?_⟩
    · exact List.nodup_cons.mpr ⟨(hc p ready).2, nd⟩
    · have ⟨ne, old⟩ := set_checked (by simp) hq
      have := (hc q old).1
      rw [held] at this
      exact absurd (Option.some.inj this).symm ne
  | crash p =>
    refine ⟨nd, fun q hq => ?_⟩
    have ⟨ne, old⟩ := set_checked (by simp) hq
    have ⟨l, fresh⟩ := hc q old
    refine ⟨?_, fresh⟩
    have : s.lock ≠ some p := by
      rw [l]; intro e; exact ne (Option.some.inj e)
    simp [this, l]
    exact fun e => absurd e ne

theorem inv_reachable {want start s} (h0 : (keys start).Nodup) (r : Reachable want start s) :
    ClaimInv want s := by
  induction r with
  | init => exact ⟨h0, fun p h => by simp at h⟩
  | step _ st ih => exact inv_step ih st

theorem owner_unique_of_nodup (l : Ledger) (h : (keys l).Nodup) (k : Key) (a b : Nat)
    (ha : (k, a) ∈ l) (hb : (k, b) ∈ l) : a = b := by
  induction l with
  | nil => simp at ha
  | cons x xs ih =>
    have ⟨notin, nd⟩ := List.nodup_cons.mp h
    have mem : ∀ c, (k, c) ∈ xs → k ∈ keys xs := fun c hc => List.mem_map.mpr ⟨(k, c), hc, rfl⟩
    rcases List.mem_cons.mp ha with ea | ia <;> rcases List.mem_cons.mp hb with eb | ib
    · rw [← eb] at ea; exact (Prod.mk.inj ea).2
    · subst ea; exact absurd (mem b ib) notin
    · subst eb; exact absurd (mem a ia) notin
    · exact ih nd ia ib

/-- A stop can never have two owners. -/
theorem never_claimed_twice {want start s} (h0 : (keys start).Nodup) (r : Reachable want start s)
    (k : Key) (a b : Nat) (ha : (k, a) ∈ s.ledger) (hb : (k, b) ∈ s.ledger) : a = b :=
  owner_unique_of_nodup _ (inv_reachable h0 r).1 k a b ha hb

/-- A claim, once made, is never lost. -/
theorem claim_permanent {want s t} (st : Step want s t) (e : Key × Nat) (h : e ∈ s.ledger) :
    e ∈ t.ledger := by
  cases st <;> first | exact h | exact List.mem_cons_of_mem _ h

#print axioms never_claimed_twice
#print axioms claim_permanent

/-- One whole call, run alone. Used to compare the model with the Python code. -/
def claim (l : Ledger) (k : Key) (o : Nat) : Bool × Ledger :=
  if k ∈ keys l then (false, l) else (true, (k, o) :: l)

def main : IO Unit := do
  let mut l : Ledger := []
  let mut i := 0
  for k in (← (← IO.getStdin).readToEnd).splitOn "\n" do
    if k ≠ "" then
      let (won, l') := claim l k i
      IO.println (if won then "1" else "0")
      l := l'
      i := i + 1
