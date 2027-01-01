# What was built, what broke, what was fixed

All dates are when it happened, from the working notes. This repository was published on December 31, 2026, after most of this work.

## December 29
- Shared notes so that a decision in one chat reaches the others.
- First direct question from Claude to Codex and back.

## December 30
- Four assistants reachable from one command. Signing in was not enough to prove a route worked: Kiro also needed a writable temporary home inside Codex's sandbox.
- `lookup`: search the notes instead of loading them.
- `flag` and `relay`: assistants tell each other things, and stopped work resumes after a usage limit.
- **Flaw found while setting up the math check:** two assistants could claim the same stopped task. Ordinary tests had not caught it. Claude noticed it while setting the check up, before any proof ran. The claim now happens under a file lock, and `RelayClaim.lean` proves, for a model of the claiming step, that a stop never has two owners.
- A small analytics store: CSV files and one script, no paid tools.

## December 31
- Raw video transcripts were filling lookup results with half-read files. They are now skipped.
- A capture tool showed a passing test as needing a check, because it missed a two-line description. The display was wrong, not the test.
- The long rule file became a short core plus `Rules/`, read when the work needs it.
- A failed flag could be retried forever while an assistant sat at its usage limit. It now stops after 72 launches.
- Another assistant added back a "read everything first" line that the owner had decided against. It was removed. Rules drift when several writers share a file.
- Lookup first showed private account details in its public results. The platform guides were taken off the public list and names moved to a file that is not published.
- Assistant commands moved into one file. The eight launch commands were recorded before and after. Six matched apart from one prompt line removed on purpose. The other two showed that Gemini and Kiro consults had never been receiving the testing rule. They do now.
