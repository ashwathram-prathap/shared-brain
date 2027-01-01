#!/usr/bin/env python3
"""Checks the relay against rules written independently of its code. Run: python3 Tools/test_relay.py"""
import collections, datetime, importlib.util, itertools, json, multiprocessing, os, random, signal, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True
RELAY = Path(__file__).resolve().parents[1]/"engine/relay.py"
spec = importlib.util.spec_from_file_location("relay", RELAY)
relay = importlib.util.module_from_spec(spec); spec.loader.exec_module(relay)
sys.path.insert(0, str(Path(__file__).resolve().parent)); import lean_path
LEAN, NO_LEAN = lean_path.find()      # no Lean, or elan without a toolchain: Lean comparisons are skipped, with the reason
REAL_TIME, REAL_USAGE, REAL_RUN, REAL_STOPPED, REAL_CLAIMED = time.time, relay.usage, relay.bounded_run, relay.stopped, relay.claimed
relay.PATH, relay.CODEX = "/nonexistent", None   # these tests never look where a real codex could be

def lean_run(proof, text, theorems):
    """Run a proof file's main on text. The proofs must count: no sorry, only Lean's standard axioms."""
    out = subprocess.run([LEAN, "--run", proof], input=text, capture_output=True, text=True, check=True).stdout
    assert lean_path.unproven(out, theorems) == [], lean_path.unproven(out, theorems)
    return out.splitlines()

def worker(args):
    path, n, keys = args
    relay.CLAIMS = Path(path)
    order = list(range(keys)); random.Random(n).shuffle(order)
    return [k for k in order if relay.claim(f"task{k}:turn", f"w{n}")]

def claims(tmp):  # Rule: every stop has exactly one winner, under real concurrent processes.
    path = str(tmp/"claims"); workers, keys = 16, 300
    with multiprocessing.get_context("fork").Pool(workers) as pool:
        wins = pool.map(worker, [(path, n, keys) for n in range(workers)])
    count = collections.Counter(k for w in wins for k in w)
    assert sorted(count) == list(range(keys)) and set(count.values()) == {1}
    assert len(Path(path).read_text().splitlines()) == keys
    return f"{workers*keys} concurrent claim attempts, {keys} winners"

def decision(tmp):  # Rule: due exactly when all conditions hold. All combinations, both sides of the 120 s edge.
    relay.CLAIMS = tmp/"c2"; now = 2_000_000.0; relay.time.time = lambda: now
    relay.ROOTS = [tmp.resolve()]; inside, n = str(tmp), 0
    for taken, old, outside, tried, many, noreset, late in itertools.product([0, 1], [0, 1], [0, 1], [0, 1], [0, 1], [0, 1], [119, 120]):
        s = {"id": "a", "turn": "t", "cwd": "/" if outside else inside, "stopped": 5.0 if old else 15.0,
             "reset": None if noreset else now - late}
        done = ([["t", 0]] if tried else []) + ([["x", now - 1]] * 3 if many else [])
        relay.CLAIMS.write_text("a:t someone\n" if taken else "")
        expected = not (taken or old or outside or tried or many or noreset) and late >= 120
        assert (relay.verdict(s, {"since": 10.0, "tried": {"a": done}}) == "due") == expected
        n += 1
    return f"{n} of {n} decision cases"

def daily(tmp):  # Rule: no 24 hours ever contains more than 3 resumes of one task.
    relay.ROOTS = [tmp.resolve()]; s = {"id": "a", "cwd": str(tmp), "stopped": 1.0, "reset": 1.0}
    relay.claimed = lambda: set()
    total = 0
    for seed in range(500):
        r, t, done = random.Random(seed), 10_000.0, []
        for i in range(200):
            t += r.choice([1, 60, 3600, 21600, 86399, 86400, 86401]); relay.time.time = lambda: t
            if relay.verdict(dict(s, turn=str(i)), {"since": 0, "tried": {"a": done}}) == "due":
                done.append([str(i), t]); total += 1
        at = [x for _, x in done]
        assert all(at[i + 3] - at[i] >= 86400 for i in range(len(at) - 3))
    return f"{total} simulated resumes, none broke the 3 per 24 h limit"

