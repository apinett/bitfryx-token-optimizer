# External tools evaluated (GitHub)

Criteria: projects with many stars, active maintenance and good reception; use the whole
project only when needed, otherwise borrow the idea or one piece. Evaluated December 2026;
check versions before installing.

| Tool | What it solves | Decision |
|---|---|---|
| **Repomix** (yamadashy/repomix, ~26–28k ★, MIT) | Packs a whole repo into one AI-friendly file, with token counts, Secretlint and Tree-sitter `--compress` (~70% fewer tokens) | Use **its CLI only**, when a snapshot of the *whole* repo is needed |
| **Serena** (oraios/serena, very active) | MCP server for symbol-level reading and editing through language servers | **Later**, for large repos in coding agents |
| **ccusage** (ryoppippi/ccusage) | Real token usage and cost for coding CLIs (Claude Code, Codex and others) from their local logs | Use **for measuring only** |
| **bm25s** (xhluca/bm25s) | Very fast BM25 in Python | **Not adopted**: adds numpy/scipy; SQLite FTS5 already ships `bm25()` and is enough for hundreds or thousands of files |
| **SQLite FTS5** (bundled with Python) | Full-text search with BM25 ranking and accent folding | **Adopted** in `bto.py` (pure-Python BM25 fallback if FTS5 is missing) |
| *Repo map* idea (aider) | Per-file symbol map | **Idea borrowed** for `outline`, with `ast`/regex instead of Tree-sitter to avoid dependencies |

## Repomix: when and how

To share the full structure of a repo (e.g. load it as project knowledge, or inspect a GitHub
repo without cloning it):

```bash
npx repomix --remote owner/repo --compress --style markdown -o repo.md
npx repomix --include "src/**,supabase/migrations/**" --compress --remove-comments
```

Needs Node (`npx`). If Node cannot be installed on the machine, run it in WSL or on a server.
For focused tasks, `bto.py pack` is cheaper than packing any whole repo.

## Serena: when it pays off

When a repo grows past a few hundred files and you need to navigate references ("who calls this
function") or rename across many places. It needs `uv` and the language servers for each
language: heavy for a low-memory laptop, so use it on another machine or later.

## Measuring for real

- **Coding CLIs**: `npx ccusage daily` / `session` (reads local logs; does not cover chat apps).
- **APIs** (your own apps calling a model): the provider's token-counting endpoint gives the
  exact count of a request (Anthropic has one; for OpenAI models, `tiktoken`). To lower costs
  there: prompt caching for a fixed system prompt, trimming the history you resend, and a small
  model for simple tasks. Check current provider docs before implementing.
- **A file or prompt before sending it**: `bto.py tokens FILE --exact` uses Anthropic's free
  counting endpoint (`ANTHROPIC_API_KEY`, model from `--model` or `BTO_COUNT_MODEL`) or local
  `tiktoken` for OpenAI models. The text is redacted before it leaves the machine; the Anthropic
  count includes a few tokens of message overhead.
- **Chat apps**: no counter is exposed; use the scripts' estimates as orders of magnitude.
