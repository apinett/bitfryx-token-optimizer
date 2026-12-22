# Vault mode: memory shared across chats and projects

A vault is a folder of Markdown notes, one subfolder per project plus `_global`. It opens in
Obsidian or any editor. It normally lives in a **private** Git repository so every device and
chat can reach it. Use `scripts/vault.py` (or `bitfryx-vault`, or the `vault_*` MCP tools).

## Start of a chat

1. `vault.py list`. If the vault is not on this machine but the user has a repository for it and
   you can clone it: clone it, then `vault.py register PATH`. If there is none, offer to create one
   (`init PATH --name NAME --lang es|en --remote PRIVATE_URL`); do not create it unasked.
2. `vault.py sync`, so you read the latest notes.
3. `vault.py open PROJECT`: rules, style, last session, list of decisions. **Rules and style notes
   are the user's own decisions: follow them in everything you write or build in this chat.**
4. Read a note in full with `show REF` when the task needs it. A long rule is listed by its summary:
   read its exact words before doing the work it governs, and give long rules a `--summary`.

If the project is unknown, ask or use `new PROJECT --summary "..."`. Several vaults (personal,
work) stay separate: never move, copy or quote content from one into another.

## What to save, and when

| Case | Do |
|---|---|
| The user explicitly decides ("we'll use X", "from now on…", "save this", "remember that") | Save **right away**, then say in one line what was saved and where |
| You inferred it, proposed it, or it only seems useful | Do **not** save it. Keep it for the closing proposal |
| Passing remarks, today's bug, anything already in the vault | Do not save |
| Secrets, or personal data of customers or employees | Never save |

- `--text` holds the **user's exact words**: do not fix, translate or tidy them. Put your own
  explanation in `--summary`. For long or multi-line text use `--file` or `--text -` (stdin).
- Types: `decision`; `rule` (must always be respected); `style` (tone, format, naming, layout);
  `piece` (a text, prompt or code block to reuse as is); `note`.
- Applies to every project → save in `_global`.
- The user changes their mind → `--replaces OLD_REF`. The old note stays as history, out of
  searches. Never edit or delete the old text.
- The output warns when a secret was redacted: pass that on.

## Bringing something from another project

`search "words"` looks in every project of the vault. Then:

- `link REF --into PROJECT`: the default. The project always sees the version in force, even if the
  original is replaced later.
- `copy REF --into PROJECT`: when it will change on its own from here. It keeps its origin.

If the user does not say which, use `link` and mention it.

## Closing a session

When the user closes ("cerrá la sesión", "let's stop here") or a phase ends:

1. Write the summary with the template in `sessions.md` and save it: `close PROJECT - --title "..."`.
2. Propose the rest as a short numbered list: `1. [rule → _global] text`. Save **only** what the
   user accepts, with `--confirmed`. No answer means no.
3. `sync`, and report the result as it was: if it failed, the notes are saved only on this machine.

## When sync stops

- **Secrets found**: nothing was uploaded. Tell the user which file; do not print the value.
- **Public repository**: nothing was uploaded. The user must make it private.
- **Same note changed on two devices**: nothing was lost. Show both versions and let the user choose.

## Existing memory

`import-memory REPO --into PROJECT` copies the rules, decisions and handoffs that `bto.py remember`
and `bto.py handoff` kept inside a repository. It can be repeated without creating duplicates.
Once a project has a vault, save durable decisions there and not with `bto.py remember`.
