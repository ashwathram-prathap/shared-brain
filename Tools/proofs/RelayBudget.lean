/-! Model of the spending limits in ~/.local/share/creator-relay/relay.py
(`within`, `may_start`, `may_continue`, and how `watch` uses the saved state, which may be lost).
Percentages and times are whole numbers.
Assumed, not proven: the usage records are current, the clock moves forward (`Ordered`), a saved
state is either whole or counted as lost, and killing the process group stops the run.
Usage can pass a cap by what is spent between two checks. -/

def within (p w : Nat) : Bool := p < 50 && w < 70
def mayStart (now : Nat) (last : Option Nat) (p w : Nat) : Bool :=
  within p w && match last with | none => true | some l => decide (l + 86400 ≤ now)
def mayContinue (elapsed p w : Nat) : Bool := within p w && elapsed < 1200

/-- What the watcher meets, in order: a check at a time with two usage readings, or the loss of its
saved state (file deleted, emptied or damaged). -/
inductive Event where
  | check (now p w : Nat)
  | lost

/-- Resume times, newest first. `floor` is what the saved state knows: the time of the last resume,
or the time the state was created if there has been none. `none` means there is no usable state.
A check that finds no state creates one and resumes nothing. -/
def run : List Event → Option Nat → List Nat → List Nat
  | [], _, done => done
  | .lost :: rest, _, done => run rest none done
  | .check now _ _ :: rest, none, done => run rest (some now) done
  | .check now p w :: rest, some f, done =>
      if mayStart now (some f) p w then run rest (some now) (now :: done) else run rest (some f) done

def Spaced : List Nat → Prop
  | a :: b :: rest => b + 86400 ≤ a ∧ Spaced (b :: rest)
  | _ => True

/-- The clock moves forward: no check is earlier than `lo` or than the check before it. -/
def Ordered : Nat → List Event → Prop
  | _, [] => True
  | lo, .lost :: rest => Ordered lo rest
  | lo, .check now _ _ :: rest => lo ≤ now ∧ Ordered now rest

theorem spaced_run (evs : List Event) : ∀ (lo : Nat) (floor : Option Nat) (done : List Nat),
    Ordered lo evs → Spaced done → (∀ h, done.head? = some h → h ≤ lo) →
    (∀ f h, floor = some f → done.head? = some h → h ≤ f) → Spaced (run evs floor done) := by
  induction evs with
  | nil => intro lo floor done _ h _ _; exact h
  | cons e rest ih =>
    intro lo floor done ord sp hlo hfl
    cases e with
    | lost =>
      simp only [run]
      exact ih lo none done ord sp hlo (fun f h hf _ => by cases hf)
    | check now p w =>
      obtain ⟨le, ord'⟩ := ord
      cases floor with
      | none =>
        simp only [run]
        refine ih now (some now) done ord' sp (fun h hh => Nat.le_trans (hlo h hh) le) ?_
        intro f h hf hh
        cases hf
        exact Nat.le_trans (hlo h hh) le
      | some f =>
        simp only [run]
        split
        · rename_i ok
          have gap : f + 86400 ≤ now := by
            simp [mayStart] at ok; exact ok.2
          refine ih now (some now) (now :: done) ord' ?_ ?_ ?_
          · cases done with
            | nil => trivial
            | cons b t =>
              have : b ≤ f := hfl f b rfl rfl
              exact ⟨by omega, sp⟩
          · intro h hh; simp at hh; omega
          · intro f' h hf hh; simp at hh; cases hf; omega
        · exact ih now (some f) done ord' sp (fun h hh => Nat.le_trans (hlo h hh) le) hfl

/-- Whatever the checks see, and however often the saved state is lost, two automatic resumes are
always at least 24 hours apart, as long as the clock moves forward. -/
theorem one_a_day (evs : List Event) (clock : Ordered 0 evs) : Spaced (run evs none []) :=
  spaced_run evs 0 none [] clock trivial (fun h hh => by cases hh) (fun f h hf _ => by cases hf)

/-- A resume is at least 24 hours after the last one the state knows of, or after the state began. -/
theorem start_waits {now f p w} (h : mayStart now (some f) p w = true) : f + 86400 ≤ now := by
  simp [mayStart] at h; exact h.2

theorem start_bounded {now last p w} (h : mayStart now last p w = true) : p < 50 ∧ w < 70 := by
  simp [mayStart, within] at h; exact h.1

theorem continue_bounded {e p w} (h : mayContinue e p w = true) : p < 50 ∧ w < 70 ∧ e < 1200 := by
  simp [mayContinue, within] at h; exact ⟨h.1.1, h.1.2, h.2⟩

def main : IO Unit := do
  let input ← (← IO.getStdin).readToEnd
  for line in input.splitOn "\n" do
    let n := fun (s : String) => s.toNat!
    match line.splitOn " " with
    | "events" :: evs =>      -- "events 100:0:0 x 200:10:20": checks as now:p:w, x for a lost state
        let parsed := evs.filterMap fun e => match e.splitOn ":" with
          | [now, p, w] => some (Event.check (n now) (n p) (n w))
          | ["x"] => some Event.lost
          | _ => none
        IO.println ("resumed " ++ " ".intercalate ((run parsed none []).reverse.map toString))
    | [now, last, p, w, e] =>
        let l := if last = "-" then none else some (n last)
        IO.println s!"{if mayStart (n now) l (n p) (n w) then 1 else 0}{if mayContinue (n e) (n p) (n w) then 1 else 0}"
    | _ => pure ()

#print axioms one_a_day
#print axioms start_waits
#print axioms start_bounded
#print axioms continue_bounded
