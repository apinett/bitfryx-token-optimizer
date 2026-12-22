# Install

BITFRYX Token Optimizer follows the open [Agent Skills](https://agentskills.io) format, so the
same skill works in Claude, Codex, Cursor, GitHub Copilot, Gemini CLI and other compatible
agents. Pick the route for your tool. The scripts need **Python 3.9+** and nothing else.

## Any agent: skills CLI (recommended)

```bash
npx skills add apinett/bitfryx-token-optimizer            # this project
npx skills add apinett/bitfryx-token-optimizer -g         # all your projects
npx skills add apinett/bitfryx-token-optimizer -a codex -a cursor   # specific agents
```

Tested with the local repo: installing for Claude Code, Codex, Cursor, Gemini CLI and GitHub
Copilot wrote two copies, `.claude/skills/bitfryx-token-optimizer/` (Claude Code) and
`.agents/skills/bitfryx-token-optimizer/` (shared by the others). Run `npx skills add --help`
for the full agent list.

## Claude Code: plugin

```text
/plugin marketplace add apinett/bitfryx-token-optimizer
/plugin install bitfryx-token-optimizer@bifryx
```

On Claude Code 2.1.275 or later, one step also works:

```text
/plugin install bitfryx-token-optimizer --marketplace apinett/bitfryx-token-optimizer
```

The plugin loads the skill (about 250 tokens always loaded for its description, about 2.3k
when it fires) and an opt-in SessionStart hook for session mode: it stays silent unless a
project runs `bitfryx session on` (see the README's "Session mode"). It starts no MCP server;
add one yourself if you want it (see below).

## Claude app (web, desktop, mobile)

Download `bitfryx-token-optimizer.skill` from the
[latest release](https://github.com/apinett/bitfryx-token-optimizer/releases/latest) and upload it
where you manage skills in Claude. The scripts then run in Claude's own workspace.

## Python package (PyPI)

The scripts are also published as a package, with four commands: `bitfryx` (index, map, pack,
memory, handoff, tokens), `bitfryx-n8n`, `bitfryx-log`, `bitfryx-vault` and `bitfryx-mcp`.

```bash
pipx install bitfryx-token-optimizer          # or: pip install --user bitfryx-token-optimizer
bitfryx -C path/to/project init && bitfryx -C path/to/project pack "task"
uvx --from bitfryx-token-optimizer bitfryx doctor   # run without installing (needs uv)
```

Extras: `[mcp]` for the MCP server, `[tiktoken]` for exact counts on OpenAI models.

## Manual copy

Copy `skills/bitfryx-token-optimizer/` into your agent's skills folder, for example:

| Agent | Project | Personal |
|---|---|---|
| Claude Code | `.claude/skills/` | `~/.claude/skills/` |
| Codex, Cursor, Gemini CLI, GitHub Copilot (shared path) | `.agents/skills/` | see your agent's docs |

## Optional: MCP server

For agents that call tools through MCP, or if you prefer tools over shell commands. The easiest
route is [uv](https://docs.astral.sh/uv/): `uvx` downloads the package with its `[mcp]` extra on
first use, so there is no path to configure. One server per project; replace
`/path/to/project` with yours (on Windows, write `\\` inside JSON).

**Claude Code**

```bash
claude mcp add bitfryx-bto -- uvx --from "bitfryx-token-optimizer[mcp]" bitfryx-mcp --root /path/to/project --scan
```

**Claude Desktop** (`claude_desktop_config.json`), **Cursor** (`.cursor/mcp.json`) and
**Gemini CLI** (`~/.gemini/settings.json`) share this shape:

```json
{
  "mcpServers": {
    "bitfryx-bto": {
      "command": "uvx",
      "args": ["--from", "bitfryx-token-optimizer[mcp]", "bitfryx-mcp", "--root", "/path/to/project", "--scan"]
    }
  }
}
```

**VS Code / GitHub Copilot** (`.vscode/mcp.json`):

```json
{
  "servers": {
    "bitfryx-bto": {
      "type": "stdio",
      "command": "uvx",
      "args": ["--from", "bitfryx-token-optimizer[mcp]", "bitfryx-mcp", "--root", "${workspaceFolder}", "--scan"]
    }
  }
}
```

**Codex** (`~/.codex/config.toml`):

```toml
[mcp_servers.bitfryx-bto]
command = "uvx"
args = ["--from", "bitfryx-token-optimizer[mcp]", "bitfryx-mcp", "--root", "/path/to/project", "--scan"]
```

Without uv: `pip install "bitfryx-token-optimizer[mcp]"` and use `bitfryx-mcp` as the command, or
point at the skill's script directly (`python /path/to/skills/bitfryx-token-optimizer/scripts/bto_mcp.py`
with `pip install --user mcp`). SDK versions 1.x and 2.x both work.

Tools exposed: `project_status`, `project_outline`, `search_project_files`,
`build_task_context`, `get_project_memory`, `save_project_memory` (writes only to the local
`.bitfryx/` memory). Config file locations change between client versions; check your client's
MCP docs if one does not load.

### Vault tools over MCP

Create the vault first (README, "Vault"). Then use `--vault NAME` instead of, or together with,
`--root`. Each server reaches only the vault it names, so use one entry per vault:

```json
"bitfryx-vault-personal": {
  "command": "uvx",
  "args": ["--from", "bitfryx-token-optimizer[mcp]", "bitfryx-mcp", "--vault", "personal"]
}
```

Tools: `vault_open`, `vault_projects`, `vault_new_project`, `vault_save`, `vault_search`,
`vault_show`, `vault_bring`, `vault_close` and `vault_sync` (the only one that uses the network).

## Agents without skills or MCP

Paste [`integrations/AGENTS.md`](../integrations/AGENTS.md) into your project's `AGENTS.md`,
`.cursor/rules`, `.github/copilot-instructions.md` or `GEMINI.md`. It carries the core rules
(context ladder, trimmed logs, handoffs) as plain instructions.

## Check the install

```bash
python skills/bitfryx-token-optimizer/scripts/bto.py doctor
```

`"fts5": true` means fast search is available; with `false`, a pure-Python fallback is used.
