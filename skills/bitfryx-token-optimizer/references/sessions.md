# Long sessions and handoffs

Every new message carries the whole conversation before it. A chat that has already gone
through several files, logs and tool outputs costs more on every turn, and old information
competes with new. Cutting at the right time and continuing in a fresh chat with a good handoff
is, day to day, the biggest saving.

## When to suggest a cut

- A deliverable or phase is done and what follows is something else.
- The topic changed (from one project to another, from a bug to a new feature).
- The conversation holds many large outputs (files, logs, workflows) that will not be needed
  again.
- The user says "let's continue tomorrow", "give me a summary", "I'll open a new chat".

Suggest it in one line without insisting; the decision is the user's.

## Handoff template (≤ 350 words)

```markdown
# Handoff — <project> — <date>
## Goal
<one or two lines: what we want and how we know it is done>
## Status
- Done and verified: …
- Done, not verified: …   ← always keep these two apart
## Decisions (with a one-line why)
- …
## Files touched
- path/file.py — what changed (function/area)
## Pending / blockers
- …
## Next concrete step
<the first action of the next chat, with the command or file>
## How to verify
<test or real data that confirms it>
```

No secrets or personal data. Use exact file and function names (they become search terms for
the next chat's `pack`). Write the handoff in the user's language.

## Where to put it

- If the project has an index: `bto.py -C PATH handoff save -` (the last 5 are kept) and the next
  `pack` includes it automatically.
- Otherwise: hand it over as a text block to paste when opening the new chat, or save it as
  `HANDOFF.md` in the repository if the user prefers.
- If the project is in a vault: `vault.py close PROJECT -` (see `vault.md`); all sessions are kept.
- Durable items (rules, constraints) also go to `remember`, because handoffs get replaced and
  memory does not.

## Opening the new chat

Paste the handoff and ask for the `pack` of the next step. Do not re-paste code or logs from the
previous chat: if needed, search for them again with `search` or trim them again.