def parsing(tmp):  # Rule: stopped only if the last turn event is a limit error; reset is the latest full window.
    f = tmp/"s.jsonl"
    def ev(p): return {"type": "event_msg", "timestamp": "2026-12-30T00:00:00Z", "payload": p}
    kinds = {
        "limit": ev({"type": "task_complete", "turn_id": "t", "error": {"codex_error_info": "usage_limit_exceeded"}}),
        "ok": ev({"type": "task_complete", "turn_id": "t"}), "start": ev({"type": "task_started"}),
        "abort": ev({"type": "turn_aborted"}),
        "user": ev({"type": "item_completed", "item": {"type": "UserMessage", "content": []}}),
        "agent": ev({"type": "item_completed", "item": {"type": "AgentMessage", "content": []}})}
    r = random.Random(1)
    for _ in range(3000):
        seq = [r.choice(list(kinds)) for _ in range(r.randint(0, 8))]
        windows = {k: {"used_percent": r.choice([0, 99, 100]), "resets_at": r.randint(1, 10**9)} for k in ("primary", "secondary")}
        lines = [{"type": "session_meta", "payload": {"id": "a", "cwd": "/"}}, ev({"rate_limits": windows})] + [kinds[k] for k in seq]
        f.write_text("\n".join(map(json.dumps, lines)))
        turns = [k for k in seq if k != "agent"]
        got = relay.read(f)
        assert (got is not None) == (bool(turns) and turns[-1] == "limit"), seq
        if got:
            assert got["reset"] == max((w["resets_at"] for w in windows.values() if w["used_percent"] >= 100), default=None)
    return "3000 random session histories"

def matches_lean(tmp):  # Rule: the shipped claim() answers exactly like the Lean model it was proven on.
    if not LEAN: return "SKIPPED, " + NO_LEAN
    proof = Path(__file__).resolve().parent/"proofs/RelayClaim.lean"
    r, total = random.Random(7), 0
    odd = ["a b", "a  b", "a\tb", " a", "a ", "a%20b", "a%09b", "%", "%25", "é:1", "e\u0301:1", "a\u00a0b", "a\u2003b", "A", "a"]
    for n in range(20):
        ops = [f"id{r.randint(0, 8)}:turn{r.randint(0, 3)}" if n < 12 else r.choice(odd) for _ in range(r.randint(1, 80))]
        model = [l for l in lean_run(proof, "\n".join(ops), ["never_claimed_twice", "claim_permanent"]) if l in ("0", "1")]
        relay.CLAIMS = tmp/f"m{n}"
        assert model == [str(int(relay.claim(k, f"o{i}"))) for i, k in enumerate(ops)]
        total += len(ops)
    return f"{total} claims agree with the Lean model"

def budget(tmp):  # Rule: the shipped limits answer like the proven Lean model, on both sides of every edge.
    if not LEAN: return "SKIPPED, " + NO_LEAN
    proof = Path(__file__).resolve().parent/"proofs/RelayBudget.lean"
    r, rows = random.Random(11), []
    for p, w, gap, e in itertools.product([0, 49, 50, 100], [0, 69, 70, 100], [None, 86399, 86400], [0, 1199, 1200]):
        rows.append((200000, None if gap is None else 200000 - gap, p, w, e))
    for _ in range(2000):
        now = r.randint(100000, 400000)
        rows.append((now, r.choice([None, now - r.randint(0, 100000)]), r.randint(0, 100), r.randint(0, 100), r.randint(0, 2000)))
    text = "\n".join(f"{n} {'-' if l is None else l} {p} {w} {e}" for n, l, p, w, e in rows)
    model = [x for x in lean_run(proof, text, BUDGET_THEOREMS) if x in ("00", "01", "10", "11")]
    real = [f"{int(relay.may_start(n, l, (p, w)))}{int(relay.may_continue(e, (p, w)))}" for n, l, p, w, e in rows]
    assert model == real and not relay.within(None)
    return f"{len(rows)} limit decisions agree with the Lean model"

BUDGET_THEOREMS = ["one_a_day", "start_waits", "start_bounded", "continue_bounded"]

def stops(tmp):  # Rule: a run is ended at a limit, children included, and left alone otherwise.
    time.time = REAL_TIME
    keep = relay.usage, relay.POLL; relay.POLL = 0.2
    mark = tmp/"child-survived"
    cmd = ["/bin/sh", "-c", f"(sleep 3; touch '{mark}') & wait"]
    relay.usage = lambda now: (60, 10)
    assert relay.bounded_run(cmd, tmp) == "stopped at a limit"
    time.sleep(4); assert not mark.exists()
    relay.usage = lambda now: (10, 10)
    assert relay.bounded_run(["/bin/sh", "-c", "sleep 1; exit 7"], tmp) == 7
    relay.usage, relay.POLL = keep
    return "stopped its process group at a limit; a normal run kept its exit code"

