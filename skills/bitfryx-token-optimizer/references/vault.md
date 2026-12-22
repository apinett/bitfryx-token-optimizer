# Vault mode: memory shared across chats and projects

A vault is a folder of Markdown notes, one subfolder per project plus `_global`. It opens in
Obsidian or any editor. It normally lives in a **private** Git repository so every device and
chat can reach it. Use `scripts/vault.py` (or `bitfryx-vault`, or the `vault_*` MCP tools).

## Start of a chat

One command connects, syncs and opens:

```
vault.py start SOURCE PROJECT      # SOURCE: OWNER/REPO, a Git URL, a folder or a registered name
```

1. **Which vault**: the one the user names, or the one in their instructions or memory. Otherwise
   `vault.py list`; if there is none, ask for the repository. Offer to create a vault
   (`init PATH --name NAME --lang es|en --remote PRIVATE_URL`) but do not do it unasked.
2. **Cloud chats (Claude app on phone or web)**: the workspace starts empty and Git only reaches the
   repositories the chat was given. If you have a tool to add a repository, use it with write
   (push) access, clone where it says, then `vault.py start FOLDER PROJECT`. If access is denied,
   the user has to give Claude access to that repository in GitHub. Never ask for a token in the chat.
3. **Read what it prints**: rules, style, last session, list of decisions. **Rules and style notes
   are the user's own decisions: follow them in everything you write or build in this chat.** With
   `NOT SYNCED`, tell the user why: you are reading a copy that may be old.
4. Read a note in full with `show REF` only when the task needs it.

In a cloud chat, `sync` right after each `save`: the workspace is not kept, and neither is a note
that was not pushed.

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
