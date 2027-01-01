# Adding things

Each takes one step. Then run `Tools/check`.

| Add | Do this |
|---|---|
| Book or topic | Drop a .md file anywhere in Creator. Lookup finds it. To let Gemini and Kiro read it, start it with `---`, `public: true`, `---`. They see nothing until `.private-terms` exists (copy `.private-terms.example`). |
| Rule | One file in Rules/ whose first line is `When: ...`. |
| Tool | One script in Tools/ with no extension and a one-line description under the first line. |
| Skill | One folder Skills/NAME/ with SKILL.md and a `description:` line. |
| Assistant | One entry in assistants.json: the copy in ~/.local/share/creator-relay/ if you made one (see the README), else engine/. It is public-only unless you say otherwise. |
