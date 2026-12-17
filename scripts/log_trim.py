#!/usr/bin/env python3
"""Recorta un log antes de dárselo a Claude (solo biblioteca estándar).

Conserva lo que sirve para diagnosticar y descarta el ruido:
  - tracebacks de Python completos y líneas con ERROR / Exception / FAIL / Timeout / WARN,
    con unas líneas de contexto alrededor;
  - las últimas N líneas (lo más reciente);
  - colapsa líneas repetidas (ignorando fecha/hora y números) en una sola con "(×N)".

    python log_trim.py rpa.log
    python log_trim.py rpa.log --tail 80 --context 2
    python log_trim.py rpa.log --grep "PED-10423"     # además, todo lo que mencione un pedido/id
    type rpa.log | python log_trim.py -              # desde stdin (Windows)
"""
from __future__ import annotations

import argparse
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    from bto import redact
except Exception:  # pragma: no cover
    def redact(text):
        return text, 0

SIGNAL = re.compile(
    r"(?i)\b(error|exception|traceback|fail(?:ed|ure)?|fatal|critical|timeout(?:error)?|warn(?:ing)?|"
    r"denied|refused|unauthori[sz]ed|forbidden|not found|errno|status(?:code)?\s*[:=]?\s*[45]\d\d)\b")
STAMP = re.compile(
    r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?|"
    r"\d{2}/\d{2}/\d{4}[ ,]+\d{2}:\d{2}(?::\d{2})?|\b\d{2}:\d{2}:\d{2}(?:[.,]\d+)?\b")
NUMS = re.compile(r"\b\d+\b")


def est(text: str) -> int:
    return math.ceil(len(text) / 4) if text else 0


def key(line: str) -> str:
    return NUMS.sub("#", STAMP.sub("", line)).strip()


def traceback_spans(lines: list[str]) -> list[tuple[int, int]]:
    spans, i = [], 0
    while i < len(lines):
        if lines[i].lstrip().startswith("Traceback (most recent call last)"):
            j = i + 1
            while j < len(lines) and (lines[j].startswith((" ", "\t")) or not lines[j].strip()):
                j += 1
            spans.append((i, min(j + 1, len(lines))))  # incluye la línea final "XxxError: ..."
            i = j + 1
        else:
            i += 1
    return spans


def trim(text: str, tail=120, context=3, grep: str | None = None, max_lines=400) -> tuple[str, dict]:
    lines = text.splitlines()
    keep = set(range(max(0, len(lines) - tail), len(lines)))
    for a, b in traceback_spans(lines):
        keep.update(range(max(0, a - context), b))
    pat = re.compile(re.escape(grep), re.I) if grep else None
    for i, ln in enumerate(lines):
        if SIGNAL.search(ln) or (pat and pat.search(ln)):
            keep.update(range(max(0, i - context), min(len(lines), i + context + 1)))
    out, prev_key, rep, last = [], None, 0, -1
    for i in sorted(keep):
        if last >= 0 and i > last + 1:
            if rep:
                out[-1] += f"  (×{rep + 1})"
                rep = 0
            out.append(f"… [{i - last - 1} líneas omitidas] …")
            prev_key = None
        k = key(lines[i])
        if k and k == prev_key:
            rep += 1
        else:
            if rep:
                out[-1] += f"  (×{rep + 1})"
                rep = 0
            out.append(lines[i])
            prev_key = k
        last = i
    if rep:
        out[-1] += f"  (×{rep + 1})"
    if 0 <= last < len(lines) - 1:
        out.append(f"… [{len(lines) - 1 - last} líneas omitidas] …")
    if len(out) > max_lines:  # tope duro: prioriza el final
        cut = len(out) - max_lines
        out = [f"… [{cut} líneas del recorte omitidas por tope --max-lines] …"] + out[cut:]
    signals = sum(1 for ln in lines if SIGNAL.search(ln))
    return "\n".join(out), {"lineas_original": len(lines), "lineas_salida": len(out), "lineas_con_senal": signals}


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("file", help="archivo de log, o - para stdin")
    ap.add_argument("--tail", type=int, default=120, help="últimas N líneas que siempre se conservan")
    ap.add_argument("--context", type=int, default=3, help="líneas de contexto alrededor de cada error")
    ap.add_argument("--grep", help="conservar también las líneas que contengan este texto (pedido, cliente, id)")
    ap.add_argument("--max-lines", type=int, default=400)
    a = ap.parse_args(argv)
    if a.file == "-":
        raw = sys.stdin.read()
    else:
        data = Path(a.file).read_bytes()
        try:
            raw = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            raw = data.decode("cp1252", errors="replace")
    out, stats = trim(raw, a.tail, a.context, a.grep, a.max_lines)
    out, n_red = redact(out)
    header = (f"# Log recortado: {stats['lineas_original']:,} → {stats['lineas_salida']:,} líneas; "
              f"{stats['lineas_con_senal']} con señal de error/aviso")
    print(header + "\n" + out)
    print(f"[log_trim] ~{est(raw):,} → ~{est(out):,} tokens est."
          + (f"; {n_red} secreto(s) redactado(s)" if n_red else ""), file=sys.stderr)


if __name__ == "__main__":
    main()
