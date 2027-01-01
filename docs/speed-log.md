# Speed log

Sizes are characters, a stand-in for tokens, except where tokens are named. No time saving was measured.

| Batch | What changed | Measured effect |
|---|---|---|
| 1 | Short core rules, search instead of load, short startup read | Claude start 70,432 to 22,019. Codex 66,945 to 18,941. Drafting extra 364,511+ to under 39,000 |
| 2 | Old flag reports shown as one line, retry limit, low effort for background checks, three unused Codex plugins off | Flag index 16,900 to 10,000. Plugin saving not measured |
| 3 | Rules needed only for some work moved out of the start files | AGENTS.md 5,852 to 4,727. CLAUDE.md 2,319 to 370. GEMINI.md 1,204 to 537 |
| 4 | Generated index added at startup so new rules and tools are seen | Costs about 1,300. Net after batches 3 and 4: Claude 20,753, Codex 19,622 |

| 5 | Sweep of small costs: shorter rules and startup preambles, corrections list names its file once, `map` no longer cut off | Startup 12,838 to 12,469 |

A change to make the resume job skip files faster was tried, measured at no gain and undone.

## Measured in tokens, and answer quality
- New chat after its start-of-chat reading: about 98,000 tokens before, 47,000 after (one run each, about 39,000 fixed in both).
- 14 known-answer questions, three runs each: 41 of 42 before and 41 of 42 after. No clear difference in total tokens to answer them.
- The test found a contradiction between two rules about who may schedule posts. A test question caught what reading the files had not.

## Where the cost still is
- Long chats: every step sends the whole history again. Start a new chat for a new topic.
- Tool and connector definitions loaded before the first message. These are account settings, not files.

Batch 6 (2027-01-01): lookup and context skip hidden cache folders, word endings are cached, repeated file names are written once, older open handoff entries show their heading at startup, and `get file:line` on a section heading opens the section. Lookup 5.3 to 7.5 s down to 0.34 s on a busy Mac; same right answers (106 of 140 and 88 of 136, before and after); startup 14,801 to 7,994 characters. Ranking changes and leaving licence files out were tried and not kept.
