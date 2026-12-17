#!/usr/bin/env python3
"""Trim a log before handing it to an AI agent (standard library only).

Keeps what helps diagnose and drops the noise:
  - full Python tracebacks and lines with ERROR / Exception / FAIL / Timeout / WARN,
    with a few lines of context;
  - the last N lines (most recent);
  - collapses repeated lines (ignoring timestamps and numbers) into one with "(×N)".

    python log_trim.py app.log
    python log_trim.py app.log --tail 80 --context 2
    python log_trim.py app.log --grep "ORD-10423"     # plus every line mentioning an order/id
    type app.log | python log_trim.py -               # from stdin (Windows)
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
            spans.append((i, min(j + 1, len(lines))))  # includes the final "XxxError: ..." line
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
            out.append(f"… [{i - last - 1} lines omitted] …")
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
        out.append(f"… [{len(lines) - 1 - last} lines omitted] …")
    if len(out) > max_lines:  # hard cap: keep the end
        cut = len(out) - max_lines
        out = [f"… [{cut} trimmed lines omitted by --max-lines] …"] + out[cut:]
    signals = sum(1 for ln in lines if SIGNAL.search(ln))
    return "\n".join(out), {"lines_in": len(lines), "lines_out": len(out), "signal_lines": signals}


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("file", help="log file, or - for stdin")
    ap.add_argument("--tail", type=int, default=120, help="last N lines always kept")
    ap.add_argument("--context", type=int, default=3, help="context lines around each error")
    ap.add_argument("--grep", help="also keep lines containing this text (order, customer, id)")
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
    header = (f"# Trimmed log: {stats['lines_in']:,} → {stats['lines_out']:,} lines; "
              f"{stats['signal_lines']} with error/warning signal")
    print(header + "\n" + out)
    print(f"[log_trim] ~{est(raw):,} → ~{est(out):,} est. tokens"
          + (f"; {n_red} secret(s) redacted" if n_red else ""), file=sys.stderr)


if __name__ == "__main__":
    main()
