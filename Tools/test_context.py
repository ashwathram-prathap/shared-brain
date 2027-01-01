#!/usr/bin/env python3
"""Checks for the short startup view and the split rule files."""
import re
import subprocess
import unittest
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.dont_write_bytecode = True
loader = SourceFileLoader("context", str(ROOT / "Tools/context"))
ctx = module_from_spec(spec_from_loader("context", loader))
loader.exec_module(ctx)


def entries(text):
    return re.split(r"(?m)^(?=## )", text)[1:]


class Startup(unittest.TestCase):
    def test_handoff_keeps_newest_five_and_every_open(self):
        for n in range(12):
            for opens in ({7}, {0, 11}, set()):
                body = "# H\n\n" + "".join(f"## e{i}{' OPEN' if i in opens else ''}\n- x{i}\n" for i in range(n))
                out = ctx.brief("Shared/Handoff.md", body)
                full = {int(x) for x in re.findall(r"(?m)^- x(\d+)$", out)}
                self.assertEqual(full, set(range(min(5, n))))
                # Older OPEN entries: heading only, with the line it starts on.
                headed = {int(i): int(at) for i, at in re.findall(r"(?m)^## e(\d+) OPEN \(:(\d+)\)$", out)}
                self.assertEqual(set(headed), {i for i in opens if 5 <= i < n})
                for i, at in headed.items():
                    self.assertEqual(body.split("\n")[at - 1], f"## e{i} OPEN")
                self.assertEqual("older entries not shown" in out, n > len(full) + len(headed))

    def test_dated_lines_above_the_first_heading_are_entries(self):
        """Nothing lost or reordered, only the newest five shown, and no OPEN entry forgotten."""
        for n in range(12):
            for opened in range(-1, n):
                lines = [f"2026-12-31 · Review {i} · {'OPEN' if i == opened else 'DONE'} · x{i}y\n\n" for i in range(n)]
                body = "# Handoff\n\n" + "".join(lines) + "## A · OPEN\n2026-12-30 · inside A\n## B · DONE\nb\n"
                self.assertEqual("".join(ctx.split_entries(body)), body)
                out = ctx.brief("Shared/Handoff.md", body)
                shown = [i for i in range(n) if f"x{i}y" in out]
                self.assertEqual(shown, [i for i in range(n) if i < 5 or i == opened])
                self.assertIn("## A · OPEN", out)
                self.assertEqual("2026-12-30 · inside A" in out, n < 5)  # full only while among the newest five

    @unittest.skipUnless((Path.home() / ".elan/bin/lean").exists(), "Lean is not installed")
    def test_trimming_matches_the_lean_proof(self):
        """proofs/Startup.lean proves nothing vanishes. Every log of 0 to 9 entries, each OPEN or not, both trims."""
        cases, real = [], []
        for n in range(10):
            for bits in range(2 ** n):
                opens = [bits >> i & 1 for i in range(n)]
                body = "# H\n\n" + "".join(f"## e{i}e{' OPEN' if o else ''}\nx{i}x\n" for i, o in enumerate(opens))
                for keep, out in ((5, ctx.brief("Shared/Handoff.md", body)), (ctx.LOGS["Shared/Handoff.md"], ctx.shorten("Shared/Handoff.md", body))):
                    kept = [int(x) for x in re.findall(r"(?m)^x(\d+)x$", out)]
                    rest = [i for i in range(n) if i not in kept]
                    if keep == 5:
                        # The model's kept list is what is on screen: the newest five in full, older OPEN as headings.
                        headed = [int(x) for x in re.findall(r"(?m)^## e(\d+)e OPEN \(:\d+\)$", out)]
                        self.assertEqual(kept, [i for i in range(n) if i < 5])
                        self.assertEqual(headed, [i for i in range(5, n) if opens[i]])
                        kept += headed
                        rest = [i for i in range(n) if i not in kept]
                        self.assertEqual(f"({len(rest)} older" in out, bool(rest))
                    else: self.assertEqual([int(x) for x in re.findall(r"(?m)^- e(\d+)e", out)], rest)
                    cases.append(f"t {keep} " + " ".join(map(str, opens))); real.append(f"= {kept} / {rest}")
        r = subprocess.run([Path.home() / ".elan/bin/lean", "--run", ROOT / "Tools/proofs/Startup.lean"], input="\n".join(cases), capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr); self.assertNotIn("sorryAx", r.stdout)
        self.assertEqual([x for x in r.stdout.splitlines() if x.startswith("=")], real)

    def test_real_files(self):
        hand = (ROOT / "Shared/Handoff.md").read_text()
        out = ctx.brief("Shared/Handoff.md", hand)
        for i, e in enumerate(entries(hand)):
            first = e.splitlines()[0]
            if "OPEN" in first:
                self.assertIn(first, out)
        lines = hand.split("\n")
        for at in map(int, re.findall(r"(?m) \(:(\d+)\)$", out)):  # each number opens that whole section
            got = subprocess.run([sys.executable, "-B", ROOT / "Tools/lookup", "get", f"Shared/Handoff.md:{at}", "--max", "100000"],
                                 capture_output=True, text=True, cwd=ROOT).stdout
            section = [lines[at - 1], *__import__("itertools").takewhile(lambda x: not re.match(r"##? ", x), lines[at:])]
            for line in filter(str.strip, section):
                self.assertIn(line.strip(), got)
        bank = (ROOT / "Shared/Story Bank.md").read_text()
        out = ctx.brief("Shared/Story Bank.md", bank)
        for e in entries(bank):
            self.assertIn(e.splitlines()[0], out)
            if e.startswith("## Keep private"):
                for line in e.split("\n"):
                    self.assertIn(line, out)

    def test_rule_files_exist_and_are_linked(self):
        core = (ROOT / "AGENTS.md").read_text()
        for name in ("References", "Production", "Coordination", "Scripts"):
            self.assertIn(f"](Rules/{name}.md)", core)
            self.assertTrue((ROOT / f"Rules/{name}.md").is_file())


if __name__ == "__main__":
    unittest.main()
