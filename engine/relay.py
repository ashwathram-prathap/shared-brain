#!/usr/bin/env python3
"""Resume Codex tasks that stopped at a usage limit, once the limit resets.

  relay status        stopped tasks and when each can resume
  relay watch         resume at most one that is due (launchd runs this)
  relay take <id>     claim a stopped task for another assistant and show where it stopped
  relay claim <id>    stop auto-resume for a task

Nothing is resumed in the first 24 hours after setup, or after the saved state is lost or damaged.
(relay guard is internal: it runs the resumed command and ends it when its time is up.)
"""
import datetime, fcntl, json, os, shutil, signal, subprocess, sys, time
from pathlib import Path

HOME = Path.home()
BASE = Path(os.getenv("RELAY_HOME", HOME/".local/share/creator-relay"))
SESSIONS = Path(os.getenv("RELAY_SESSIONS", HOME/".codex/sessions"))
CLAIMS = Path(os.getenv("RELAY_CLAIMS", HOME/"Creator/Shared/relay-claims.txt"))
CODEX = os.getenv("RELAY_CODEX")          # a full path; without it codex is looked up on PATH below
PATH = os.getenv("RELAY_PATH", f"{HOME}/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin")
ROOTS = [HOME/"Creator", HOME/"Projects"]   # only these folders are ever resumed
PROMPT = ("Your previous turn stopped at a usage limit that has now reset. This is an automatic resume with "
          "no one watching and no network for commands. First read Shared/Handoff.md if present and check what "
          "is already done. If another assistant took this task over or it is finished, say so and stop. "
          "Otherwise continue only the unfinished local work. Never post, send, publish, buy or delete; "
          "leave such steps for the owner.")

def find(name, override=None):
    """Full path of a command line tool, or None. Asked before anything is claimed or recorded."""
    return shutil.which(override or name, path=PATH)

def obj(x): return x if isinstance(x, dict) else {}      # an odd line or field reads as empty, never as a crash

def num(x): return isinstance(x, (int, float)) and not isinstance(x, bool) and x == x

def read(path):
    """Return the stopped-at-limit state of one session, or None."""
    meta, limits, stop, user, agent = None, None, None, "", ""
    for line in open(path, errors="ignore"):
        try: d = json.loads(line)
        except ValueError: continue
        if not isinstance(d, dict): continue
        p = obj(d.get("payload")); kind = p.get("type")
        if d.get("type") == "session_meta" and meta is None: meta = p
        if obj(obj(p.get("rate_limits")).get("primary")): limits = p["rate_limits"]
        item = obj(p.get("item"))
        if item.get("type") in ("UserMessage", "AgentMessage"):
            content = item.get("content") if isinstance(item.get("content"), list) else []
            text = " ".join(str(c.get("text", "")) for c in content if isinstance(c, dict))
            if item["type"] == "UserMessage": user, stop = text, None
            else: agent = text
        if kind in ("task_started", "turn_aborted"): stop = None
        if kind == "task_complete":
            err = obj(p.get("error"))
            stop = (p.get("turn_id"), d.get("timestamp")) if err.get("codex_error_info") == "usage_limit_exceeded" else None
    if not (meta and stop): return None
    if meta.get("thread_source") not in (None, "user"): return None   # skip subagents
    full = [w["resets_at"] for w in (obj((limits or {}).get(k)) for k in ("primary", "secondary"))
            if num(w.get("used_percent")) and w["used_percent"] >= 100 and num(w.get("resets_at")) and w["resets_at"]]
    try: when = datetime.datetime.fromisoformat(stop[1].replace("Z", "+00:00")).timestamp()
    except (AttributeError, TypeError, ValueError): return None       # a stop with no readable time is skipped
    return {"id": meta.get("id"), "cwd": str(meta.get("cwd") or ""), "turn": stop[0], "stopped": when,
            "reset": max(full) if full else None, "user": user, "agent": agent}

def stopped():
    cutoff = time.time() - 8*86400
    for f in sorted(SESSIONS.glob("*/*/*/*.jsonl")):
        if f.stat().st_mtime >= cutoff:
            s = read(f)
            if s: yield s

def usable(state):
    return (isinstance(state, dict) and num(state.get("since")) and isinstance(state.get("tried"), dict)
            and all(isinstance(v, list) and all(isinstance(t, list) and len(t) == 2 and num(t[1]) for t in v)
                    for v in state["tried"].values()))

def load():
    """The saved state. A missing or damaged file gives a new one that starts now. watch() resumes nothing
    until GAP_SECONDS after `since`, so a lost record can never allow a second resume within a day."""
    try: state = json.loads((BASE/"state.json").read_text())
    except FileNotFoundError: return {"since": time.time(), "tried": {}}
    except (OSError, ValueError): state = None
    if usable(state): return state
    print(time.ctime(), "state.json could not be read: no automatic resume for the next 24 hours", file=sys.stderr, flush=True)
    return {"since": time.time(), "tried": {}}

