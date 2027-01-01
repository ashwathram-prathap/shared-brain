# Results and what was checked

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
