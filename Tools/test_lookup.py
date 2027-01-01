#!/usr/bin/env python3
"""Checks for Tools/lookup. Expected values come from hand calculation, the Lean model,
properties that must hold for any input, and facts read from the notes by hand."""
import math
import os
import random
import subprocess
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
loader = SourceFileLoader("lookup", str(TOOLS / "lookup"))
lk = module_from_spec(spec_from_loader("lookup", loader))
import sys
sys.dont_write_bytecode = True
loader.exec_module(lk)
os.environ.pop("CREATOR_LOOKUP_PUBLIC", None)
# A fixed list of made-up names, so the tests do not depend on anyone's private file.
lk.NEVER_PUBLIC = lk.re.compile("(?i)" + "|".join([r"\balexis\b", r"\brobin\b", r"\bcasey\b", r"\bjordan\b", "@alexis"] + lk.PRIVATE_PATTERNS))

PIECES = ["# T\n", "## Owner corrections\n", "### R01 · x\n", "- item\n", "  more\n", "1. one\n", "\n",
          "text\n", "|a|b|\n", "|--|--|\n", "```\n", "## Keep private\n", "r\r\n", "tail", "é ·\u2028z\n"]


class Math(unittest.TestCase):
    def test_bm25_by_hand(self):
        docs = [["a", "a", "b"], ["b", "c"], ["c", "c", "c", "c"]]
        # N=3, one doc has "a": idf = ln(1 + 2.5/1.5) = ln(8/3). Mean length 3, doc 0 length 3,
        # tf 2: 2*2.5 / (2 + 1.5) = 10/7.
        got = lk.bm25({"a": 1.0}, docs)
        self.assertAlmostEqual(got[0], math.log(8 / 3) * 10 / 7, places=12)
        self.assertEqual(got[1:], [0.0, 0.0])
        # "c" in two docs: idf = ln(1.6). Doc 1: len 2, tf 1: 2.5/(1+1.5*0.75) = 20/17.
        # Doc 2: len 4, tf 4: 10/(4+1.5*1.25) = 80/47.
        got = lk.bm25({"c": 1.0}, docs)
        self.assertAlmostEqual(got[1], math.log(1.6) * 20 / 17, places=12)
        self.assertAlmostEqual(got[2], math.log(1.6) * 80 / 47, places=12)

    @unittest.skipUnless((Path.home() / ".elan/bin/lean").exists(), "Lean is not installed")
    def test_split_matches_lean_model(self):
        out = subprocess.run([str(Path.home() / ".elan/bin/lean"), str(TOOLS / "lookup_proofs.lean")],
                             capture_output=True, text=True, check=True).stdout
        self.assertNotIn("sorry", out)
        rows = [r.split(" ", 1) for r in out.splitlines() if r[:1] in ("0", "1")]
        self.assertEqual(len(rows), 2 ** 11 - 2)
        for pattern, shape in rows:
            # "- n" starts an entry, "  n" continues one.
            body = "".join(("- " if c == "1" else "  ") + f"{i}\n" for i, c in enumerate(pattern))
            got = ";".join(",".join(l[2:] for l in text.splitlines()) for _, text in lk.split("x.md", body))
            self.assertEqual(got, shape, pattern)

    def test_nothing_lost_on_random_files(self):
        rng = random.Random(1)
        for i in range(4000):
            body = "".join(rng.choice(PIECES) for _ in range(rng.randrange(14)))
            for name in ("x.md", "x.csv", "x.txt"):
                if name == "x.csv" and rng.random() < 0.5:
                    body += '"two\nline",3\n'
                parts = lk.split(name, body)
                self.assertEqual("".join(t for _, t in parts), body, (name, body))
                line = 1
                for start, text in parts:
                    self.assertEqual(start, line)
                    line += len(text.splitlines(keepends=True)) if name != "x.csv" else text.count("\n") + (not text.endswith("\n"))

    def test_nothing_lost_on_real_notes(self):
        for name in lk.note_files(lk.ROOT):
            body = (lk.ROOT / name).read_text(encoding="utf-8-sig", errors="replace")
            self.assertEqual("".join(t for _, t in lk.split(name, body)), body, name)


