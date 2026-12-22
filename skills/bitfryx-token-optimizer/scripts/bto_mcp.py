#!/usr/bin/env python3
"""Optional BTO MCP server for any MCP client (Claude Desktop/Code, Cursor, VS Code, Codex, Gemini CLI...).

Requires the `mcp` package (pip install --user mcp). If you cannot install anything,
you do not need it: the agent can run bto.py directly.

    python bto_mcp.py --root "C:\\projects\\my-app"

Claude Desktop config (claude_desktop_config.json); other clients: see docs/INSTALL.md:
    "bitfryx-bto": {"command": "python", "args": ["C:\\path\\scripts\\bto_mcp.py", "--root", "C:\\path\\project"]}

With --root: read-only tools over the project, plus one that writes ONLY to the local memory
(.bitfryx/index.sqlite3). They run no commands, write no project files and use no network.
With --vault NAME: tools that read and write notes in that one vault. Only vault_sync runs Git
and uses the network (it pushes to the vault's own remote).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bto  # noqa: E402
import vault as vault_mod  # noqa: E402

try:  # mcp SDK 2.x renamed FastMCP -> MCPServer; both are supported
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:
    try:
        from mcp.server.fastmcp import FastMCP as _Server
    except ImportError:
        sys.exit("Missing the 'mcp' package: pip install \"bitfryx-token-optimizer[mcp]\" (or pip install --user mcp), "
                 "or run it with: uvx --from \"bitfryx-token-optimizer[mcp]\" bitfryx-mcp --root PATH. "
                 "Alternative: use bto.py from the command line.")

mcp = _Server("bitfryx-bto")
ROOT = None  # set by --root
VAULT = None  # set by --vault: this server can only touch that one vault


def _con():
    if ROOT is None:
        raise RuntimeError("This server was started without --root, so it has no project index (vault tools only).")
    return bto.connect(ROOT)


@mcp.tool()
def project_status() -> dict:
    """Index status: files, estimated tokens if pasted whole, last scan, memories."""
    con = _con()
    try:
        return bto.status(con, ROOT)
    finally:
        con.close()


@mcp.tool()
def project_outline(path: str = "", max_chars: int = 6000) -> str:
    """Compact project map (files + functions/classes). Use BEFORE reading files."""
    con = _con()
    try:
        return bto.outline(con, path, min(max(max_chars, 1000), 15000))
    finally:
        con.close()


@mcp.tool()
def search_project_files(query: str, limit: int = 6) -> list[dict]:
    """Search the index and return line-numbered excerpts (L123: ...)."""
    con = _con()
    try:
        return bto.search(con, query, min(max(limit, 1), 10))
    finally:
        con.close()


@mcp.tool()
def build_task_context(task: str, max_chars: int = 9000) -> dict:
    """Context pack for a task: latest handoff + memory + relevant files and excerpts."""
    con = _con()
    try:
        return bto.pack(con, task, min(max(max_chars, 1500), 16000))
    finally:
        con.close()


@mcp.tool()
def get_project_memory(query: str = "", limit: int = 8) -> list[dict]:
    """Saved project rules, constraints and decisions."""
    con = _con()
    try:
        return bto.memories(con, query, min(max(limit, 1), 20))
    finally:
        con.close()


@mcp.tool()
def save_project_memory(category: str, content: str) -> dict:
    """Save a durable rule/decision (categories: rule, constraint, decision, note, handoff).
    Writes only to the local memory; secrets are redacted. Do not store personal data."""
    con = _con()
    try:
        if category.strip().lower() == "handoff":
            return {"id": bto.save_handoff(con, content), "handoff": True}
        mid, new = bto.remember(con, category, content)
        return {"id": mid, "new": new}
    finally:
        con.close()


# ---------------------------------------------------------------- vault tools (only with --vault)

def vault_open(project: str) -> str:
    """Start or resume a project: its rules and style word for word, last session and list of decisions."""
    return VAULT.open(project)


def vault_projects() -> list[str]:
    """Projects in this vault."""
    return VAULT.projects()


def vault_new_project(project: str, summary: str = "") -> dict:
    """Create a project in this vault."""
    name, created = VAULT.new_project(project, summary)
    return {"project": name, "created": created}


def vault_save(project: str, type: str, title: str, text: str, summary: str = "", replaces: str = "",
               confirmed: bool = False) -> dict:
    """Save something the user EXPLICITLY decided. `text` must be the user's exact words, not a paraphrase.
    type: decision, rule, style, piece (text or code to reuse) or note. Use project "_global" for what applies
    everywhere. `replaces`: the note this one supersedes. `confirmed`: you proposed it and the user accepted.
    Tell the user what was saved."""
    return VAULT.save(project, type, title, text, summary, replaces=replaces, confirmed=confirmed)


def vault_search(query: str, project: str = "", limit: int = 6) -> list[dict]:
    """Search the notes of every project in this vault (or only one)."""
    return VAULT.search(query, min(max(limit, 1), 10), project or None)


def vault_show(ref: str) -> str:
    """One note in full (e.g. "orbyx/login"); follows links and replacements to the note in force."""
    return VAULT.show(ref)


def vault_bring(ref: str, into: str, mode: str = "link") -> dict:
    """Bring a note from one project into another: mode "link" follows later changes, "copy" stays frozen."""
    if mode not in ("link", "copy"):
        raise ValueError('mode must be "link" or "copy"')
    return VAULT.link(ref, into) if mode == "link" else VAULT.copy(ref, into)


def vault_close(project: str, summary: str, title: str = "") -> dict:
    """Save the summary of this session (goal, verified vs not verified, next step) in the project."""
    return VAULT.close(project, summary, title)


def vault_sync() -> dict:
    """Commit, pull and push the vault to its own private Git remote."""
    return VAULT.sync()


VAULT_TOOLS = (vault_open, vault_projects, vault_new_project, vault_save, vault_search, vault_show, vault_bring,
               vault_close, vault_sync)


def use_vault(name: str) -> None:
    global VAULT
    VAULT = vault_mod.pick_vault(name)
    for fn in VAULT_TOOLS:
        mcp.tool()(fn)


def main():
    global ROOT
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", help="project folder to index")
    ap.add_argument("--vault", help="vault name or folder; adds the vault tools, limited to that vault")
    ap.add_argument("--scan", action="store_true", help="re-scan on startup")
    a = ap.parse_args()
    if not a.root and not a.vault:
        ap.error("use --root PROJECT_FOLDER, --vault NAME, or both")
    if a.root:
        ROOT = Path(a.root).resolve()
        if not ROOT.is_dir():
            sys.exit(f"Folder not found: {ROOT}")
        if a.scan:
            bto.scan(ROOT)
    if a.vault:
        try:
            use_vault(a.vault)
        except vault_mod.VaultError as e:
            sys.exit(f"vault: {e}")
    mcp.run()


if __name__ == "__main__":
    main()
