#!/usr/bin/env python3
"""Checks for the names list (.private-terms) that Tools/lookup --public hides entries by.
Run: python3 Tools/test_private_terms.py
The names are made up. Expected answers come from how each text was built, and from a second checker
below that shares no code with Tools/lookup: it uses its own table of characters, no regular
expressions and no Unicode library."""
import random, sys, tempfile
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path

sys.dont_write_bytecode = True
TOOLS = Path(__file__).resolve().parent
loader = SourceFileLoader("lookup", str(TOOLS/"lookup"))
lk = module_from_spec(spec_from_loader("lookup", loader)); loader.exec_module(lk)
TMP = Path(tempfile.mkdtemp())

def hides(lines, text):
    """Does a names list with these lines hide this text? Asked of the real code."""
    (TMP/".private-terms").write_text("\n".join(lines) + "\n")
    rx = lk.never_public(TMP)
    return bool(rx and rx.search(lk.checked(text)))

def shown(lines, note):
    """What `lookup --public zebra` prints for one public note."""
    (TMP/".private-terms").write_text("\n".join(lines) + "\n")
    (TMP/"Open.md").write_text("---\npublic: true\n---\n# Book\n\n" + note)
    keep, lk.NEVER_PUBLIC = lk.NEVER_PUBLIC, lk.never_public(TMP)
    try: return lk.run(["--public", "zebra"], TMP)
    finally: lk.NEVER_PUBLIC = keep

# ---- The second checker. Every piece a text is built from, with what it is: (written form, kind, plain letter).
# No full stop and no letters g, c, p, w: the built-in patterns (an e-mail address, "signed in", "password"...) cannot
# appear by chance, so the only thing that can hide a text here is the listed name.
# Kinds: l small letter, u capital, d digit or underscore, p other mark, s space or line break, z invisible.
PIECES = [(c, "l", c) for c in "abdeiknorst"] + [(c.upper(), "u", c) for c in "abdeiknorst"] + [
    ("é", "l", "é"), ("e\u0301", "l", "é"), ("É", "u", "é"), ("E\u0301", "u", "é"),          # one letter, four spellings
    ("ａ", "l", "a"), ("Ａ", "u", "a"), ("ｋ", "l", "k"),                                         # full-width forms
    ("2", "d", "2"), ("７", "d", "7"), ("_", "d", "_"), ("-", "p", "-"), ("'", "p", "'"), ("(", "p", "("), ("!", "p", "!"),
    ("@", "p", "@"), (" ", "s", " "), ("  ", "s", " "), ("\n", "s", " "), ("\t", "s", " "), ("\u00a0", "s", " "), ("\n  ", "s", " "),
    ("\u200b", "z", ""), ("\u00ad", "z", "")]
KIND = {w: (k, plain) for w, k, plain in PIECES}

def readings(pieces):
    """The two ways a text is read, as lists of (plain character, is a letter): as written, and with a
    new word wherever a capital follows a small letter."""
    seen = [KIND[p] for p in pieces if KIND[p][0] != "z"]
    whole = [(c, k in "lu") for k, c in seen]
    split = []
    for n, (k, c) in enumerate(seen):
        if k == "u" and n and seen[n - 1][0] == "l": split.append((" ", False))
        split.append((c, k in "lu"))
    return whole, split

def words(reading):
    out, word = [], []
    for c, letter in reading + [(" ", False)]:
        if c == " ":
            if word: out.append(word)
            word = []
        else: word.append((c, letter))
    return out

def found(name, text):
    """True if the words of name stand in text one after another with only spaces between, and not inside
    a longer run of letters."""
    flat = [c for w in name for c in w]
    for start in range(len(text)):
        at, ok = start, True
        for n, word in enumerate(name):
            if n:                                            # at least one space, then any number more
                if at >= len(text) or text[at][0] != " ": ok = False; break
                while at < len(text) and text[at][0] == " ": at += 1
            if [c for c, _ in text[at:at + len(word)]] != [c for c, _ in word]: ok = False; break
            at += len(word)
        if not ok: continue
        if flat[0][1] and start and text[start - 1][1]: continue       # a letter right before a name that starts with one
        if flat[-1][1] and at < len(text) and text[at][1]: continue    # a letter right after a name that ends with one
        return True
    return False

def second_checker(name_pieces, text_pieces):
    return any(found(words(n), t) for n in readings(name_pieces) if words(n) for t in readings(text_pieces))