class Privacy(unittest.TestCase):
    def test_opt_in_and_missing_names_list(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "Open.md").write_text("---\npublic: true\n---\n# B\n\n- zebra hook\n")
            (root / "Shut.md").write_text("# B\n\n- zebra pace\npublic: true\n")
            (root / ".private-terms").write_text("zorro\n")
            self.assertIsNone(lk.never_public(root / "nowhere"))
            got = lk.run(["--public", "zebra"], root)
            self.assertIn("Open.md", got)
            self.assertNotIn("Shut.md", got)
            keep, lk.NEVER_PUBLIC = lk.NEVER_PUBLIC, None
            try:
                self.assertNotIn("zebra", lk.run(["--public", "zebra"], root))
            finally:
                lk.NEVER_PUBLIC = keep

    def test_public_filter_truth_table(self):
        for name, path, listed in [("Shared/Meme Watch.md", ["M"], True), ("Shared/Handoff.md", ["H"], False),
                                   ("Shared/Tastebook.md", ["T", "Reference breakdowns"], True),
                                   ("Shared/Tastebook.md", ["T", "Owner corrections"], False),
                                   ("Shared/New file.md", ["N"], False), ("Shared/TikTok Guide.md", ["G"], False)]:
            for text, named in [("a hook", False), ("Alexis likes it", True), ("ask Robin", True),
                                ("a@b.co", True), ("see the brand page", False),
                                ("https://www.tiktok.com/@alexis", True), ("signed in on Chrome", True)]:
                self.assertEqual(lk.is_public(lk.Entry(name, 1, text, path, "")), listed and not named,
                                 (name, path, text))

    def test_random_private_text_never_printed(self):
        rng = random.Random(2)
        for round_ in range(150):
            with tempfile.TemporaryDirectory() as d:
                root, secrets = Path(d), []

                def secret():
                    secrets.append(f"zzsecret{len(secrets)}q")
                    return secrets[-1]
                (root / "Shared").mkdir()
                for name in ("Handoff.md", "Story Bank.md", "New.md", "Video Log.csv"):
                    (root / "Shared" / name).write_text(
                        "".join(f"## {secret()} hook\n- hook {secret()}\n" for _ in range(rng.randrange(1, 4))))
                (root / "Shared/Tastebook.md").write_text(
                    f"# T\n## Owner corrections\n- hook {secret()}\n## Reference breakdowns\n"
                    f"### R01\n- hook fine\n- hook Alexis {secret()}\n\n### Casey {secret()}\n- hook {secret()}\n")
                (root / "Shared/Meme Watch.md").write_text(
                    f"# M\n- hook ok\n- hook {secret()} mail a@b.co\n|h|Jordan|\n|-|-|\n|hook {secret()}|x|\n")
                out = ""
                for args in (["hook"], ["corrections"], ["map"], ["get", "R01"], ["get", "hook"],
                             ["get", "Reference breakdowns"], ["get", "Shared/Handoff.md:2"],
                             ["get", "Shared/Tastebook.md:3"], ["zzsecret0q"], ["-n", "99", "hook"]):
                    out += lk.run(["--public", "--max", "99999", *args], root)
                for s in secrets:
                    # A query is never echoed, so no secret may appear at all.
                    self.assertNotIn(s, out)
                self.assertIn("hook ok", out)
                self.assertIn("hook fine", out)

class Behaviour(unittest.TestCase):
    def test_new_and_changed_notes_are_found_at_once(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "a.md").write_text("- the mic is blue\n")
            self.assertIn("blue", lk.run(["mic"], root))
            (root / "a.md").write_text("- the mic is green\n")
            (root / "new.md").write_text("- tripod height\n")
            self.assertIn("green", lk.run(["mic"], root))
            self.assertIn("tripod", lk.run(["tripod"], root))

    def test_raw_transcripts_left_out(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "References/A").mkdir(parents=True)
            (root / "Transcripts").mkdir()
            (root / "References/A/vid.txt").write_text("zebra raw\n")
            (root / "References/A/Study.md").write_text("- zebra lesson\n")
            (root / "Transcripts/own.txt").write_text("zebra take\n")
            self.assertEqual(lk.note_files(root), ["References/A/Study.md", "Transcripts/own.txt"])
            self.assertNotIn("zebra raw", lk.run(["zebra"], root))

    def test_every_entry_reachable_by_line(self):
        pool = lk.visible(lk.entries(lk.ROOT), False)
        for e in pool[::7]:
            self.assertTrue(lk.show_get(pool, e.where, 10 ** 6).startswith(f"[{e.where}]"), e.where)