def save(state):
    """Write a whole new file, force it to disk, then swap it in. A crash leaves the old file or the new one."""
    BASE.mkdir(parents=True, exist_ok=True)
    tmp = BASE/"state.json.tmp"                      # one writer at a time: watch() holds the lock
    with open(tmp, "w") as f:
        f.write(json.dumps(state)); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, BASE/"state.json")
    try:
        d = os.open(BASE, os.O_RDONLY)
        try: os.fsync(d)                             # the swap itself
        finally: os.close(d)
    except OSError: pass

def key(s): return f"{s['id']}:{s['turn']}"          # one stop of one task

def enc(k):
    """A key as the claims file holds it: one word on one line, never empty, and different keys stay
    different. Ordinary keys (id:turn) are written as they are."""
    return "".join(f"%{ord(c):06X}" if c == "%" or c.isspace() or not c.isprintable() else c for c in str(k)) or "%"

def claimed():
    try: return {l.split()[0] for l in CLAIMS.read_text().splitlines() if l.strip()}
    except OSError: return set()

def claim(k, owner):
    """Give stop k to owner. True for exactly one caller: the check and the append share one lock."""
    with open(CLAIMS, "a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0); text = f.read()
        if enc(k) in {l.split()[0] for l in text.splitlines() if l.strip()}: return False
        # A last line left without its newline (a torn write, an editor) must not swallow this one.
        f.write(("" if not text or text.endswith("\n") else "\n") + f"{enc(k)} {owner}\n")
        f.flush(); os.fsync(f.fileno())
        return True

def allowed(cwd):
    if not cwd: return False
    p = Path(cwd).resolve(); roots = [r.resolve() for r in ROOTS]      # ~/Creator may itself be a link
    return p.is_dir() and any(p == r or r in p.parents for r in roots)

def verdict(s, state):
    if enc(key(s)) in claimed(): return "already claimed or tried"
    if s["stopped"] < state["since"]: return "stopped before auto-resume was set up"
    if not allowed(s["cwd"]): return "outside Creator and Projects"
    done = state["tried"].get(s["id"], [])
    if s["turn"] in [t for t, _ in done]: return "already tried once; needs a person"
    if len([1 for _, at in done if at > time.time()-86400]) >= 3: return "3 resumes today; needs a person"
    if not s["reset"]: return "no reset time recorded; needs a person"
    if time.time() < s["reset"] + 120: return "waiting for reset"
    return "due"

def clock(t): return time.strftime("%a %H:%M", time.localtime(t)) if t else "unknown"

def notify(text):
    if not os.getenv("RELAY_HOME"):
        subprocess.run(["osascript", "-e", f'display notification "{text}" with title "Relay"'], capture_output=True)

# Limits on automatic resumes, so they cannot drain the plan. Proven in Tools/proofs/RelayBudget.lean.
WINDOW_CAP, WEEK_CAP, RUN_SECONDS, GAP_SECONDS, POLL = 50, 70, 1200, 86400, 15

def usage(now):
    """(5-hour %, weekly %) from the newest record, or None. A window past its reset counts as 0."""
    best = None
    for f in SESSIONS.glob("*/*/*/*.jsonl"):
        if f.stat().st_mtime < now - 8*86400: continue
        for line in open(f, errors="ignore"):
            if '"rate_limits"' not in line: continue
            try: d = json.loads(line)
            except ValueError: continue
            r = obj(obj(obj(d).get("payload")).get("rate_limits"))
            if (obj(r.get("primary")) and obj(r.get("secondary")) and r.get("limit_id") in (None, "codex")
                    and isinstance(d.get("timestamp"), str)):
                if not best or d["timestamp"] > best[0]: best = (d["timestamp"], r)
    if not best: return None
    out = []
    for k in ("primary", "secondary"):
        used, reset = best[1][k].get("used_percent"), best[1][k].get("resets_at")
        if not num(used): return None                # unknown usage: nothing starts or continues
        out.append(0 if num(reset) and reset <= now else used)
    return tuple(out)

def within(u): return u is not None and u[0] < WINDOW_CAP and u[1] < WEEK_CAP

def may_start(now, last, u): return within(u) and (last is None or now - last >= GAP_SECONDS)

def may_continue(elapsed, u): return within(u) and elapsed < RUN_SECONDS

GRACE = 10   # seconds between SIGTERM and SIGKILL

def end(p):
    """Stop everything left in the run's process group: SIGTERM, up to GRACE seconds, then SIGKILL."""
    try: os.killpg(p.pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError): return              # nothing is left
    until = time.monotonic() + GRACE
    while time.monotonic() < until:
        p.poll()                                                      # so that an emptied group reads as gone
        try: os.killpg(p.pid, 0)
        except (ProcessLookupError, PermissionError): return
        time.sleep(0.1)
    try: os.killpg(p.pid, signal.SIGKILL)                             # for whatever ignored SIGTERM
    except (ProcessLookupError, PermissionError): pass
    try: p.wait(timeout=GRACE)
    except subprocess.TimeoutExpired: pass

def guard(seconds, cmd):
    """Run cmd inside this process group and end the whole group after `seconds`, even if the watcher
    that started it has been killed. Exits with cmd's exit code, or 127 if cmd could not be started."""
    try: p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL)
    except OSError as e: print(type(e).__name__, cmd[0], file=sys.stderr); sys.exit(127)
    signal.signal(signal.SIGTERM, signal.SIG_IGN)    # a SIGTERM to the group is for cmd; this leaves when cmd does
    try: code = p.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        code = 124
        os.killpg(0, signal.SIGTERM)
        try: p.wait(timeout=GRACE)
        except subprocess.TimeoutExpired: pass
        os.killpg(0, signal.SIGKILL)                 # ends this process as well
    sys.exit(code if code >= 0 else 128 - code)