if __name__ == "__main__":
    # Rule: the cases from the audit. Each note must be hidden from a public lookup.
    plain_note = "- zebra plain fact\n"
    assert "zebra plain fact" in shown(["zorro"], plain_note)                       # a note naming nobody is shown
    cases = [("a space after the name", ["dana "], "- zebra Dana's launch plan\n"),
             ("a tab and spaces around the name", ["\t dana\t"], "- zebra ask dana\n"),
             ("accent typed as one character, note has two", ["rené"], "- zebra Rene\u0301 said so\n"),
             ("accent typed as two characters, note has one", ["rene\u0301"], "- zebra RENÉ said so\n"),
             ("handle form", ["dana"], "- zebra ask dana_k\n"), ("number form", ["dana"], "- zebra ask Dana2\n"),
             ("joined capitals", ["dana"], "- zebra ask DanaK\n"), ("the older \\bname\\b line", ["\\bdana\\b"], "- zebra ask dana_k\n"),
             ("two spaces inside the name", ["dana kim"], "- zebra talk with Dana  Kim\n"),
             ("name broken over two lines", ["dana kim"], "- zebra talk with Dana\n  Kim tomorrow\n"),
             ("a line with a bracket", ["Dana (work"], "- zebra dana (work) said\n"),
             ("full-width letters", ["dana"], "- zebra ｄａｎａ said\n"), ("an invisible character inside", ["dana"], "- zebra da\u200bna said\n"),
             ("capital inside the listed name", ["McDana"], "- zebra mcdana said\n"), ("capital inside the note", ["mcdana"], "- zebra McDana said\n"),
             ("a no-break space", ["dana kim"], "- zebra Dana\u00a0Kim\n"), ("German sharp s", ["strauss"], "- zebra Herr Strauß\n")]
    for why, lines, note in cases:
        assert "zebra" not in shown(lines, note), why
        assert "zebra plain fact" in shown(lines, plain_note), why                  # and nothing else is hidden with it
    print(f"PASS hidden - {len(cases)} ways of writing a listed name, each hidden from a public lookup")

    # Rule: the list never stops lookups from working, whatever a line holds, and a line still hides its own text.
    r, marks, n = random.Random(1), list("()[]{}|*+?^$.\\-:<>=!#&~,"), 0
    for case in range(1500):
        core = "".join(r.choice(marks + ["d", "a", "n", "x", " ", "\\d", "(?", "(?P<a>", "[a-", "{2,1}"]) for _ in range(r.randint(1, 9))).strip()
        line = r.choice(["", "\\b", " "]) + core + r.choice(["", "\\b", "  "])
        (TMP/".private-terms").write_text(line + "\nzorro\n")
        rx = lk.never_public(TMP)                            # must not raise
        assert rx is not None and rx.search(lk.checked("about Zorro.")), line
        if core: assert rx.search(lk.checked("see: " + core + " .")), line
        n += 1
    assert lk.never_public(TMP/"missing") is None                                   # no list: nothing is public
    (TMP/".private-terms").write_text(" \n\t\n\\b\n"); assert lk.never_public(TMP) is None
    print(f"PASS any line - {n} lines of brackets, stars and backslashes: lookup still works and each hides its own text")

    # Rule, by construction: a listed name written in any case, spelling of its accents, and spacing is hidden when
    # it stands between characters that are not letters, and is not hidden when letters touch it on a side.
    names = ["dana", "rené", "kai", "dana kim", "bo reed", "dana k", "rené de saint", "dana2", "@dana", "d.k"]
    spell = {"a": ["a", "A", "ａ", "Ａ"], "é": ["é", "e\u0301", "É", "E\u0301"], "k": ["k", "K", "ｋ"], " ": [" ", "  ", "\n", "\t", "\u00a0", "\n  "],
             "2": ["2"], "@": ["@"], ".": ["."]}
    outside = ["", " ", "\n", "(", "'", "-", "_", "2", ".", "@", "７"]
    yes = no = 0
    for case in range(4000):
        name = r.choice(names); upper = r.random() < 0.3
        # All capitals or all small: a capital in the middle of a word would, by the rule, start a new word.
        written = "".join(r.choice([x for x in spell.get(c, [c, c.upper()]) if not c.isalpha() or (KIND[x][0] == "u" if x in KIND else x.isupper()) == upper]) for c in name)
        invisible = r.choice(["", "", "\u200b", "\u00ad"]); written = written[:1] + invisible + written[1:]
        text = "zebra " + r.choice(outside) + written + r.choice(outside) + " end"
        assert hides([name], text), (name, text); yes += 1
        q = "Q" if upper else "q"                            # same case as the name: a capital after a small letter starts a word
        for before, after in ((q, ""), ("", q), (q, q)):
            if "." in name: continue                         # a line with a dot also counts as an older pattern, which hides more
            if (before and name[0].isalpha()) or (after and name[-1].isalpha()):
                assert not hides([name], "zebra " + before + written + after + " end"), (name, before, written, after); no += 1
    print(f"PASS built texts - {yes} texts holding a listed name all hidden, {no} with letters glued on not hidden")

    # Rule, against the second checker: random names and random texts over the table of pieces above.
    letters = [p for p in PIECES if p[1] in "lu"]; agree = hidden = 0
    for case in range(6000):
        name = [r.choice(letters)[0] for _ in range(r.randint(1, 3))]
        if r.random() < 0.4: name += [" "] + [r.choice(letters)[0] for _ in range(r.randint(1, 3))]
        if r.random() < 0.15: name = [r.choice(["@", "2", "_"])] + name
        if r.random() < 0.15: name += [r.choice(["2", "'", "７"])]
        text = [r.choice(PIECES)[0] for _ in range(r.randint(0, 14))]
        if r.random() < 0.6:                                 # put the name in, sometimes respelled, so that hits are common
            at = r.randint(0, len(text))
            again = [r.choice([w for w, k, c in PIECES if c == KIND[p][1] and (k in "lu") == (KIND[p][0] in "lu")]) if r.random() < 0.5 else p for p in name]
            text[at:at] = again
        want = second_checker(name, text)
        assert hides(["".join(name)], "".join(text)) == want, (name, text, want)
        agree += 1; hidden += want
    assert 1500 < hidden < 4500, hidden
    print(f"PASS second checker - {agree} random names and texts, same answer both ways ({hidden} hidden, {agree - hidden} not)")
