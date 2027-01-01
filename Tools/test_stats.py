#!/usr/bin/env python3
"""Checks for Tools/stats. Every expected number is worked out by hand in the comment beside it."""
import os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HEAD = "date_checked,platform,metric,window,value\n"


def stats(account, mark="", seed="0"):
    """Output of Tools/stats over a made-up account.csv, in a folder of its own."""
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        (root / "Tools").mkdir(); (root / "Analytics").mkdir()
        shutil.copy(ROOT / "Tools/stats", root / "Tools/stats")
        (root / "Analytics/account.csv").write_bytes((mark + account).encode("utf-8"))
        (root / "Analytics/post_stats.csv").write_text("date_checked,post_id,metric,value\n")
        (root / "Analytics/posts.csv").write_text("post_id,published_toronto,topic\n")
        r = subprocess.run([sys.executable, "-B", root / "Tools/stats"], capture_output=True, text=True, timeout=60,
                           env={**os.environ, "PYTHONHASHSEED": seed})
        return r.returncode, r.stdout, r.stderr


class Stats(unittest.TestCase):
    def test_changes_are_exact(self):
        for old, new, change in (("1000000", "3234567", "+2234567"),        # 3,234,567 - 1,000,000
                                 ("1150.5", "1200", "+49.5"),               # 1200 - 1150.5
                                 ("0.1", "0.3", "+0.2"),                    # not 0.19999999999999998
                                 ("100", "112", "+12"), ("112", "100", "-12"), ("5", "5", "+0"),
                                 ("1", "123456789012345678901", "+123456789012345678900")):
            code, out, err = stats(HEAD + f"2027-01-01,yt,views,28d,{old}\n2027-01-08,yt,views,28d,{new}\n")
            self.assertEqual(code, 0, err)
            self.assertIn(f"yt views [28d] = {new} ({change} since 2027-01-01)", out)

    def test_random_whole_numbers(self):
        import random
        rng = random.Random(20270101)
        for _ in range(40):
            a, b = rng.randint(0, 10 ** rng.randint(1, 12)), rng.randint(0, 10 ** rng.randint(1, 12))
            _, out, _ = stats(HEAD + f"2027-01-01,yt,views,28d,{a}\n2027-01-08,yt,views,28d,{b}\n")
            self.assertIn(f"= {b} ({'+' if b >= a else '-'}{abs(b - a)} since", out)   # whole-number subtraction

    def test_a_value_that_is_not_a_number_shows_no_change(self):
        for odd in ("missing", "1,200", "nan"):
            code, out, err = stats(HEAD + f'2027-01-01,yt,views,28d,100\n2027-01-08,yt,views,28d,"{odd}"\n')
            self.assertEqual(code, 0, err)
            self.assertIn(f"yt views [28d] = {odd}\n", out)

    def test_a_file_saved_by_excel_is_read(self):
        code, out, err = stats(HEAD + "2027-01-01,yt,views,28d,7\n", mark="\ufeff")
        self.assertEqual(code, 0, err)
        self.assertIn("yt views [28d] = 7", out)

    def test_a_short_row_is_named(self):
        code, out, err = stats(HEAD + "2027-01-01,yt,views,28d,7\n2027-01-08,yt,views\n")
        self.assertEqual(code, 1)
        self.assertIn("account.csv line 3 has too few columns", err)       # heading is line 1
        self.assertNotIn("Traceback", err)

    def test_the_heading_date_is_the_same_every_run(self):
        data = HEAD + "2027-01-01,yt,views,28d,7\n2027-01-08,yt,subs,28d,9\n"   # one reading each: a tie
        outs = {stats(data, seed=str(seed))[1] for seed in range(8)}
        self.assertEqual(len(outs), 1)
        self.assertIn("ACCOUNTS (checked 2027-01-08 unless marked)", outs.pop())  # the newer of the two


if __name__ == "__main__":
    unittest.main()
