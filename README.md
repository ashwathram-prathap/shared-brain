# shared-brain

One set of notes and tools that four AI assistants (Claude, Codex, Gemini, Kiro) share, built so that each one loads very little at the start of a chat and looks the rest up.

**This was built with AI assistants.** A person set the goals, made the decisions and supplied the corrections. AI assistants wrote the code, tests and proofs.

This repository is a cleaned copy of a private working folder. The code is the real code with names removed. Every note in it is a blank template or made-up sample data.

## What is here

| Piece | What it does |
|---|---|
| `Tools/lookup` | Searches the notes and returns only the matching entries. Corrections come first. |
| `Tools/context` | The short read at the start of a chat: open handoff items, headings and an index. |
| `Tools/consult` | One short question from one assistant to another. |
| `Tools/flag` | One assistant tells another about something. A Mac job (`flag run`, which you schedule yourself) has it checked without letting the checker change files. With `--watch`, Codex also plays a Reel the owner linked, in their signed-in Chrome; there, only its instructions stop it from acting. |
| `Tools/relay` | Resumes a Codex task that stopped at a usage limit, within spending limits. The first resume comes no sooner than 24 hours after setup. |
| `Tools/check` | Runs every test and fails if startup grows past its limit. Says whether the Lean proofs were checked. |
| `Tools/stats`, `Tools/clips`, `Tools/transcribe` | Own analytics from CSV files, safe working copies of video clips, local transcripts. |
| `extras/` | A screen recorder for real test runs, and the Blender script for a pixel-glasses intro. |
| `Tools/proofs`, `Tools/lookup_proofs.lean` | Lean 4 proofs of the parts where a mistake would matter. |

Adding a note, rule, tool, skill or assistant takes one step: [ADDING.md](ADDING.md).

## Results

Measured in characters on the private folder, not tokens, time or answer quality. See [the speed log](docs/speed-log.md).

| Read at the start of a chat | Before | After |
|---|---|---|
| Claude | 70,432 | 20,753 |
| Codex | 66,945 | 19,622 |
| Gemini and Kiro | 4,391 | 2,475 |
| Extra before drafting | 364,511 to 403,107 | 26,088 to 39,021 |

One test in real tokens (one run each): a new Claude chat held about 98,000 tokens after its start-of-chat reading before, and 47,000 after. About 39,000 of that is fixed overhead both times.

On 14 questions with answers known in advance, Claude scored 41 of 42 across three runs both before and after. Total tokens spent answering them showed no clear difference.

Later, on 2027-01-01: a lookup went from 5.3 to 7.5 seconds down to 0.34 (it had been walking hidden cache folders), with the same right answers on the test questions, and the startup notes went from 14,801 to 7,994 characters. Ranking changes were tried and not kept: they were within noise.

Instruction files are only part of what an assistant loads. Tool definitions and long chats cost more, and this repository does not shrink them.

## What is proven, tested and not checked

- **Proven in Lean, about a model of the code:** splitting notes into entries loses nothing; private entries never pass the public filter; a stopped task never gets two owners; automatic resumes are at least 24 hours apart, also when the saved state is lost, as long as the clock moves forward. No `sorry`, only Lean's standard axioms: the tests fail on either when Lean is installed.
- **Tested against the real code:** the Python is compared with the Lean models and with values worked out by hand.
- **Not checked:** whether word-matching finds every relevant note, how Gemini and Kiro answers compare, and anything on Linux or Windows. The check that runs on GitHub installs Lean first, so it runs the proofs too.

## Try it

Needs Python 3 and macOS. Clone to `~/Creator`, then:

```bash
Tools/check
```

```bash
Tools/lookup index
```

The Lean tests run when a Lean that works is found (`$LEAN`, `~/.elan/bin/lean`, or `lean` on the PATH). They need Lean 4.32 or newer: 4.28 fails on `Startup.lean`. Without one they are skipped and `Tools/check` says so. `consult` and `flag` need each assistant's own command line tool, signed in. `engine/` holds the background job code and `assistants.json`, the commands used to start each assistant. Read them before running them.

Before you schedule `Tools/relay watch` or `Tools/flag run` as a background job (this repository ships no job): as cloned, `engine/` sits inside the folder the assistants can edit, so an assistant could change what the job runs. Copy it out first, and again after each update:

```bash
mkdir -p ~/.local/share/creator-relay && cp engine/* ~/.local/share/creator-relay/
```

`Tools/relay`, `Tools/flag` and `Tools/consult` use that copy when it exists.

Gemini and Kiro see nothing until `.private-terms` exists: one name per line that must never reach them (see `.private-terms.example`). A name is matched as plain text, whatever its capitals, accents or spacing. Nothing checks the repository itself for those names before you publish it.

For Gemini and Kiro the question is passed as a command argument, so other accounts on the same Mac can see it in the process list while it runs. Claude and Codex get it on standard input.

[MIT](LICENSE).