def bounded_run(cmd, cwd):
    """Run cmd in its own process group and stop the whole group when a limit is reached, when this
    watcher is told to stop, and when cmd itself ends. Returns the exit code or why."""
    start, p = time.time(), None
    def told_to_stop(sig, frame): raise SystemExit(128 + sig)
    signals = (signal.SIGTERM, signal.SIGHUP, signal.SIGINT)
    try: old = {s: signal.signal(s, told_to_stop) for s in signals}
    except ValueError: old = {}                      # not the main thread: no handlers, the guard still applies
    try:
        # The guard is a second limit on time, for a watcher that dies without warning (SIGKILL, crash).
        p = subprocess.Popen([sys.executable, os.path.abspath(__file__), "guard", str(RUN_SECONDS + 2*POLL), *cmd],
                             cwd=cwd, stdin=subprocess.DEVNULL, start_new_session=True)
        while True:
            try: return p.wait(timeout=POLL)
            except subprocess.TimeoutExpired: pass
            if not may_continue(time.time() - start, usage(time.time())): return "stopped at a limit"
    finally:
        for s in old: signal.signal(s, signal.SIG_IGN)               # finish stopping the group undisturbed
        if p: end(p)
        for s, h in old.items(): signal.signal(s, h)

def watch():
    BASE.mkdir(parents=True, exist_ok=True)
    lock = open(BASE/"lock", "w")
    try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError: return                      # a resume is already running
    state = load(); save(state)
    # A new state counts its own start as a resume: what came before it is unknown.
    last = max([state["since"], *(at for tries in state["tried"].values() for _, at in tries)])
    if not may_start(time.time(), last, usage(time.time())): return
    for s in stopped():
        if verdict(s, state) != "due": continue
        codex = find("codex", CODEX)
        if not codex:                           # nothing claimed, nothing recorded: the stop stays due
            print(time.ctime(), "codex not found on", PATH, "- nothing resumed", flush=True); return
        if not claim(key(s), "relay"): continue
        state["tried"].setdefault(s["id"], []).append([s["turn"], time.time()]); save(state)
        print(time.ctime(), "resuming", s["id"], flush=True); notify("Resuming a Codex task after the limit reset.")
        cmd = [codex, "exec", "resume", "--ignore-user-config", "--ignore-rules", "--skip-git-repo-check",
               "--disable", "apps", "--disable", "plugins", "--disable", "computer_use",
               "--disable", "browser_use", "--web-search", "disabled",
               "-c", 'sandbox_mode="workspace-write"', "-c", "sandbox_workspace_write.network_access=false",
               "-c", 'approval_policy="never"', "-c", 'model_reasoning_effort="low"',
               "-c", "model_auto_compact_token_limit=100000", s["id"], PROMPT]
        try:
            code = bounded_run(cmd, s["cwd"])
        except OSError as e:                    # nothing ran: the day's one resume is not used up
            code = type(e).__name__
            state["tried"][s["id"]].pop(); save(state)
        print(time.ctime(), "finished", s["id"], code, flush=True)
        notify("Codex resume finished." if code == 0 else "Codex resume failed. Check relay status.")
        return                                  # one task per run

def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "watch": return watch()
    if cmd == "guard" and len(sys.argv) > 3: return guard(float(sys.argv[2]), sys.argv[3:])
    if cmd == "status":
        state, found = load(), list(stopped())
        for s in found: print(s["id"], "| reset", clock(s["reset"]), "|", verdict(s, state), "|", s["user"][:60].replace("\n", " "))
        if not found: print("No Codex task is stopped at a usage limit.")
        return
    if cmd in ("take", "claim") and len(sys.argv) == 3:
        match = [s for s in stopped() if s["id"] == sys.argv[2]]
        if not match: sys.exit("That task is not stopped at a limit.")
        s = match[0]
        if not claim(key(s), cmd): sys.exit("Already claimed. Do not start on it.")
        if cmd == "take":
            print("Folder:", s["cwd"], "\n\nLast request:\n" + s["user"][-3000:], "\n\nLast update:\n" + s["agent"][-3000:],
                  "\n\nCheck Shared/Handoff.md, verify what is done, and do not repeat anything posted or sent.")
        return
    sys.exit(__doc__)

if __name__ == "__main__": main()