def reading(tmp):  # Rule: newest record wins, and a window past its reset counts as 0.
    keep, relay.SESSIONS = relay.SESSIONS, tmp/"sess"
    d = relay.SESSIONS/"2026/12/31"; d.mkdir(parents=True)
    def ev(ts, p, w, pr, wr): return json.dumps({"timestamp": ts, "payload": {"rate_limits": {"limit_id": "codex",
        "primary": {"used_percent": p, "resets_at": pr}, "secondary": {"used_percent": w, "resets_at": wr}}}})
    now = time.time()
    assert relay.usage(now) is None
    (d/"a.jsonl").write_text(ev("2026-12-31T01", 90, 60, now + 99, now + 99))
    (d/"b.jsonl").write_text(ev("2026-12-31T02", 100, 57, now - 1, now + 99))
    assert relay.usage(now) == (0, 57)
    relay.SESSIONS = keep
    return "newest record and expired window read as expected"


# ---- Added 2027-01-01. Each rule below is written from the README and the docstrings, not from the code.

def limits(tmp):  # Rule (README, relay.py): under 50 % of the 5-hour window, under 70 % of the week, runs under
    # 20 minutes, 24 hours between automatic resumes. The numbers are written out here; no Lean needed.
    assert (relay.WINDOW_CAP, relay.WEEK_CAP, relay.RUN_SECONDS, relay.GAP_SECONDS) == (50, 70, 20 * 60, 24 * 3600)
    day, n = 24 * 3600, 0
    for p, w, gap, e in itertools.product([0, 49, 49.9, 50, 50.1, 100], [0, 69, 69.9, 70, 70.1, 100],
                                          [0, day - 1, day, day + 1, 10 * day], [0, 1199, 1199.9, 1200, 1201, 10**6]):
        under = p < 50 and w < 70
        assert relay.may_start(10**9, 10**9 - gap, (p, w)) == (under and gap >= day), (p, w, gap)
        assert relay.may_continue(e, (p, w)) == (under and e < 20 * 60), (p, w, e)
        n += 2
    assert not relay.may_start(10**9, 0, None) and not relay.may_continue(0, None)   # unknown usage: nothing runs
    return f"{n} limit decisions on both sides of 50 %, 70 %, 20 minutes and 24 hours"

def unproven(tmp):  # Rule (README): a proof counts only with no sorry and only Lean's standard axioms.
    good = "'a' depends on axioms: [propext, Quot.sound]\n'b' does not depend on any axioms\n'c' depends on axioms: [Classical.choice]\n"
    u = lean_path.unproven
    assert u(good, ["a", "b", "c"]) == []
    assert u(good, ["a", "missing"]) and u("'a' depends on axioms: [propext, sorryAx]\n", ["a"])
    assert u("'a' depends on axioms: [propext, cheat]\n", ["a"]) and u("x.lean:3:8: warning: declaration uses 'sorry'\n" + good, ["a"])
    if not LEAN: return "checked on sample Lean output; the run against real Lean is SKIPPED, " + NO_LEAN
    proofs = Path(__file__).resolve().parent/"proofs"; src = (proofs/"RelayBudget.lean").read_text()
    a = "theorem one_a_day (evs : List Event) (clock : Ordered 0 evs) : Spaced (run evs none []) :=\n  spaced_run evs 0 none [] clock trivial (fun h hh => by cases hh) (fun f h hf _ => by cases hf)"
    assert a in src
    variants = {"sorry": src.replace(a, a.split(":=")[0] + ":= sorry"),
                "axiom": src.replace(a, "axiom cheat (evs : List Event) : Spaced (run evs none [])\n" + a.split(":=")[0] + ":= cheat evs")}
    for name, text in variants.items():
        (tmp/f"{name}.lean").write_text(text)
        out = subprocess.run([LEAN, tmp/f"{name}.lean"], capture_output=True, text=True)
        assert u(out.stdout + out.stderr, BUDGET_THEOREMS), name
    # The theorems must still say what the README says. These lines are compiled after the real file.
    pins = src + """
example : ∀ evs, Ordered 0 evs → Spaced (run evs none []) := one_a_day
example : Spaced [86400, 0] := by simp [Spaced]
example : ¬ Spaced [86399, 0] := by simp [Spaced]
example : mayStart 86400 (some 0) 49 69 = true := by decide
example : mayStart 86399 (some 0) 0 0 = false := by decide
example : mayStart 86400 (some 0) 50 0 = false := by decide
example : mayStart 86400 (some 0) 0 70 = false := by decide
example : mayContinue 1199 49 69 = true := by decide
example : mayContinue 1200 0 0 = false := by decide
example : run [.check 0 0 0, .check 86400 0 0, .lost, .check 86401 0 0, .check 172800 0 0, .check 172801 0 0] none [] = [172801, 86400] := by decide
"""
    (tmp/"pins.lean").write_text(pins)
    out = subprocess.run([LEAN, tmp/"pins.lean"], capture_output=True, text=True)
    assert out.returncode == 0 and u(out.stdout + out.stderr, BUDGET_THEOREMS) == [], out.stdout + out.stderr
    for name in ("RelayBudget", "RelayClaim"):
        out = subprocess.run([LEAN, proofs/f"{name}.lean"], capture_output=True, text=True)
        assert out.returncode == 0 and "sorry" not in out.stdout + out.stderr, out.stdout + out.stderr
    return "a sorry and an added axiom are both refused; the theorem statements and limits are pinned"

