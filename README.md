# shared-brain

I use Claude, Codex, Gemini and Kiro, and I wanted them working from the same notes without each one reading everything at the start of a chat. So they look things up instead. A group project where everyone reads the notes.

The AI assistants wrote the code, tests and proofs. I did the deciding and correcting.

This is a copy of my private folder with names removed. The notes in it are blank templates or made-up samples.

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

## Did it help?

In one test, run once each way, a new Claude chat held about 98,000 tokens after its start-of-chat reading before the change, and 47,000 after. On 14 questions with known answers, it scored 41 of 42 both before and after.

[CHECKS.md](CHECKS.md) has the other numbers, what is proven in Lean, and what was not checked (Linux and Windows, for a start).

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
