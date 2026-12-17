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

The plugin only loads the skill (about 190 tokens always loaded for its description, about 1.3k
when it fires). It starts no MCP server; add one yourself if you want it (see below).

## Claude app (web, desktop, mobile)

Download `bitfryx-token-optimizer.skill` from the
[latest release](https://github.com/apinett/bitfryx-token-optimizer/releases/latest) and upload it
where you manage skills in Claude. The scripts then run in Claude's own workspace.

## Manual copy

Copy `skills/bitfryx-token-optimizer/` into your agent's skills folder, for example:

| Agent | Project | Personal |
|---|---|---|
| Claude Code | `.claude/skills/` | `~/.claude/skills/` |
| Codex, Cursor, Gemini CLI, GitHub Copilot (shared path) | `.agents/skills/` | see your agent's docs |

## Optional: MCP server

For agents that call tools through MCP, or if you prefer tools over shell commands. Install the
SDK once (`pip install --user mcp`; versions 1.x and 2.x work) and point your client at
`bto_mcp.py`. One server per project; replace the paths with yours. On Windows, write paths
with `\\` inside JSON.

**Claude Code**

```bash
claude mcp add bitfryx-bto -- python /path/to/skills/bitfryx-token-optimizer/scripts/bto_mcp.py --root /path/to/project --scan
```

**Claude Desktop** (`claude_desktop_config.json`), **Cursor** (`.cursor/mcp.json`) and
**Gemini CLI** (`~/.gemini/settings.json`) share this shape:

```json
{
  "mcpServers": {
    "bitfryx-bto": {
      "command": "python",
      "args": ["/path/to/skills/bitfryx-token-optimizer/scripts/bto_mcp.py", "--root", "/path/to/project", "--scan"]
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
      "command": "python",
      "args": ["/path/to/skills/bitfryx-token-optimizer/scripts/bto_mcp.py", "--root", "${workspaceFolder}", "--scan"]
    }
  }
}
```

**Codex** (`~/.codex/config.toml`):

```toml
[mcp_servers.bitfryx-bto]
command = "python"
args = ["/path/to/skills/bitfryx-token-optimizer/scripts/bto_mcp.py", "--root", "/path/to/project", "--scan"]
```

Tools exposed: `project_status`, `project_outline`, `search_project_files`,
`build_task_context`, `get_project_memory`, `save_project_memory` (writes only to the local
`.bitfryx/` memory). Config file locations change between client versions; check your client's
MCP docs if one does not load.

## Agents without skills or MCP

Paste [`integrations/AGENTS.md`](../integrations/AGENTS.md) into your project's `AGENTS.md`,
`.cursor/rules`, `.github/copilot-instructions.md` or `GEMINI.md`. It carries the core rules
(context ladder, trimmed logs, handoffs) as plain instructions.

## Check the install

```bash
python skills/bitfryx-token-optimizer/scripts/bto.py doctor
```

`"fts5": true` means fast search is available; with `false`, a pure-Python fallback is used.