def world(tmp, name):
    """The real watch() with a clock, usage readings and a launch record that the test controls."""
    d = tmp/name; d.mkdir()
    relay.BASE, relay.CLAIMS, relay.ROOTS, relay.CODEX = d/"base", d/"claims", [d.resolve()], "/bin/sh"
    w = {"t": 1_000_000, "u": (0, 0), "started": [], "n": 0, "dir": d}
    time.time = lambda: w["t"]
    relay.usage = lambda now: w["u"]
    relay.bounded_run = lambda cmd, cwd: w["started"].append(w["t"]) or 0
    relay.notify = lambda text: None; relay.print = lambda *a, **k: None
    def stopped():                      # always a new stop that is due: the worst case for the budget
        w["n"] += 1
        yield {"id": f"s{w['n']}", "turn": "t", "cwd": str(d), "stopped": w["t"], "reset": w["t"] - 121, "user": "", "agent": ""}
    relay.stopped = stopped
    return w

def restore():
    time.time, relay.usage, relay.bounded_run, relay.stopped, relay.CODEX = REAL_TIME, REAL_USAGE, REAL_RUN, REAL_STOPPED, None
    relay.claimed = REAL_CLAIMED
    if "print" in vars(relay): del relay.print

def lose(r, state):
    """One way a state file is lost or damaged. Each must count as lost."""
    how = r.choice(["delete", "empty", "cut", "junk", "{}", "[]", "null", "no tried", "bad tried", "bytes"])
    if how == "delete": state.unlink(missing_ok=True); return
    old = state.read_bytes() if state.exists() else b'{"since": 1, "tried": {}}'
    state.write_bytes({"empty": b"", "cut": old[:r.randint(1, max(1, len(old) - 1))], "junk": b"not json", "{}": b"{}", "[]": b"[]",
                       "null": b"null", "no tried": b'{"since": 5}', "bad tried": b'{"since": 5, "tried": {"a": [[1]]}}',
                       "bytes": b"\xff\xfe\x00{"}[how])

