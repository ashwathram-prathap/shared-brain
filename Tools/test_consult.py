#!/usr/bin/env python3
"""Checks for Tools/consult with made-up assistants only. Run: python3 Tools/test_consult.py
Every run gets a throwaway home and a search path that holds nothing but the fake tools below,
so a real assistant is never started. Expected results are written from the messages a person would
read, not from the code."""
import os, re, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def world(tmp, name, tools):
    """A home and a folder of fake command line tools. Each logs that it was asked, then runs its body."""
    d = Path(tmp)/name; bin = d/"bin"; bin.mkdir(parents=True); (d/"home").mkdir()
    for tool, body in tools.items():
        (bin/tool).write_text("#!/bin/sh\ncase \"$1\" in auth|login) exit 0;; esac\n/bin/cat > /dev/null\n"
                              f"echo asked >> '{d}/{tool}.asked'\n{body}\n"); (bin/tool).chmod(0o755)
    env = {k: v for k, v in os.environ.items() if k not in ("CREATOR_CONSULT", "CONSULT_FALLBACK", "CONSULT_SIMULATE_LIMIT")}
    env.update(HOME=str(d/"home"), CONSULT_PATH=str(bin))
    def ask(who, question="what is 2+2?"):
        return subprocess.run([sys.executable, "-B", str(ROOT/"Tools/consult"), who], input=question, env=env,
                              capture_output=True, text=True, timeout=60)
    return d, ask

def fails_with(text): return f"echo '{text}' >&2; exit 2"

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        d, ask = world(tmp, "ok", {"claude": "echo four", "codex": "echo vier"})
        r = ask("claude"); assert (r.returncode, r.stdout.strip()) == (0, "four"), r.stderr
        assert not (d/"codex.asked").exists()
        print("PASS answer - the fake assistant that was asked answered, the other was not started")

        # Rule: only a usage limit sends the question on to the backup. Any other failure is reported as a failure.
        limit = ["You have hit your usage limit.", "Error 429: Too Many Requests", "RESOURCE_EXHAUSTED", "Quota exceeded for this model",
                 "rate limit reached, retry later", "You are out of credits", "quota: 0 left"]
        other = ["error: unknown option (see https://docs.example/quota-faq)", "see https://x.test/rate-limit-help for flags",
                 "read http://x.test/usage-limit and http://x.test/429", "unknown flag --quotation", "connection refused",
                 "model not found", "port 4290 is closed"]
        for n, text in enumerate(limit + other):
            d, ask = world(tmp, f"fail{n}", {"claude": fails_with(text), "codex": "echo vier"})
            r = ask("claude"); sent_on = (d/"codex.asked").exists()
            if text in limit: assert sent_on and r.returncode == 0 and r.stdout.strip() == "vier" and "Asking codex instead" in r.stderr, (text, r.stderr)
            else: assert not sent_on and r.returncode != 0 and "request failed" in r.stderr and r.stdout == "", (text, r.stderr, r.stdout)
        print(f"PASS limits only - {len(limit)} limit messages went to the backup, {len(other)} other failures did not")

        # Rule: a message may only point at files that exist in this repository.
        d, ask = world(tmp, "none", {})
        r = ask("claude"); assert r.returncode != 0 and "unavailable" in r.stderr
        named = re.findall(r"Tools/[\w.-]*\w", r.stderr)
        assert named and all((ROOT/x).exists() for x in named), named
        print("PASS missing tool - the message names", ", ".join(named), "which exists")
