/-! Model of the spending limits in ~/.local/share/creator-relay/relay.py
(`within`, `may_start`, `may_continue`). Percentages and times are whole numbers.
Assumed, not proven: the usage records are current, the clock moves forward, and killing the
process group stops the run. Usage can pass a cap by what is spent between two checks. -/

def within (p w : Nat) : Bool := p < 50 && w < 70
def mayStart (now : Nat) (last : Option Nat) (p w : Nat) : Bool :=
  within p w && match last with | none => true | some l => decide (l + 86400 ≤ now)
def mayContinue (elapsed p w : Nat) : Bool := within p w && elapsed < 1200

/-- Resume times after any series of checks `(now, p, w)`, newest first. -/
def run : List (Nat × Nat × Nat) → List Nat → List Nat
  | [], done => done
  | (now, p, w) :: rest, done =>
      run rest (if mayStart now done.head? p w then now :: done else done)

def Spaced : List Nat → Prop
  | a :: b :: rest => b + 86400 ≤ a ∧ Spaced (b :: rest)
  | _ => True

theorem spaced_run (checks) : ∀ done, Spaced done → Spaced (run checks done) := by
  induction checks with
  | nil => intro done h; exact h
  | cons c rest ih =>
    intro done h
    obtain ⟨now, p, w⟩ := c
    simp only [run]
    apply ih
    split
    · rename_i ok
      cases done with
      | nil => trivial
      | cons b t =>
        simp [mayStart] at ok
        exact ⟨ok.2, h⟩
    · exact h

/-- Whatever the checks see, two automatic resumes are always at least 24 hours apart. -/
theorem one_a_day (checks) : Spaced (run checks []) := spaced_run checks [] trivial

theorem start_bounded {now last p w} (h : mayStart now last p w = true) : p < 50 ∧ w < 70 := by
  simp [mayStart, within] at h; exact h.1

theorem continue_bounded {e p w} (h : mayContinue e p w = true) : p < 50 ∧ w < 70 ∧ e < 1200 := by
  simp [mayContinue, within] at h; exact ⟨h.1.1, h.1.2, h.2⟩

def main : IO Unit := do
  let input ← (← IO.getStdin).readToEnd
  for line in input.splitOn "\n" do
    match line.splitOn " " with
    | [now, last, p, w, e] =>
        let n := fun (s : String) => s.toNat!
        let l := if last = "-" then none else some (n last)
        IO.println s!"{if mayStart (n now) l (n p) (n w) then 1 else 0}{if mayContinue (n e) (n p) (n w) then 1 else 0}"
    | _ => pure ()

#print axioms one_a_day
#print axioms start_bounded
#print axioms continue_bounded
