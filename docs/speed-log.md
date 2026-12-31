# Speed log

Sizes are characters. They are a stand-in for tokens. No change in answer quality or time was measured.

| Batch | What changed | Measured effect |
|---|---|---|
| 1 | Short core rules, search instead of load, short startup read | Claude start 70,432 to 22,019. Codex 66,945 to 18,941. Drafting extra 364,511+ to under 39,000 |
| 2 | Old flag reports shown as one line, retry limit, low effort for background checks, three unused Codex plugins off | Flag index 16,900 to 10,000. Plugin saving not measured |
| 3 | Rules needed only for some work moved out of the start files | AGENTS.md 5,852 to 4,727. CLAUDE.md 2,319 to 370. GEMINI.md 1,204 to 537 |
| 4 | Generated index added at startup so new rules and tools are seen | Costs about 1,300. Net after batches 3 and 4: Claude 20,753, Codex 19,622 |

## Where the cost still is
- Long chats: every step sends the whole history again. Start a new chat for a new topic.
- Tool and connector definitions loaded before the first message. These are account settings, not files.
