#!/usr/bin/env python3
"""Flag rules checked against expectations written by hand. Run: python3 Tools/test_flag.py"""
import collections, importlib.util, multiprocessing, os, random, tempfile
from pathlib import Path
tmp = tempfile.mkdtemp(); os.environ["FLAG_SHARED"] = tmp; os.environ["RELAY_HOME"] = tmp
spec = importlib.util.spec_from_file_location("flag", Path(__file__).resolve().parents[1]/"engine/flag.py")
flag = importlib.util.module_from_spec(spec); spec.loader.exec_module(flag)

def adder(n):
    order = list(range(100)); random.Random(n).shuffle(order)
    return [(k, flag.add("claude", "t", f"https://x.test/{k}", "w")[1]) for k in order]

runs = []
def fake(item, folder):
    runs.append(item["id"]); return int(item["url"].rsplit("/", 1)[1]) % 10 != 0, "report"

if __name__ == "__main__":
    n = flag.normalize
    same = ["https://www.instagram.com/p/AbC/", "https://instagram.com/reel/AbC?igsh=zz", "http://INSTAGRAM.com/p/AbC?utm_source=x"]
    assert {n(u) for u in same} == {"https://instagram.com/p/AbC"}
    assert n("https://youtube.com/watch?v=1") != n("https://youtube.com/watch?v=2")
    assert n("https://instagram.com/p/abc") != n("https://instagram.com/p/ABC")
    for bad in ("file:///etc/passwd", "javascript:1", "instagram.com/p/x", ""):
        try: n(bad); raise SystemExit("accepted " + bad)
        except ValueError: pass
    print("PASS links")
    with multiprocessing.get_context("fork").Pool(12) as pool: out = pool.map(adder, range(12))
    made = collections.Counter(k for r in out for k, new in r if new)
    assert sorted(made) == list(range(100)) and set(made.values()) == {1} and len(flag.items()) == 100
    print("PASS no duplicates - 1200 concurrent adds, 100 flags")
    flag.run(fake)
    c = collections.Counter(i["status"] for i in flag.items())
    assert len(runs) == 100 and len(set(runs)) == 100 and c == {"reported": 90, "open": 10}, c
    flag.run(fake); assert len(runs) == 100          # failures wait an hour; reports are not redone
    real = flag.time.time
    for later in (3601, 7202, 90000):
        flag.time.time = lambda later=later: real() + later; flag.run(fake)
    c = collections.Counter(i["status"] for i in flag.items())
    assert c == {"reported": 90, "failed": 10} and len(runs) == 90 + 10 * 3, (c, len(runs))
    print("PASS handled once, at most 3 tries - 90 reported, 10 failed after 3")
    flag.time.time = real
    fid, _ = flag.add("codex", "t", "https://x.test/limited", "w")
    for hour in range(8):
        flag.time.time = lambda hour=hour: real() + 100000 + hour * 3601
        flag.run(lambda i, d: (False, "You've hit your usage limit.") if hour < 7 else (True, "ok"))
    i = next(i for i in flag.items() if i["id"] == fid)
    assert (i["status"], i["tries"], i["attempts"]) == ("reported", 1, 8), i
    print("PASS limit waits - 7 hours at a limit, then handled")
    flag.time.time = real
    stuck, _ = flag.add("codex", "t", "https://x.test/stuck", "w")
    for hour in range(flag.MAX_LAUNCHES + 20):
        flag.time.time = lambda hour=hour: real() + 200000 + hour * 3601
        flag.run(lambda i, d: (False, "usage limit"))
    i = next(i for i in flag.items() if i["id"] == stuck)
    assert (i["status"], i["attempts"], i["tries"]) == ("failed", flag.MAX_LAUNCHES, 0), i
    print("PASS stuck limit - stopped after", flag.MAX_LAUNCHES, "launches")
    flag.time.time = real
    flag.linked_by_owner = lambda url: url.endswith("/mine")
    seen = []
    def watcher(i, d): seen.append(i["url"]); return True, "saw it"
    a, _ = flag.add("claude", "t", "https://x.test/mine", "w", watch=True)
    b, _ = flag.add("claude", "t", "https://x.test/stranger", "w", watch=True)
    got = {}
    flag.run(lambda i, d: (got.__setitem__(i["id"], i.get("watched")) or True, "r"), watcher); flag.run(None, watcher)
    assert seen == ["https://x.test/mine"] and got == {a: "saw it", b: None}, (seen, got)
    flag.add("claude", "codex", "https://x.test/pong", "w")
    try: flag.add("codex", "claude", "https://x.test/pong", "w"); raise SystemExit("bounced back")
    except ValueError: pass
    print("PASS reels - watched once, only the owner's links, no sending back")
    r, _ = flag.add("claude", "t", "https://x.test/again/mine", "w")
    passes = []
    flag.run(lambda i, d: (i["id"] == r and passes.append(i.get("watched")) or True, "r"), watcher)
    assert flag.add("claude", "t", "https://x.test/again/mine", "w", watch=True) == (r, True)
    flag.run(lambda i, d: (i["id"] == r and passes.append(i.get("watched")) or True, "r"), watcher)
    assert passes == [None, "saw it"], passes
    assert flag.add("claude", "t", "https://x.test/again/mine", "w", watch=True) == (r, False)
    print("PASS second pass - a reported reel is watched and handled once more, no third time")
    q, _ = flag.add("claude", "t", "https://x.test/broken/mine", "w", watch=True)
    tries = []
    def broken(i, d): tries.append(i["id"]); return False, "CANNOT watch"
    for later in (0, 3601, 7202):
        flag.time.time = lambda later=later: real() + 200000 + later
        flag.run(lambda i, d: (True, "r"), broken)
    i = next(i for i in flag.items() if i["id"] == q)
    assert tries == [q] and i["status"] == "needs-watch" and flag.take(i, "codex"), (tries, i["status"])
    print("PASS failed watch - tried once, left for a Codex chat to take")

# Codex pause: expected answer written from the rule itself, all 32 cases, each checked against the code.
import itertools
switch = Path(tmp)/"codex-paused"
assert flag.relay.BASE == Path(tmp)                       # never reads the real switch
for on, to, watch, seen in itertools.product((False, True), flag.WHO, (False, True), (False, True)):
    switch.write_text("") if on else switch.unlink(missing_ok=True)
    item = {"for": to, "watch": watch, **({"watched": "text"} if seen else {})}
    want = on and (to == "codex" or (watch and not seen))  # these are the only two paths that start Codex
    assert flag.codex_paused(item) == want, (on, item)
switch.unlink(missing_ok=True)
print("PASS codex pause - 32 of 32 cases")
