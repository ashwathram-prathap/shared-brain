#!/usr/bin/env python3
"""Checks the relay against rules written independently of its code. Run: python3 Tools/test_relay.py"""
import collections, importlib.util, itertools, json, multiprocessing, random, subprocess, tempfile, time
from pathlib import Path

spec = importlib.util.spec_from_file_location("relay", Path(__file__).resolve().parents[1]/"engine/relay.py")
relay = importlib.util.module_from_spec(spec); spec.loader.exec_module(relay)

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
    if not (Path.home()/".elan/bin/lean").exists(): return "SKIPPED, Lean is not installed"
    proof = Path(__file__).resolve().parent/"proofs/RelayClaim.lean"
    lean, r, total = Path.home()/".elan/bin/lean", random.Random(7), 0
    for n in range(20):
        ops = [f"id{r.randint(0, 8)}:turn{r.randint(0, 3)}" for _ in range(r.randint(1, 80))]
        out = subprocess.run([lean, "--run", proof], input="\n".join(ops), capture_output=True, text=True, check=True)
        model = [l for l in out.stdout.splitlines() if l in ("0", "1")]
        relay.CLAIMS = tmp/f"m{n}"
        assert model == [str(int(relay.claim(k, f"o{i}"))) for i, k in enumerate(ops)]
        total += len(ops)
    return f"{total} claims agree with the Lean model"

def budget(tmp):  # Rule: the shipped limits answer like the proven Lean model, on both sides of every edge.
    if not (Path.home()/".elan/bin/lean").exists(): return "SKIPPED, Lean is not installed"
    proof = Path(__file__).resolve().parent/"proofs/RelayBudget.lean"
    r, rows = random.Random(11), []
    for p, w, gap, e in itertools.product([0, 49, 50, 100], [0, 69, 70, 100], [None, 86399, 86400], [0, 1199, 1200]):
        rows.append((200000, None if gap is None else 200000 - gap, p, w, e))
    for _ in range(2000):
        now = r.randint(100000, 400000)
        rows.append((now, r.choice([None, now - r.randint(0, 100000)]), r.randint(0, 100), r.randint(0, 100), r.randint(0, 2000)))
    text = "\n".join(f"{n} {'-' if l is None else l} {p} {w} {e}" for n, l, p, w, e in rows)
    out = subprocess.run([Path.home()/".elan/bin/lean", "--run", proof], input=text, capture_output=True, text=True, check=True)
    model = [x for x in out.stdout.splitlines() if x in ("00", "01", "10", "11")]
    real = [f"{int(relay.may_start(n, l, (p, w)))}{int(relay.may_continue(e, (p, w)))}" for n, l, p, w, e in rows]
    assert model == real and not relay.within(None)
    return f"{len(rows)} limit decisions agree with the Lean model"

def stops(tmp):  # Rule: a run is ended at a limit, children included, and left alone otherwise.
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

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        for check in (claims, matches_lean, decision, parsing, daily, budget, stops, reading):
            print("PASS", check.__name__, "-", check(Path(d)))
