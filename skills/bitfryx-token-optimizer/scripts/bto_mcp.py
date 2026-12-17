#!/usr/bin/env python3
"""Optional BTO MCP server for any MCP client (Claude Desktop/Code, Cursor, VS Code, Codex, Gemini CLI...).

Requires the `mcp` package (pip install --user mcp). If you cannot install anything,
you do not need it: the agent can run bto.py directly.

    python bto_mcp.py --root "C:\\projects\\my-app"

Claude Desktop config (claude_desktop_config.json); other clients: see docs/INSTALL.md:
    "bitfryx-bto": {"command": "python", "args": ["C:\\path\\scripts\\bto_mcp.py", "--root", "C:\\path\\project"]}

Read-only tools over the project, plus one that writes ONLY to the local memory
(.bitfryx/index.sqlite3). It runs no commands, writes no project files and makes no
network calls.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bto  # noqa: E402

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
ROOT = Path.cwd()


def _con():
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


def main():
    global ROOT
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--scan", action="store_true", help="re-scan on startup")
    a = ap.parse_args()
    ROOT = Path(a.root).resolve()
    if not ROOT.is_dir():
        sys.exit(f"Folder not found: {ROOT}")
    if a.scan:
        bto.scan(ROOT)
    mcp.run()


if __name__ == "__main__":
    main()
