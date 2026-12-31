#!/usr/bin/env python3
"""Resume Codex tasks that stopped at a usage limit, once the limit resets.

  relay status        stopped tasks and when each can resume
  relay watch         resume at most one that is due (launchd runs this)
  relay take <id>     claim a stopped task for another assistant and show where it stopped
  relay claim <id>    stop auto-resume for a task
"""
import datetime, fcntl, json, os, signal, subprocess, sys, time
from pathlib import Path

HOME = Path.home()
BASE = Path(os.getenv("RELAY_HOME", HOME/".local/share/creator-relay"))
SESSIONS = Path(os.getenv("RELAY_SESSIONS", HOME/".codex/sessions"))
CLAIMS = Path(os.getenv("RELAY_CLAIMS", HOME/"Creator/Shared/relay-claims.txt"))
CODEX = os.getenv("RELAY_CODEX", "/opt/homebrew/bin/codex")
ROOTS = [HOME/"Creator", HOME/"Projects"]   # only these folders are ever resumed
PROMPT = ("Your previous turn stopped at a usage limit that has now reset. This is an automatic resume with "
          "no one watching and no network for commands. First read Shared/Handoff.md if present and check what "
          "is already done. If another assistant took this task over or it is finished, say so and stop. "
          "Otherwise continue only the unfinished local work. Never post, send, publish, buy or delete; "
          "leave such steps for the owner.")

def read(path):
    """Return the stopped-at-limit state of one session, or None."""
    meta, limits, stop, user, agent = None, None, None, "", ""
    for line in open(path, errors="ignore"):
        try: d = json.loads(line)
        except ValueError: continue
        p = d.get("payload") or {}; kind = p.get("type")
        if d.get("type") == "session_meta" and meta is None: meta = p
        if p.get("rate_limits") and p["rate_limits"].get("primary"): limits = p["rate_limits"]
        item = p.get("item") or {}
        if item.get("type") in ("UserMessage", "AgentMessage"):
            text = " ".join(c.get("text", "") for c in item.get("content", []) if isinstance(c, dict))
            if item["type"] == "UserMessage": user, stop = text, None
            else: agent = text
        if kind in ("task_started", "turn_aborted"): stop = None
        if kind == "task_complete":
            err = p.get("error") or {}
            stop = (p.get("turn_id"), d.get("timestamp")) if err.get("codex_error_info") == "usage_limit_exceeded" else None
    if not (meta and stop): return None
    if meta.get("thread_source") not in (None, "user"): return None   # skip subagents
    full = [w["resets_at"] for w in ((limits or {}).get(k) for k in ("primary", "secondary"))
            if w and w.get("used_percent", 0) >= 100 and w.get("resets_at")]
    when = datetime.datetime.fromisoformat(stop[1].replace("Z", "+00:00")).timestamp()
    return {"id": meta.get("id"), "cwd": meta.get("cwd", ""), "turn": stop[0], "stopped": when,
            "reset": max(full) if full else None, "user": user, "agent": agent}

def stopped():
    cutoff = time.time() - 8*86400
    for f in sorted(SESSIONS.glob("*/*/*/*.jsonl")):
        if f.stat().st_mtime >= cutoff:
            s = read(f)
            if s: yield s

def load():
    try: return json.loads((BASE/"state.json").read_text())
    except (OSError, ValueError): return {"since": time.time(), "tried": {}}

def save(state):
    BASE.mkdir(parents=True, exist_ok=True)
    (BASE/"state.json").write_text(json.dumps(state))

def key(s): return f"{s['id']}:{s['turn']}"          # one stop of one task

def claimed():
    try: return {l.split()[0] for l in CLAIMS.read_text().splitlines() if l.strip()}
    except OSError: return set()

def claim(k, owner):
    """Give stop k to owner. True for exactly one caller: the check and the append share one lock."""
    with open(CLAIMS, "a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        if any(l.split()[0] == k for l in f.read().splitlines() if l.strip()): return False
        f.write(f"{k} {owner}\n")
        f.flush()
        return True

def allowed(cwd):
    p = Path(cwd).resolve()
    return p.is_dir() and any(p == r or r in p.parents for r in ROOTS)

def verdict(s, state):
    if key(s) in claimed(): return "already claimed or tried"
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
            r = (d.get("payload") or {}).get("rate_limits") or {}
            if r.get("primary") and r.get("secondary") and r.get("limit_id") in (None, "codex"):
                if not best or d["timestamp"] > best[0]: best = (d["timestamp"], r)
    if not best: return None
    return tuple(0 if best[1][k]["resets_at"] <= now else best[1][k]["used_percent"] for k in ("primary", "secondary"))

def within(u): return u is not None and u[0] < WINDOW_CAP and u[1] < WEEK_CAP

def may_start(now, last, u): return within(u) and (last is None or now - last >= GAP_SECONDS)

def may_continue(elapsed, u): return within(u) and elapsed < RUN_SECONDS

def bounded_run(cmd, cwd):
    """Run cmd, stopping its whole process group when a limit is reached. Returns the exit code or why."""
    start = time.time()
    p = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, start_new_session=True)
    while True:
        try: return p.wait(timeout=POLL)
        except subprocess.TimeoutExpired: pass
        if not may_continue(time.time() - start, usage(time.time())):
            for sig in (signal.SIGTERM, signal.SIGKILL):
                try: os.killpg(p.pid, sig); p.wait(timeout=10); break
                except ProcessLookupError: break
                except subprocess.TimeoutExpired: pass
            return "stopped at a limit"

def watch():
    BASE.mkdir(parents=True, exist_ok=True)
    lock = open(BASE/"lock", "w")
    try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError: return                      # a resume is already running
    state = load(); save(state)
    last = max((at for tries in state["tried"].values() for _, at in tries), default=None)
    if not may_start(time.time(), last, usage(time.time())): return
    for s in stopped():
        if verdict(s, state) != "due" or not claim(key(s), "relay"): continue
        state["tried"].setdefault(s["id"], []).append([s["turn"], time.time()]); save(state)
        print(time.ctime(), "resuming", s["id"], flush=True); notify("Resuming a Codex task after the limit reset.")
        cmd = [CODEX, "exec", "resume", "--ignore-user-config", "--ignore-rules", "--skip-git-repo-check",
               "--disable", "apps", "--disable", "plugins", "--disable", "computer_use",
               "--disable", "browser_use", "--web-search", "disabled",
               "-c", 'sandbox_mode="workspace-write"', "-c", "sandbox_workspace_write.network_access=false",
               "-c", 'approval_policy="never"', "-c", 'model_reasoning_effort="low"',
               "-c", "model_auto_compact_token_limit=100000", s["id"], PROMPT]
        try:
            code = bounded_run(cmd, s["cwd"])
        except OSError as e:
            code = type(e).__name__
        print(time.ctime(), "finished", s["id"], code, flush=True)
        notify("Codex resume finished." if code == 0 else "Codex resume failed. Check relay status.")
        return                                  # one task per run

def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "watch": return watch()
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
