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
sys.path.insert(0, str(ROOT / "Tools"))
import lean_path
LEAN, NO_LEAN = lean_path.find()   # no Lean, or elan without a toolchain: the Lean comparison is skipped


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
        if not LEAN: self.skipTest(NO_LEAN + " (the checks above ran; only the comparison with the Lean model is skipped)")
        r = subprocess.run([LEAN, "--run", ROOT / "Tools/proofs/Startup.lean"], input="\n".join(cases), capture_output=True, text=True)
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


class Paging(unittest.TestCase):
    """Expected values come from the sizes themselves, not from the paging code."""
    MORE = "=== (continued)\n"

    def test_one_very_long_line_ends_and_is_all_there(self):
        # 7000 x "word " is 35,000 characters on one line. It used to loop for ever.
        blocks = ["=== Notes.md\n" + "word " * 7000]
        pages = ctx.paginate(blocks)
        self.assertEqual(len(pages), 2)                     # 35,014 characters cannot fit one page of 29,500
        self.assertEqual("".join(pages).replace(self.MORE, ""), blocks[0] + "\n")

    def test_random_blocks_fit_and_nothing_is_lost(self):
        import random
        rng = random.Random(20270101)
        for case in range(300):
            body = rng.choice([50, 200, 1000, ctx.PART - ctx.TRAILER])
            blocks = []
            for _ in range(rng.randint(0, 6)):
                lines = ["é" * rng.choice([0, 1, 7, 40, body - 1, body, body + 1, 3 * body]) for _ in range(rng.randint(1, 8))]
                blocks.append(f"=== f{case}\n" + "\n".join(lines))
            pages = ctx.paginate(blocks, body)
            for page in pages:
                self.assertLessEqual(len(page), body)
            self.assertEqual("".join(pages).replace(self.MORE, ""), "".join(b + "\n" for b in blocks))

    def test_every_printed_page_is_under_the_limit(self):
        """The whole output of a page, trailer and "Next:" line included, stays at or under PART."""
        import random, shutil, tempfile
        rng = random.Random(7)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            shutil.copytree(ROOT / "Tools", root / "Tools", ignore=shutil.ignore_patterns("test_*", "__pycache__"))
            (root / "Notes.md").write_text("# N\n\n" + "".join("- " + "né " * rng.randint(1, 60) + "\n" for _ in range(1500))
                                           + "- " + "Ω" * 70000 + "\n", encoding="utf-8")
            part, total, seen, snapshot = 1, None, "", []
            while total is None or part <= total:
                r = subprocess.run([sys.executable, "-B", root / "Tools/context", "--full", "--part", str(part), *snapshot],
                                   capture_output=True, text=True, timeout=60, env={"HOME": d, "PATH": "/usr/bin:/bin"})
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertLessEqual(len(r.stdout), ctx.PART)
                total = int(re.search(r"--- Part \d+ of (\d+)\.", r.stdout)[1])
                m = re.search(r"--snapshot (\S+)", r.stdout)
                snapshot = ["--snapshot", m[1]] if m else []
                seen += r.stdout
                part += 1
            self.assertGreater(total, 3)
            self.assertEqual(seen.count("Ω"), 70000)        # the long line arrived whole, across pages

    def test_a_missing_startup_file_is_said_not_crashed_on(self):
        import shutil, tempfile
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            shutil.copytree(ROOT / "Tools", root / "Tools", ignore=shutil.ignore_patterns("test_*", "__pycache__"))
            (root / "Shared").mkdir()
            for name in ctx.START[1:]:
                (root / name).write_text("# T\n\n- kept line\n")
            r = subprocess.run([sys.executable, "-B", root / "Tools/context", "--start"], capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn(f"=== {ctx.START[0]}\n(this file does not exist)", r.stdout)
            for name in ctx.START[1:]:
                self.assertIn(f"=== {name}\n", r.stdout)      # the files that do exist are still shown


class Check(unittest.TestCase):
    def copy(self, d):
        import shutil
        root = Path(d) / "repo"
        shutil.copytree(ROOT, root, ignore=shutil.ignore_patterns(".git", "test_*", "__pycache__"))
        return root

    def run_check(self, root):
        return subprocess.run([sys.executable, "-B", root / "Tools/check"], capture_output=True, text=True, timeout=120)

    def test_check_fails_when_a_startup_command_crashes(self):
        """A crash prints nothing. Nothing is 0 characters, and 0 is under every limit: that must not pass."""
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            root = self.copy(d)
            self.assertEqual(self.run_check(root).returncode, 0)            # the untouched copy passes
            tool = root / "Tools/context"
            tool.write_text(tool.read_text().replace("def main():", "def main():\n    raise RuntimeError('broken')", 1))
            r = self.run_check(root)
            self.assertEqual(r.returncode, 1)
            self.assertIn("PROBLEM: Tools/context --start failed", r.stdout)

    def test_check_fails_when_a_rule_file_is_missing(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            root = self.copy(d)
            (root / "GEMINI.md").unlink()
            r = self.run_check(root)
            self.assertEqual(r.returncode, 1)
            self.assertIn("PROBLEM: GEMINI.md is missing", r.stdout)


if __name__ == "__main__":
    unittest.main()
