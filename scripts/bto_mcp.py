#!/usr/bin/env python3
"""Servidor MCP opcional de BTO para Claude Desktop / Claude Code.

Requiere el paquete `mcp` (pip install --user mcp). Si no se puede instalar nada,
no hace falta: Claude puede correr bto.py directamente.

    python bto_mcp.py --root "C:\\proyectos\\mi-app"

Configuración en Claude Desktop (claude_desktop_config.json):
    "bitfryx-bto": {"command": "python", "args": ["C:\\ruta\\scripts\\bto_mcp.py", "--root", "C:\\ruta\\proyecto"]}

Herramientas de solo lectura sobre el proyecto, más una que escribe ÚNICAMENTE en la
memoria local (.bitfryx/index.sqlite3). No ejecuta comandos, no escribe archivos del
proyecto y no sale a la red.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bto  # noqa: E402

try:  # SDK mcp 2.x renombró FastMCP -> MCPServer; se soportan las dos versiones
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:
    try:
        from mcp.server.fastmcp import FastMCP as _Server
    except ImportError:
        sys.exit("Falta el paquete 'mcp' (pip install --user mcp). Alternativa: usar bto.py por línea de comandos.")

mcp = _Server("bitfryx-bto")
ROOT = Path.cwd()


def _con():
    return bto.connect(ROOT)


@mcp.tool()
def project_status() -> dict:
    """Estado del índice: archivos, tokens estimados si se pegara todo, último scan, memorias."""
    con = _con()
    try:
        return bto.status(con, ROOT)
    finally:
        con.close()


@mcp.tool()
def project_outline(path: str = "", max_chars: int = 6000) -> str:
    """Mapa compacto del proyecto (archivos + funciones/clases). Usar ANTES de leer archivos."""
    con = _con()
    try:
        return bto.outline(con, path, min(max(max_chars, 1000), 15000))
    finally:
        con.close()


@mcp.tool()
def search_project_files(query: str, limit: int = 6) -> list[dict]:
    """Busca en el índice y devuelve extractos con número de línea (L123: ...)."""
    con = _con()
    try:
        return bto.search(con, query, min(max(limit, 1), 10))
    finally:
        con.close()


@mcp.tool()
def build_task_context(task: str, max_chars: int = 9000) -> dict:
    """Paquete de contexto para una tarea: último handoff + memoria + archivos y extractos relevantes."""
    con = _con()
    try:
        return bto.pack(con, task, min(max(max_chars, 1500), 16000))
    finally:
        con.close()


@mcp.tool()
def get_project_memory(query: str = "", limit: int = 8) -> list[dict]:
    """Decisiones, reglas y restricciones guardadas del proyecto."""
    con = _con()
    try:
        return bto.memories(con, query, min(max(limit, 1), 20))
    finally:
        con.close()


@mcp.tool()
def save_project_memory(category: str, content: str) -> dict:
    """Guarda una decisión/regla durable (categorías: decision, regla, restriccion, handoff, nota).
    Solo escribe en la memoria local; los secretos se redactan. No guardar datos personales."""
    con = _con()
    try:
        if category.strip().lower() == "handoff":
            return {"id": bto.save_handoff(con, content), "handoff": True}
        mid, new = bto.remember(con, category, content)
        return {"id": mid, "nuevo": new}
    finally:
        con.close()


def main():
    global ROOT
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--scan", action="store_true", help="re-escanear al iniciar")
    a = ap.parse_args()
    ROOT = Path(a.root).resolve()
    if not ROOT.is_dir():
        sys.exit(f"No existe la carpeta: {ROOT}")
    if a.scan:
        bto.scan(ROOT)
    mcp.run()


if __name__ == "__main__":
    main()
