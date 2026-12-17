#!/usr/bin/env python3
"""Achica un workflow de n8n antes de dárselo a Claude (solo biblioteca estándar).

Un export de n8n trae posiciones, ids, webhookIds, pinData, credenciales y código
completo de cada nodo: casi nada de eso hace falta para razonar sobre el flujo.

    python n8n_slim.py workflow.json                 # esquema compacto (por defecto)
    python n8n_slim.py workflow.json --node "Armar mensaje"   # detalle completo de un nodo
    python n8n_slim.py workflow.json --json          # JSON limpio (para editar y reimportar a mano)
    python n8n_slim.py workflow.json --code-lines 0  # sin código en el esquema

Acepta un workflow, una lista de workflows o la respuesta de la API ({"data": [...]}).
Los secretos que aparezcan en parámetros se reemplazan por [REDACTADO].
El ahorro de tokens se informa por stderr y es una estimación (caracteres/4).
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    from bto import redact  # misma redacción que el índice
except Exception:  # pragma: no cover - si se copia el script suelto
    def redact(text):
        return text, 0

DROP_NODE_KEYS = {"id", "position", "webhookId", "typeVersion", "notesInFlow", "color", "extendsCredential"}
DROP_WF_KEYS = {"pinData", "staticData", "meta", "versionId", "id", "tags", "shared", "triggerCount",
                "createdAt", "updatedAt", "isArchived", "activeVersionId", "homeProject", "usedCredentials"}
CODE_KEYS = {"jsCode", "pythonCode", "code", "functionCode", "query", "sql", "jsonBody", "body"}


def est(text: str) -> int:
    return math.ceil(len(text) / 4) if text else 0


def short_type(t: str) -> str:
    t = t.replace("n8n-nodes-base.", "").replace("@n8n/n8n-nodes-langchain.", "langchain.")
    return t


def load_workflows(raw: str) -> list[dict]:
    data = json.loads(raw)
    if isinstance(data, dict) and "data" in data and isinstance(data["data"], list):
        data = data["data"]
    if isinstance(data, dict):
        data = [data]
    return [w for w in data if isinstance(w, dict) and "nodes" in w]


def clean_params(value):
    """Saca vacíos y valores por defecto típicos para que el esquema sea legible."""
    if isinstance(value, dict) and value.get("__rl"):  # resource locator: nombre legible + id
        name, val = value.get("cachedResultName"), value.get("value")
        return f"{name} ({val})" if name and name != val else val
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if k in ("options",) and v in ({}, None):
                continue
            v = clean_params(v)
            if v in ("", None, {}, []):
                continue
            out[k] = v
        return out
    if isinstance(value, list):
        return [clean_params(v) for v in value if v not in ("", None, {}, [])]
    return value


def flatten(d, prefix=""):
    if isinstance(d, dict):
        for k, v in d.items():
            yield from flatten(v, f"{prefix}.{k}" if prefix else k)
    elif isinstance(d, list):
        if all(not isinstance(x, (dict, list)) for x in d):
            yield prefix, ", ".join(map(str, d))
        else:
            for i, v in enumerate(d):
                yield from flatten(v, f"{prefix}[{i}]")
    else:
        yield prefix, d


def slim_node(node: dict) -> dict:
    n = {k: v for k, v in node.items() if k not in DROP_NODE_KEYS}
    if "credentials" in n:  # solo el nombre de la credencial, nunca ids
        n["credentials"] = {k: (v.get("name") if isinstance(v, dict) else v) for k, v in n["credentials"].items()}
    n["type"] = short_type(n.get("type", "?"))
    n["parameters"] = clean_params(n.get("parameters", {}))
    return n


def edges(wf: dict) -> list[str]:
    types = {n.get("name"): short_type(n.get("type", "")) for n in wf.get("nodes", [])}
    out = []
    for src, kinds in (wf.get("connections") or {}).items():
        for kind, outputs in kinds.items():
            for idx, targets in enumerate(outputs or []):
                for t in targets or []:
                    if len(outputs) == 1:
                        label = src
                    elif types.get(src) == "if":
                        label = f"{src}[{'true' if idx == 0 else 'false'}]"
                    else:
                        label = f"{src}[{idx}]"
                    via = "" if kind == "main" else f" ({kind})"
                    out.append(f"{label} → {t.get('node')}{via}")
    return out


def outline(wf: dict, code_lines=6, max_val=90) -> str:
    nodes = [slim_node(n) for n in wf.get("nodes", [])]
    lines = [f"# Workflow: {wf.get('name', '(sin nombre)')}" + ("  [ACTIVO]" if wf.get("active") else "")]
    settings = clean_params(wf.get("settings") or {})
    if settings:
        lines.append("settings: " + ", ".join(f"{k}={v}" for k, v in settings.items()))
    lines.append(f"\n## Nodos ({len(nodes)})")
    for n in nodes:
        flags = []
        if n.get("disabled"):
            flags.append("DESACTIVADO")
        if n.get("credentials"):
            flags.append("cred: " + ", ".join(map(str, n["credentials"].values())))
        if n.get("onError") or n.get("continueOnFail"):
            flags.append(f"onError={n.get('onError', 'continue')}")
        lines.append(f"- **{n['name']}** · {n['type']}" + (f" · {'; '.join(flags)}" if flags else ""))
        code_blocks = []
        for key, val in flatten(n["parameters"]):
            leaf = key.rsplit(".", 1)[-1]
            sval = str(val)
            if leaf in CODE_KEYS and "\n" in sval:
                code_blocks.append((key, sval))
                continue
            sval = sval.replace("\n", " ⏎ ")
            if len(sval) > max_val:
                sval = sval[:max_val] + "…"
            lines.append(f"    {key}: {sval}")
        for key, code in code_blocks:
            cl = code.strip("\n").splitlines()
            lines.append(f"    {key}: ({len(cl)} líneas de código)")
            for c in cl[:code_lines]:
                lines.append(f"      | {c[:160]}")
            if code_lines and len(cl) > code_lines:
                lines.append(f"      | … ver completo con --node \"{n['name']}\"")
        if n.get("notes"):
            lines.append(f"    nota: {str(n['notes'])[:max_val]}")
    lines.append("\n## Conexiones")
    lines += [f"- {e}" for e in edges(wf)] or ["- (sin conexiones)"]
    return "\n".join(lines)


def node_detail(wf: dict, name: str) -> str:
    for n in wf.get("nodes", []):
        if n.get("name", "").lower() == name.lower():
            s = slim_node(n)
            incoming = [e for e in edges(wf) if e.endswith(f"→ {n['name']}") or f"→ {n['name']} (" in e]
            outgoing = [e for e in edges(wf) if e.split(" → ")[0].split("[")[0] == n["name"]]
            return (f"# Nodo: {n['name']} ({s['type']})\nentra: {incoming or '-'}\nsale: {outgoing or '-'}\n\n"
                    + json.dumps(s, ensure_ascii=False, indent=2))
    names = ", ".join(n.get("name", "?") for n in wf.get("nodes", []))
    raise SystemExit(f"No encontré el nodo '{name}'. Nodos: {names}")


def slim_json(wf: dict) -> dict:
    out = {k: v for k, v in wf.items() if k not in DROP_WF_KEYS}
    out["nodes"] = [slim_node(n) for n in wf.get("nodes", [])]
    return out


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("file", help="export JSON de n8n, o - para stdin")
    ap.add_argument("--node", help="mostrar completo solo este nodo")
    ap.add_argument("--json", action="store_true", help="JSON limpio en vez de esquema")
    ap.add_argument("--code-lines", type=int, default=6, help="líneas de código por nodo en el esquema")
    a = ap.parse_args(argv)
    raw = sys.stdin.read() if a.file == "-" else Path(a.file).read_text(encoding="utf-8-sig")
    wfs = load_workflows(raw)
    if not wfs:
        raise SystemExit("No encontré ningún workflow (falta la clave 'nodes').")
    chunks = []
    for wf in wfs:
        if a.node:
            chunks.append(node_detail(wf, a.node))
        elif a.json:
            chunks.append(json.dumps(slim_json(wf), ensure_ascii=False, indent=1))
        else:
            chunks.append(outline(wf, a.code_lines))
    text, n_red = redact("\n\n".join(chunks))
    print(text)
    before, after = est(raw), est(text)
    pct = 100 - (after * 100 // before) if before else 0
    print(f"[n8n_slim] ~{before:,} → ~{after:,} tokens est. ({pct}% menos)"
          + (f"; {n_red} secreto(s) redactado(s)" if n_red else ""), file=sys.stderr)


if __name__ == "__main__":
    main()
