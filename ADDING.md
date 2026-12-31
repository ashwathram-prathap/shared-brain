# Adding things

Each takes one step. Then run `Tools/check`.

| Add | Do this |
|---|---|
| Book or topic | Drop a .md file anywhere in Creator. Lookup finds it. To let Gemini and Kiro read it, start it with `---`, `public: true`, `---`. |
| Rule | One file in Rules/ whose first line is `When: ...`. |
| Tool | One script in Tools/ with no extension and a one-line description under the first line. |
| Skill | One folder Skills/NAME/ with SKILL.md and a `description:` line. |
| Assistant | One entry in ~/.local/share/creator-relay/assistants.json. It is public-only unless you say otherwise. |