class TaskGuide(unittest.TestCase):
    def test_correction_before_old_claim_and_missing_source(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "Shared").mkdir()
            (root / "Shared/Tastebook.md").write_text("# Notes\n## Owner corrections\n- Retire the triangle logo.\n")
            (root / "Shared/Story Bank.md").write_text("- Keep the triangle logo.\n")
            out = lk.run(["task", "edit", "triangle"], root)
            self.assertLess(out.index("Retire the triangle"), out.index("Keep the triangle"))
            self.assertIn("Shared/Editing Plan.md — missing", out)
            self.assertIn("Shared/Story Bank.md:1", out)
            self.assertIn("Shared/Tastebook.md:3", out)
            self.assertIn("no keyword match", out)
            self.assertNotIn("triangle", lk.run(["--public", "task", "edit", "triangle"], root))

    def test_all_preview_counts(self):
        for size in range(1, 18):
            pool = [lk.Entry("Shared/Tastebook.md", i+1, "triangle", ["Owner corrections"] if i%3==0 else ["Other"], "")
                    for i in range(size)]
            fixes = (size+2)//3
            for n in range(0, size+2):
                out = lk.task_guide(pool, "edit", "triangle", n, 99999)
                shown = min(n, size-fixes)
                self.assertIn(f"previews {shown}/{size-fixes}. Corrections shown separately: {fixes}.", out)
                self.assertEqual(out.count("[Shared/Tastebook.md:"), fixes+shown)
                self.assertEqual(out.count("lookup matches"), int(shown+fixes<size))

    def test_private_section_and_complete_locations(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/"Shared").mkdir()
            (root/"Shared/Meme Watch.md").write_text("# Notes\n## Keep private\n- triangle hidden\n## Safe\n" + "- triangle usable\n"*12)
            for args in (["matches","triangle"], ["get","Keep private"], ["triangle"]):
                out = lk.run(["--public", *args], root)
                self.assertNotIn("hidden", out)
                self.assertNotIn("Meme Watch.md:3\n", out)
            got = lk.run(["--public","matches","triangle"], root)
            self.assertEqual(set(got.splitlines()), {f"Shared/Meme Watch.md:{i}" for i in range(5,17)})

    def test_walk_that_skips_hidden_folders_misses_nothing(self):
        """The plain way (list everything, then filter) is the reference, on random folder trees."""
        rng = random.Random(7)
        dirs = ["a", ".venv", "Shared", "Projects", "_Template", "licences", "b.c"]
        names = ["n.md", ".h.md", "x.TXT", "y.csv", "z.py", "F-LICENSE.txt", "g-MIT.md", "plain"]
        for _ in range(40):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                for _ in range(rng.randrange(1, 40)):
                    p = root.joinpath(*rng.choices(dirs, k=rng.randrange(4)), rng.choice(names))
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_text("x")
                want = []
                for p in root.rglob("*"):
                    rel = p.relative_to(root)
                    if (p.is_file() and p.suffix.lower() in (".md", ".txt", ".csv")
                            and not any(x.startswith(".") for x in rel.parts)
                            and rel.parts[:2] != ("Projects", "_Template")
                            and not p.stem.endswith(("-LICENSE", "-MIT")) and not lk.raw_source(rel)):
                        want.append(rel.as_posix())
                self.assertEqual(sorted(lk.note_files(root)), sorted(want))

    def test_short_location_list_can_be_read_back(self):
        """Every file:line comes back exactly once, each file named once, best file first."""
        rng = random.Random(3)
        for _ in range(3000):
            found = [lk.Entry(rng.choice(["a.md", "Shared/Story Bank.md", "d/e f.csv"]), n, "x", (), "")
                     for n in rng.sample(range(1, 999), rng.randrange(1, 9))]
            groups = [g.rsplit(":", 1) for g in lk.where_list(found).split("; ")]
            self.assertEqual([n for n, _ in groups], list(dict.fromkeys(e.name for e in found)))
            back = [(n, int(x)) for n, at in groups for x in at.split(",")]
            self.assertEqual(sorted(back), sorted((e.name, e.line) for e in found))
            self.assertLessEqual(len(lk.where_list(found)), len("; ".join(e.where for e in found)))

if __name__ == "__main__":
    unittest.main()