def state_loss(tmp):  # Rule (README): automatic resumes are at least 24 hours apart. It must hold when the saved
    # state is lost or damaged at any moment (then: no resume until 24 hours are known to have passed).
    day, total, losses, rows, real = 24 * 3600, 0, 0, [], []
    for seed in range(300):
        r = random.Random(seed); w = world(tmp, f"loss{seed}"); events = []
        wait_from = None                 # the first check at the start and after each loss: the 24 hours count from it
        for _ in range(r.randint(1, 60)):
            if r.random() < 0.25:
                lose(r, relay.BASE/"state.json") if relay.BASE.exists() else None
                events.append("x"); losses += 1; wait_from = None; continue
            w["t"] += r.choice([0, 1, 300, 3600, day - 1, day, day + 1, 3 * day])
            w["u"] = r.choice([(0, 0), (0, 0), (49, 69), (50, 0), (0, 70), (100, 100)])
            events.append(f"{w['t']}:{w['u'][0]}:{w['u'][1]}")
            if wait_from is None: wait_from = w["t"]
            before = len(w["started"]); relay.watch()
            if len(w["started"]) > before: assert w["t"] - wait_from >= day, (seed, w["t"], wait_from)
        at = w["started"]
        assert all(b - a >= day for a, b in zip(at, at[1:])), (seed, at)
        total += len(at); rows.append("events " + " ".join(events)); real.append("resumed" + "".join(f" {t}" for t in at))
    restore()
    assert total > 300 and losses > 1000
    if not LEAN: return f"{total} resumes, {losses} lost states: all 24 hours apart; comparison with the Lean model SKIPPED, {NO_LEAN}"
    proof = Path(__file__).resolve().parent/"proofs/RelayBudget.lean"
    model = [x.rstrip() for x in lean_run(proof, "\n".join(rows), BUDGET_THEOREMS) if x.startswith("resumed")]
    assert model == real, [(a, b) for a, b in zip(model, real) if a != b][:3]
    return f"{total} resumes, {losses} lost states: all 24 hours apart, and the same resumes as the Lean model in {len(rows)} runs"

