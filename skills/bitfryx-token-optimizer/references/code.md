# Code mode: working on a repository without loading it whole

## Flow

1. **Is there an index?** `bto.py -C PATH status`. If nothing is indexed and the project is not
   small: `init` and `scan`. If `last_scan` is old or files were edited, `scan` again (it is
   incremental: it only re-reads files whose size or modification time changed).
2. **Task pack**: `bto.py -C PATH pack "concrete description of the task"`. It brings the latest
   handoff, saved rules and line-numbered excerpts. Phrase the task with the names that would
   appear in the code (field, function, error message, screen), not only the business goal.
3. **Missing evidence**: `search` with smaller, literal terms (`"txtPointOfSale"`,
   `"parse_invoice"`, the exact error text). To orient in a folder: `outline --path X`.
4. **Read the exact range**: with the `L123` markers, read ±30 lines around them, not the file.
5. **Whole file** only to rewrite it or if it is small (files up to ~40 lines already come
   whole in the pack).
6. **After editing**: `scan`, and if a rule or decision came up, `remember` it.

## What to save in project memory

Things that will still be true in a month and cannot be inferred by reading the code:

- `rule`: business rules the code must respect (included in every pack).
  E.g. "Wholesale invoices: point of sale 0005; the ERP defaults to 0001".
- `constraint`: what must not be touched (also always included). E.g. "The INBOX /
  PROCESSED / ERRORS folders are never renamed (other machines depend on those names)".
- `decision`: design choices with a one-line why.
- `note`: anything else worth keeping.

Spanish categories `regla` and `restriccion` work too. Do not save today's bug status (that goes
in the handoff), secrets or personal data.

## Answers with changes

Preferred format for a change:

```
erp_driver.py — ErpDriver.load (L5-L8)
<only the new block>
```

One block per file; never reprint functions that did not change.

## Per-project tuning

Create `.bitfryxignore` at the project root (simple `.gitignore`-like format; `.gitignore` is
honored too) to drop noise the scanner cannot recognize on its own. Useful examples:

```
# React + Supabase
src/types/database.types.ts
supabase/.temp/
# Expo / React Native (after prebuild)
android/
ios/
# Python desktop apps
*.spec
installer/
INBOX/
PROCESSED/
ERRORS/
# n8n workflows exported into the repo: use n8n_slim instead
workflows/*.json
```

Skipped automatically: `node_modules`, `venv`/`.venv`, `dist`, `build`, `.next`, `.expo`,
`__pycache__`, hidden folders (except `.github`), lockfiles, `*.min.js`, binaries, files over
500 KB and secret files.

- **Apps Script** (`.gs`) is indexed with its functions.
- **SQL migrations** (e.g. `supabase/migrations`) make a good data-model map: `outline` shows
  the tables they create.
- **GitHub repos you have not cloned**: for a compressed snapshot of the whole repo, use
  Repomix with `--remote` and `--compress` (see `external-tools.md`).

## Index limits

- Search is lexical (words), not semantic: if something does not show up, try synonyms or the
  technical name. It tolerates accents, case, simple plurals and `snake_case`.
- The index lives in `PATH/.bitfryx/index.sqlite3`; deleting that folder resets it without
  touching the project. If a code file contained a secret, the index holds `[REDACTADO]`: to
  edit that line, read the real file.

## Optional MCP server

Only if the `mcp` package can be installed. With uv, nothing to install by hand:
`uvx --from "bitfryx-token-optimizer[mcp]" bitfryx-mcp --root PATH --scan`. Per-client configuration
(Claude Desktop/Code, Cursor, VS Code, Codex, Gemini CLI) is in the repository's
`docs/INSTALL.md`. Tools: `project_status`, `project_outline`, `search_project_files`,
`build_task_context`, `get_project_memory`, `save_project_memory` (the last one writes only to
the local memory). One server per project. Without `mcp`, the CLI does the same.
