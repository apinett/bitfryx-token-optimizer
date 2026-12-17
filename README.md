# BITFRYX Token Optimizer

An [Agent Skill](https://agentskills.io) that saves tokens and context in everyday AI-assisted
work. Instead of pasting whole files, exports or logs, it gives the agent only what it needs to
decide well. Works with Claude, Codex, Cursor, GitHub Copilot, Gemini CLI and other compatible
agents.

- **Code repositories**: local index (SQLite + FTS5) with a project map, accent- and
  plural-tolerant search, and context packs of `L123:` excerpts within a budget.
- **n8n**: turns a workflow export into a compact outline (nodes, parameters, connections).
- **Logs**: keeps tracebacks and errors with context plus the end of the log, collapsing repeats.
- **Long sessions**: a handoff template to continue in a fresh chat without dragging everything.
- **Security**: skips `.env`, keys and credential files, and redacts tokens by content
  (Anthropic, OpenAI, Meta/WhatsApp, Resend, GitHub, Google, Slack, JWTs, connection strings).

Example measurements (estimated, characters/4):

| Case | Before | After |
|---|---|---|
| n8n workflow with `pinData` | ~12,600 tokens | ~400 |
| 2,500-line log | ~43,000 tokens | ~270 |
| Task in a 39-file repo (5 relevant files) | ~44,000 tokens | ~2,200 |

The skill itself costs about 190 tokens while idle (its description) and about 1.3k when it fires.

## Install

```bash
npx skills add apinett/bitfryx-token-optimizer      # any compatible agent
```

```text
/plugin install bitfryx-token-optimizer --marketplace apinett/bitfryx-token-optimizer   # Claude Code
```

```bash
pipx install bitfryx-token-optimizer                # Python package: bitfryx, bitfryx-n8n, bitfryx-log, bitfryx-mcp
```

Claude app: upload the `.skill` file from the
[latest release](https://github.com/apinett/bitfryx-token-optimizer/releases/latest).
MCP setup for Claude Desktop, Cursor, VS Code, Codex and Gemini CLI, manual install and agents
without skills: **[docs/INSTALL.md](docs/INSTALL.md)**.

## Use the scripts directly

Python 3.9+, standard library only. Nothing to install.

```bash
S=skills/bitfryx-token-optimizer/scripts
python $S/bto.py doctor                          # check Python, SQLite and FTS5
python $S/bto.py -C PATH init                    # create PATH/.bitfryx/ and add it to .gitignore
python $S/bto.py -C PATH scan                    # index (incremental)
python $S/bto.py -C PATH outline                 # map: files + classes/functions
python $S/bto.py -C PATH pack "task"             # ready-to-paste context
python $S/n8n_slim.py workflow.json              # compact n8n workflow
python $S/log_trim.py app.log --grep ORD-10      # trimmed log
```

## Layout

```
skills/bitfryx-token-optimizer/   # the skill (SKILL.md, references/, scripts/)
.claude-plugin/                   # Claude Code plugin and marketplace manifests
integrations/AGENTS.md            # core rules for agents without skills
docs/INSTALL.md                   # every install route
tests/                            # unittest suite (no dependencies)
```

## Notes

- Token figures are estimates (characters/4). For exact counts, `bto.py tokens FILE --exact` uses
  Anthropic's free counting endpoint (`ANTHROPIC_API_KEY`; secrets are redacted before sending)
  or `tiktoken` for OpenAI models (`--model gpt-4o`).
- Search is lexical, not semantic.
- External tools evaluated (Repomix, Serena, ccusage, bm25s) and why they are used or not:
  `skills/bitfryx-token-optimizer/references/external-tools.md`.
- Run the tests with `python -m unittest discover -s tests -v`.

## En español

Skill para ahorrar tokens y contexto al trabajar con agentes de IA: mapa del proyecto y
extractos con número de línea en vez de archivos enteros, workflows de n8n compactos, logs
recortados y handoffs para seguir en un chat nuevo. Instalación: `npx skills add
apinett/bitfryx-token-optimizer`, el plugin de Claude Code de arriba, o el archivo `.skill` de
la última release para la app de Claude. El skill entiende pedidos en español.

Made by **BIFRYX** · [MIT](LICENSE) license.