def clock_back(tmp):  # Rule: with the state kept, 24 hours apart holds even when the clock jumps backwards.
    day, total = 24 * 3600, 0
    for seed in range(50):
        r = random.Random(seed); w = world(tmp, f"back{seed}")
        for _ in range(100):
            w["t"] += r.choice([-50000, -5, 1, 300, 3600, day // 2, day - 1, day, day + 1, 200000])
            w["u"] = r.choice([None, (0, 0), (49, 69), (50, 0), (0, 70), (49.9, 69.9), (100, 100)])
            before = len(w["started"]); relay.watch()
            if len(w["started"]) > before: assert w["u"] is not None and w["u"][0] < 50 and w["u"][1] < 70
        at = w["started"]; total += len(at)
        assert all(b - a >= day for a, b in zip(at, at[1:])), (seed, at)
    restore()
    return f"{total} resumes over 50 clocks with backward jumps, all 24 hours apart and under both caps"

def reader(path, stop, out):
    bad = n = 0
    while not Path(stop).exists():
        try: data = Path(path).read_bytes()
        except FileNotFoundError: continue
        n += 1
        try: assert json.loads(data)["since"] == 7
        except (ValueError, KeyError, AssertionError, TypeError): bad += 1
    Path(out).write_text(f"{bad} {n}")

def atomic(tmp):  # Rule: the state file on disk is always a whole state: the old one or the new one.
    relay.BASE = tmp/"atomic"; relay.BASE.mkdir(); state = {"since": 7, "tried": {f"id{i}": [["t", i]] for i in range(20000)}}
    relay.save(state)
    proc = multiprocessing.get_context("fork").Process(target=reader, args=(relay.BASE/"state.json", tmp/"stop", tmp/"seen"))
    proc.start()
    for i in range(150): state["tried"]["id0"] = [["t", i]]; relay.save(state)
    (tmp/"stop").write_text(""); proc.join()
    bad, n = map(int, (tmp/"seen").read_text().split())
    assert bad == 0 and n > 20, (bad, n)
    # A crash after the new file is written but before it is swapped in leaves the old state.
    keep = os.replace
    def crash(a, b): raise KeyboardInterrupt
    os.replace = crash
    try: relay.save({"since": 8, "tried": {}})
    except KeyboardInterrupt: pass
    finally: os.replace = keep
    assert relay.load()["since"] == 7 and relay.load()["tried"]["id0"] == [["t", 149]]
    # A damaged file is never read as "nothing was ever resumed": the new state starts now.
    relay.print = lambda *a, **k: None               # load() says so each time; not needed on the screen here
    for text in ("", "{", "{}", "[]", "null", '{"since": "x", "tried": {}}', '{"since": 1, "tried": []}'):
        (relay.BASE/"state.json").write_text(text)
        s = relay.load(); assert s["tried"] == {} and abs(s["since"] - REAL_TIME()) < 5, text
    del relay.print
    return f"{n} reads during 150 saves all saw a whole state; a crash before the swap kept the old one"

def fake_codex(d, body="exit 0"):
    d.mkdir(parents=True, exist_ok=True); f = d/"codex"
    f.write_text(f"#!/bin/sh\necho \"$$ $*\" >> '{d}/launches'\n{body}\n"); f.chmod(0o755)
    return d/"launches"

def iso(t): return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"

def session(sessions, sid, cwd, stopped_at, extra=()):
    now = REAL_TIME()
    rl = {"limit_id": "codex", "primary": {"used_percent": 100, "resets_at": now - 500}, "secondary": {"used_percent": 20, "resets_at": now + 86400}}
    lines = [{"type": "session_meta", "payload": {"id": sid, "cwd": str(cwd)}},
             {"type": "event_msg", "timestamp": iso(stopped_at - 1), "payload": {"type": "item_completed", "item": {"type": "UserMessage", "content": [{"text": "do the thing"}]}}},
             {"type": "event_msg", "timestamp": iso(stopped_at - 1), "payload": {"type": "token_count", "rate_limits": rl}},
             {"type": "event_msg", "timestamp": iso(stopped_at), "payload": {"type": "task_complete", "turn_id": "t1", "error": {"codex_error_info": "usage_limit_exceeded"}}}]
    d = Path(sessions)/"2027/01/01"; d.mkdir(parents=True, exist_ok=True)
    (d/f"{sid}.jsonl").write_text("\n".join([json.dumps(l) for l in lines] + list(extra)) + "\n")

def place(tmp, name):
    """A throwaway home with ~/Creator, a sessions folder, a state that is two days old, and no codex yet."""
    d = (tmp/name).resolve(); (d/"home/Creator/Shared").mkdir(parents=True); (d/"base").mkdir()
    (d/"base/state.json").write_text(json.dumps({"since": REAL_TIME() - 2 * 86400, "tried": {}}))
    env = dict(os.environ, HOME=str(d/"home"), RELAY_HOME=str(d/"base"), RELAY_SESSIONS=str(d/"sessions"),
               RELAY_CLAIMS=str(d/"home/Creator/Shared/relay-claims.txt"), RELAY_PATH=str(d/"bin"))
    env.pop("RELAY_CODEX", None)
    def run(*args): return subprocess.run([sys.executable, "-B", str(RELAY), *args], env=env, capture_output=True, text=True, timeout=120)
    return d, run

def missing_cli(tmp):  # Rule: when codex cannot be found nothing was launched, so nothing is claimed or recorded,
    # and once codex is on the search path the same stop is resumed.
    d, run = place(tmp, "nocli"); session(d/"sessions", "A", d/"home/Creator", REAL_TIME() - 3600)
    r = run("watch"); assert r.returncode == 0 and "not found" in r.stdout, r.stdout + r.stderr
    assert not (d/"home/Creator/Shared/relay-claims.txt").exists() or (d/"home/Creator/Shared/relay-claims.txt").read_text() == ""
    assert json.loads((d/"base/state.json").read_text())["tried"] == {}
    assert "| due |" in run("status").stdout
    log = fake_codex(d/"bin"); r = run("watch")
    assert len(log.read_text().splitlines()) == 1 and "resuming A" in r.stdout, r.stdout + r.stderr
    assert log.read_text().split()[1:4] == ["exec", "resume", "--ignore-user-config"]
    assert "already claimed or tried" in run("status").stdout
    return "no codex: nothing claimed or recorded; codex found on the search path: the stop was resumed once"

def many_at_once(tmp):  # Rule: one stop has one owner, and one watcher at most resumes, under real concurrent processes.
    d, run = place(tmp, "take"); session(d/"sessions", "A", d/"home/Creator", REAL_TIME() - 3600)
    with ThreadPoolExecutor(40) as pool: codes = list(pool.map(lambda _: run("take", "A").returncode, range(40)))
    assert codes.count(0) == 1 and len(set(codes)) == 2, codes
    d, run = place(tmp, "watch"); log = fake_codex(d/"bin", "sleep 2")
    for sid in "AB": session(d/"sessions", sid, d/"home/Creator", REAL_TIME() - 3600)
    with ThreadPoolExecutor(12) as pool: list(pool.map(lambda _: run("watch"), range(12)))
    assert len(log.read_text().splitlines()) == 1, log.read_text()
    assert run("watch").returncode == 0 and len(log.read_text().splitlines()) == 1      # and not again within 24 hours
    return "40 concurrent takes: 1 winner; 12 concurrent watches: 1 launch"

IGNORES_TERM = "import signal, sys, time, pathlib\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\npathlib.Path(sys.argv[1]).write_text('')\ntime.sleep(float(sys.argv[3]))\npathlib.Path(sys.argv[2]).write_text('')\n"

def alive(pid):
    try: os.kill(pid, 0); return True
    except ProcessLookupError: return False

def outlive(tmp):  # Rule: nothing of a resumed run outlives its cap: not a child that ignores SIGTERM, not when the
    # watcher is told to stop, and not when the watcher is killed outright.
    restore(); keep = relay.POLL, getattr(relay, "GRACE", 10), relay.RUN_SECONDS; relay.POLL, relay.GRACE = 0.2, 1
    script = tmp/"ignores.py"; script.write_text(IGNORES_TERM)
    def child(name, seconds=4): return [sys.executable, str(script), str(tmp/f"{name}.ready"), str(tmp/f"{name}.survived"), str(seconds)]
    def wait_for(path):
        until = time.monotonic() + 20
        while not path.exists(): assert time.monotonic() < until, path; time.sleep(0.05)
    # 1. The command itself ignores SIGTERM.
    relay.usage = lambda now: (60, 10) if (tmp/"a.ready").exists() else (10, 10)
    assert relay.bounded_run(child("a"), tmp) == "stopped at a limit"
    # 2. The command leaves on SIGTERM, a child of it ignores SIGTERM.
    relay.usage = lambda now: (60, 10) if (tmp/"b.ready").exists() else (10, 10)
    sh = lambda name: ["/bin/sh", "-c", " ".join(f"'{x}'" for x in child(name)) + " & wait"]
    assert relay.bounded_run(sh("b"), tmp) == "stopped at a limit"
    # 3. The command ends by itself and leaves a child behind.
    relay.usage = lambda now: (10, 10)
    assert relay.bounded_run(["/bin/sh", "-c", " ".join(f"'{x}'" for x in child("c")) + " & while [ ! -e '" + str(tmp/"c.ready") + "' ]; do sleep 0.1; done; exit 3"], tmp) == 3
    # 4 and 5. The watcher gets SIGTERM, then SIGKILL, while the run is going. 5 is stopped by the guard's clock.
    fork = multiprocessing.get_context("fork")
    for name, sig in (("d", signal.SIGTERM), ("e", signal.SIGKILL)):
        if sig == signal.SIGKILL: relay.RUN_SECONDS = 1
        watcher = fork.Process(target=relay.bounded_run, args=(sh(name) if sig == signal.SIGKILL else child(name), tmp))
        watcher.start(); wait_for(tmp/f"{name}.ready"); os.kill(watcher.pid, sig); watcher.join(20)
        assert not watcher.is_alive()
    time.sleep(6)
    survived = sorted(p.name for p in tmp.glob("*.survived"))
    relay.POLL, relay.GRACE, relay.RUN_SECONDS = keep; relay.usage = REAL_USAGE
    assert survived == [], survived
    return "a child ignoring SIGTERM, a left-behind child, and a watcher stopped or killed: nothing outlived the run"

def claim_lines(tmp):  # Rule: a stop is claimed once, whatever the key looks like and however the file's last line ends.
    restore(); relay.CLAIMS = tmp/"torn"; relay.CLAIMS.write_text("Z:t1 take")            # no final newline
    assert [relay.claim("A:t1", "x"), relay.claim("A:t1", "y"), relay.claim("Z:t1", "z")] == [True, False, False]
    assert relay.CLAIMS.read_text() == "Z:t1 take\nA:t1 x\n"
    relay.CLAIMS = tmp/"old"; relay.CLAIMS.write_text("id-1:turn_2 relay\nflag:0123abcdef:0 flag-job\n")   # lines from before
    assert not relay.claim("id-1:turn_2", "x") and not relay.claim("flag:0123abcdef:0", "x")
    r, n = random.Random(3), 0
    pieces = ["a", "b", "A", ":", "-", "_", "%", "%20", " ", "  ", "\t", "\n", "\r\n", "\x0b", "\x0c", "\x1c", "\x85", "\u00a0", "\u2028", "\u3000", "é", "e\u0301", "\ud800", "/", "#"]
    for case in range(300):
        relay.CLAIMS = tmp/f"odd{case}"
        keys = ["".join(r.choice(pieces) for _ in range(r.randint(0, 5))) for _ in range(r.randint(1, 30))]
        seen = set()
        for k in keys:
            assert relay.claim(k, "o") == (k not in seen), (case, k, keys)      # first time yes, every later time no
            seen.add(k); n += 1
        assert len(relay.CLAIMS.read_text().splitlines()) == len(seen)
    s = {"id": "a b", "turn": "t 1", "cwd": "/", "stopped": 0, "reset": 0}; relay.CLAIMS = tmp/"v"
    assert relay.claim(relay.key(s), "take") and relay.verdict(s, {"since": 0, "tried": {}}) == "already claimed or tried"
    return f"{n} claims with spaces, line breaks, empty and odd keys: each key won exactly once"

def odd_lines(tmp):  # Rule: a line that is not a usable record is skipped; the rest of the file still counts.
    restore(); keep, relay.SESSIONS = relay.SESSIONS, tmp/"odd-sessions"
    junk = ["null", "[]", "3", '"text"', "{", "", '{"payload": 5}', '{"payload": []}', '{"payload": {"rate_limits": []}}',
            '{"payload": {"rate_limits": {"primary": 7, "secondary": {}}}}', '{"payload": {"item": []}}', '{"type": "x", "payload": null}',
            '{"payload": {"item": {"type": "AgentMessage", "content": 5}, "type": "x"}}', '{"payload": {"type": "task_complete", "error": "no"}}',
            '{"payload": {"rate_limits": {"primary": {"used_percent": "x"}, "secondary": {"used_percent": 1}}, "type": "y"}}']
    stopped_at = int(REAL_TIME()) - 100; r = random.Random(5); d = relay.SESSIONS/"2027/01/01"
    for case in range(400):
        extra = [r.choice(junk) for _ in range(r.randint(0, 6))]
        session(relay.SESSIONS, "A", tmp, stopped_at)
        f = d/"A.jsonl"; lines = f.read_text().splitlines()
        for j in extra: lines.insert(r.randint(1, len(lines) - 1), j)      # after the first line, before the last
        f.write_text("\n".join(lines) + "\n")
        got = relay.read(f)
        assert got and (got["id"], got["turn"], got["stopped"], got["user"]) == ("A", "t1", stopped_at, "do the thing"), (case, extra, got)
        assert relay.usage(REAL_TIME()) == (0, 20), (case, extra)
    # A stop with no time, and usage with a missing figure, are unknown: skipped, and nothing may start.
    f.write_text("\n".join(json.dumps(x) for x in [{"type": "session_meta", "payload": {"id": "A", "cwd": str(tmp)}},
                 {"payload": {"type": "task_complete", "turn_id": "t", "error": {"codex_error_info": "usage_limit_exceeded"}}}]))
    assert relay.read(f) is None
    ev = lambda p, s: json.dumps({"timestamp": "2027-01-01T00", "payload": {"rate_limits": {"limit_id": "codex", "primary": p, "secondary": s}}})
    f.write_text(ev({"used_percent": 10}, {"used_percent": 20, "resets_at": 1}))
    assert relay.usage(REAL_TIME()) == (10, 0)                               # no reset time: the figure stands
    f.write_text(ev({"resets_at": 5}, {"used_percent": 20, "resets_at": 1}))
    assert relay.usage(REAL_TIME()) is None and not relay.within(relay.usage(REAL_TIME()))
    relay.SESSIONS = keep
    return "400 session files with odd lines mixed in read the same as without them"

def linked_home(tmp):  # Rule: a task inside ~/Creator may be resumed, also when ~/Creator is a link to another folder.
    real = tmp/"synced/Creator"; (real/"sub").mkdir(parents=True); (tmp/"home").mkdir(); (tmp/"home/Creator").symlink_to(real)
    (tmp/"elsewhere").mkdir()
    relay.ROOTS = [tmp/"home/Creator", tmp/"home/Projects"]
    want = {str(tmp/"home/Creator"): True, str(real): True, str(real/"sub"): True, str(tmp/"home/Creator/sub"): True,
            str(tmp/"elsewhere"): False, str(tmp/"synced"): False, str(tmp/"home"): False, "": False, str(real/"missing"): False}
    assert {c: relay.allowed(c) for c in want} == want
    return f"{len(want)} folders, inside and outside a linked ~/Creator"

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        for check in (claims, matches_lean, decision, parsing, daily, budget, stops, reading, limits, unproven, state_loss,
                      clock_back, atomic, missing_cli, many_at_once, outlive, claim_lines, odd_lines, linked_home):
            began = REAL_TIME(); text = check(Path(d))
            print("PASS", check.__name__, "-", text, f"({REAL_TIME() - began:.1f} s)", flush=True)
