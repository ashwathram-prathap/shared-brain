"""Finds a Lean that runs, for the tests that compare the code with the Lean models. Not a tool."""
import os, shutil, subprocess
from pathlib import Path

def find():
    """(path, "") for a Lean that answers --version, else (None, why). Tests skip with that reason.
    Looks at $LEAN, then ~/.elan/bin/lean, then PATH. elan with no toolchain installed counts as absent."""
    why = "Lean is not installed"
    for p in (os.getenv("LEAN"), Path.home()/".elan/bin/lean", shutil.which("lean")):
        if not p or not Path(p).is_file(): continue
        try:
            r = subprocess.run([str(p), "--version"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired) as e:
            why = f"{p} did not run ({type(e).__name__})"; continue
        if r.returncode == 0 and "Lean" in r.stdout: return str(p), ""
        why = f"{p} did not run (no toolchain installed?): " + ((r.stderr or r.stdout).strip().splitlines() or ["no output"])[-1][:200]
    return None, why

# What `#print axioms` may list. Anything else, sorryAx included, means the proof does not count.
STANDARD_AXIOMS = {"propext", "Quot.sound", "Classical.choice"}

def unproven(output, theorems):
    """Problems in Lean's output for a proof file: a sorry, an axiom outside the standard three, or a
    named theorem whose axioms were not printed. An empty list means every named theorem counts."""
    import re
    bad = ["the file uses sorry"] if "sorry" in output else []
    for name in theorems:
        m = re.search(r"'" + re.escape(name) + r"' (does not depend on any axioms|depends on axioms: \[([^\]]*)\])", output)
        if not m: bad.append(f"no '#print axioms {name}' result")
        else:
            extra = {a.strip() for a in (m[2] or "").split(",") if a.strip()} - STANDARD_AXIOMS
            if extra: bad.append(f"{name} rests on {sorted(extra)}")
    return bad
