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
                got = {int(x) for x in re.findall(r"(?m)^- x(\d+)$", out)}
                want = set(range(min(5, n))) | {i for i in opens if i < n}
                self.assertEqual(got, want)
                self.assertEqual("older entries not shown" in out, n > len(want))

    def test_real_files(self):
        hand = (ROOT / "Shared/Handoff.md").read_text()
        out = ctx.brief("Shared/Handoff.md", hand)
        for e in entries(hand):
            if "OPEN" in e.splitlines()[0]:
                for line in e.split("\n"):
                    self.assertIn(line, out)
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
