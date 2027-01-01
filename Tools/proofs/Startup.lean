/-! Model of how Tools/context shortens a log, and of the host rule in Tools/webtext. -/

/-- `brief` and the LOGS trim: entry i stays when it is among the newest n or its title says OPEN. Gives (kept, headings only). -/
def trim {α} (isOpen : α → Bool) : Nat → List α → List α × List α
  | _, [] => ([], [])
  | n, e :: rest =>
    let (k, o) := trim isOpen (n - 1) rest
    if 0 < n ∨ isOpen e then (e :: k, o) else (k, e :: o)

/-- Nothing vanishes: kept and shortened together are every entry, each in its old order. The newest n stay. Every OPEN entry stays. -/
theorem trim_safe {α} (isOpen : α → Bool) (l : List α) : ∀ n,
    ((trim isOpen n l).1 ++ (trim isOpen n l).2).Perm l ∧ (trim isOpen n l).1.Sublist l ∧ (trim isOpen n l).2.Sublist l ∧
    (l.take n) <+: (trim isOpen n l).1 ∧ ∀ e ∈ (trim isOpen n l).2, isOpen e = false := by
  induction l with
  | nil => intro n; simp [trim]
  | cons e r ih =>
    intro n
    obtain ⟨p, k, o, f, c⟩ := ih (n - 1)
    simp only [trim]
    split
    · refine ⟨by simpa using p.cons e, k.cons_cons e, o.cons e, ?_, c⟩
      cases n with
      | zero => simp
      | succ m => simpa using f
    · rename_i h
      have h0 : n = 0 := by omega
      subst h0
      refine ⟨?_, k.cons e, o.cons_cons e, by simp, ?_⟩
      · exact List.perm_middle.trans (p.cons e)
      · intro x hx
        rcases List.mem_cons.1 hx with rfl | hx
        · cases q : isOpen x with
          | false => rfl
          | true => exact absurd (.inr q) h
        · exact c x hx

/-- Host names as labels, last first: www.x.com is ["com", "x", "www"]. -/
def blocked (list : List (List String)) (host : List String) : Bool := list.any (·.isPrefixOf host)

/-- A listed site is refused with anything put in front of it, and nothing else is. -/
theorem blocked_iff (list : List (List String)) (host) : blocked list host = true ↔ ∃ b ∈ list, ∃ sub, host = b ++ sub := by
  simp only [blocked, List.any_eq_true, List.isPrefixOf_iff_prefix]
  constructor
  · rintro ⟨b, h, s, e⟩; exact ⟨b, h, s, e.symm⟩
  · rintro ⟨b, h, s, e⟩; exact ⟨b, h, s, e.symm⟩

#print axioms trim_safe
#print axioms blocked_iff

/-- "t n" then 0 or 1 per entry (1 is OPEN): prints the kept positions, "/", the rest. "h host sites...": prints true or false. -/
def main : IO Unit := do
  for line in (← (← IO.getStdin).readToEnd).splitOn "\n" do
    match (line.splitOn " ").filter (· ≠ "") with
    | "t" :: n :: xs =>
      let (k, o) := trim (fun e : String × Nat => e.1 == "1") n.toNat! xs.zipIdx
      IO.println s!"= {k.map (·.2)} / {o.map (·.2)}"
    | "h" :: host :: sites => IO.println s!"= {blocked (sites.map fun s => (s.splitOn ".").reverse) (host.splitOn ".").reverse}"
    | _ => pure ()
