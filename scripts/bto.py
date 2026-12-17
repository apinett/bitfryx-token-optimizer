#!/usr/bin/env python3
"""BITFRYX Token Optimizer (BTO) v0.2 — un solo archivo, solo biblioteca estándar.

Índice local de un proyecto (SQLite + FTS5) para darle a Claude solo el contexto
que necesita: mapa del proyecto, extractos con número de línea, memoria de
decisiones y handoffs entre chats. Las cifras de tokens son ESTIMACIONES
(caracteres/4), no un conteo del tokenizador de Anthropic.

Uso rápido:
    python bto.py -C RUTA init
    python bto.py -C RUTA scan
    python bto.py -C RUTA outline
    python bto.py -C RUTA pack "corregir parser de facturas"
    python bto.py -C RUTA search "punto de venta 0005"
    python bto.py -C RUTA remember regla "Facturas mayoristas: punto de venta 0005"
    python bto.py -C RUTA handoff save HANDOFF.md
    python bto.py tokens archivo.json
    python bto.py doctor
"""
from __future__ import annotations

import argparse
import ast
import fnmatch
import hashlib
import json
import math
import os
import re
import sqlite3
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

VERSION = "0.2.0"
STATE = ".bitfryx"
DB_NAME = "index.sqlite3"
MAX_BYTES = 500_000

SKIP_DIRS = {
    ".git", ".hg", ".svn", ".venv", "venv", "env", ".env", "node_modules", "__pycache__",
    ".next", ".nuxt", ".expo", ".expo-shared", "dist", "build", "out", "coverage",
    ".idea", ".vscode", ".pytest_cache", ".ruff_cache", ".mypy_cache", ".tox",
    ".gradle", "Pods", "DerivedData", ".turbo", ".vercel", ".supabase", ".n8n",
    "site-packages", STATE,
}
ALLOWED_DOTDIRS = {".github"}

# Siempre fuera del índice, por nombre.
HARD_SECRET_GLOBS = [
    ".env", ".env.*", "*.pem", "*.key", "*.p12", "*.pfx", "*.jks", "*.keystore",
    "id_rsa*", "id_ed25519*", "*.kdbx", "credentials.json", "token.json",
    "*service*account*.json", "client_secret*.json", ".npmrc", ".pypirc", ".netrc",
]
# Fuera del índice por nombre solo si NO son código (en código manda la redacción por contenido).
SOFT_SECRET_GLOBS = ["*secret*", "*credential*", "*credencial*", "*password*", "*contrasena*", "*contraseña*"]
NOISE_GLOBS = [
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "Pipfile.lock",
    "composer.lock", "Cargo.lock", "*.min.js", "*.min.css", "*.map", "*.snap",
]
CODE_EXT = {
    ".py", ".pyw", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".java", ".kt", ".swift",
    ".dart", ".c", ".h", ".cpp", ".cs", ".go", ".rs", ".rb", ".php", ".vue", ".svelte",
    ".gs", ".sql", ".sh", ".ps1", ".bat", ".graphql",
}
TEXT_EXT = CODE_EXT | {
    ".html", ".css", ".scss", ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf",
    ".md", ".txt", ".xml", ".spec", ".prisma",
}
TEXT_NAMES = {"dockerfile", "makefile", "readme", "procfile", "license", ".env.example"}

SECRET_PATTERNS = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S),
    re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{20,}"),
    re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_\-]{24,}"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{30,}"),
    re.compile(r"\bEAA[A-Za-z0-9]{40,}"),                       # Meta / WhatsApp Cloud API
    re.compile(r"\bre_[A-Za-z0-9]{6,}_[A-Za-z0-9]{16,}"),        # Resend
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bAIza[0-9A-Za-z\-_]{35}\b"),                   # Google API key
    re.compile(r"\bxox[abprs]-[A-Za-z0-9\-]{10,}"),              # Slack
    re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}"),  # JWT (Supabase, etc.)
    re.compile(r"(?i)\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis)://[^\s:'\"]+:[^\s@'\"]+@"),
]
ASSIGN_SECRET = re.compile(
    r"""(?ix)
    (\b[\w.\-]*(?:api[_\-]?key|secret|token|password|passwd|pwd|contrase(?:ñ|n)a|clave|bearer|authorization)[\w.\-]*
      ["']?\s*[:=]\s*["'](?:Bearer\s+)?)
    ([^"'\s]{12,})
    (["'])
    """
)
REDACTED = "[REDACTADO]"

STOPWORDS = set("""
a al algo algun alguna ante con contra cual cuando de del desde donde e el ella ellos en entre era es esa ese eso esta este esto fue
ha hay la las le les lo los mas me mi mis muy no nos o para pero por porque que quien se si sin sobre su sus tambien te tiene un una
uno unos y ya como hacer hace arreglar corregir revisar ver
the of and or to in on for with by is are be this that it as at from an not do fix check add use using into
""".split())


# ---------------------------------------------------------------- utilidades

def fold(text: str) -> str:
    """Minúsculas y sin tildes: 'Códigos' -> 'codigos'."""
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def terms_of(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", fold(text))


def query_terms(query: str) -> list[str]:
    seen, out = set(), []
    for t in terms_of(query):
        if len(t) < 2 or t in STOPWORDS or t in seen:
            continue
        seen.add(t)
        out.append(t)
    return out


def stem(t: str) -> str:
    """Raíz muy simple para español/inglés: 'vencimientos' -> 'vencimient'."""
    if len(t) >= 7:
        return t[:-2]
    if len(t) >= 5:
        return t[:-1]
    return t


def estimate_tokens(text: str) -> int:
    # Heurística: caracteres/4. NO es un conteo del tokenizador de Anthropic.
    return max(1, math.ceil(len(text) / 4)) if text else 0


def redact(text: str) -> tuple[str, int]:
    count = 0
    for pat in SECRET_PATTERNS:
        text, n = pat.subn(REDACTED, text)
        count += n
    text, n = ASSIGN_SECRET.subn(lambda m: m.group(1) + REDACTED + m.group(3), text)
    return text, count + n


def decode(raw: bytes) -> str | None:
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return None


def kb(n: int) -> str:
    return f"{n / 1024:.0f} KB" if n >= 1024 else f"{n} B"


# ---------------------------------------------------------------- base de datos

def has_fts5() -> bool:
    try:
        c = sqlite3.connect(":memory:")
        c.execute("CREATE VIRTUAL TABLE t USING fts5(x)")
        c.close()
        return True
    except sqlite3.OperationalError:
        return False


FTS = has_fts5()


def connect(root: Path) -> sqlite3.Connection:
    state = root / STATE
    state.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(state / DB_NAME)
    con.row_factory = sqlite3.Row
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS files(
            path TEXT PRIMARY KEY, hash TEXT, size INTEGER, mtime REAL,
            symbols TEXT, redactions INTEGER DEFAULT 0, content TEXT);
        CREATE TABLE IF NOT EXISTS memories(
            id INTEGER PRIMARY KEY, category TEXT, content TEXT, norm TEXT UNIQUE,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
        """
    )
    if FTS:
        con.execute(
            "CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(path UNINDEXED, content, "
            "tokenize='unicode61 remove_diacritics 2')"
        )
    con.commit()
    return con


def set_meta(con, key, value):
    con.execute("INSERT INTO meta VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))


def get_meta(con, key, default=None):
    row = con.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return row[0] if row else default


# ---------------------------------------------------------------- escaneo

def load_ignores(root: Path) -> list[str]:
    pats = []
    for name in (".gitignore", ".bitfryxignore"):
        f = root / name
        if f.is_file():
            for line in f.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = line.strip()
                if line and not line.startswith("#") and not line.startswith("!"):
                    pats.append(line)
    return pats


def ignored(rel: str, is_dir: bool, pats: list[str]) -> bool:
    name = rel.rsplit("/", 1)[-1]
    for p in pats:
        dir_only = p.endswith("/")
        p = p.strip("/")
        if not p:
            continue
        if dir_only and not is_dir:
            if any(fnmatch.fnmatch(part, p) for part in rel.split("/")[:-1]):
                return True
            continue
        if "/" in p:
            if fnmatch.fnmatch(rel, p) or fnmatch.fnmatch(rel, p + "/*"):
                return True
        elif fnmatch.fnmatch(name, p):
            return True
    return False


def file_reason(path: Path, rel: str, pats: list[str]) -> str | None:
    name = path.name.lower()
    ext = path.suffix.lower()
    if name in TEXT_NAMES:
        return "ignorado" if ignored(rel, False, pats) else None
    if any(fnmatch.fnmatch(name, g.lower()) for g in HARD_SECRET_GLOBS):
        return "secreto"
    if ext not in CODE_EXT and any(fnmatch.fnmatch(name, g) for g in SOFT_SECRET_GLOBS):
        return "secreto"
    if any(fnmatch.fnmatch(name, g.lower()) for g in NOISE_GLOBS):
        return "ruido"
    if ext not in TEXT_EXT:
        return "extension"
    if ignored(rel, False, pats):
        return "ignorado"
    return None


def symbols_of(rel: str, text: str) -> list[str]:
    ext = Path(rel).suffix.lower()
    out: list[str] = []
    if ext in (".py", ".pyw"):
        try:
            tree = ast.parse(text)
            for node in tree.body:
                if isinstance(node, ast.ClassDef):
                    methods = [n.name for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
                    extra = f"({', '.join(methods[:8])}{'…' if len(methods) > 8 else ''})" if methods else ""
                    out.append(f"class {node.name}{extra}")
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    out.append(f"def {node.name}")
        except (SyntaxError, ValueError):
            out = re.findall(r"^(?:class|def)\s+(\w+)", text, re.M)
    elif ext in {".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".gs"}:
        for m in re.finditer(
            r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:function\*?\s+(\w+)|class\s+(\w+)|"
            r"(?:const|let)\s+(\w+)\s*=\s*(?:async\s*)?(?:\([^)]*\)|\w+)\s*=>|interface\s+(\w+)|type\s+(\w+)\s*=)",
            text, re.M):
            out.append(next(g for g in m.groups() if g))
    elif ext == ".sql":
        out = [m.group(1) for m in re.finditer(
            r"create\s+(?:or\s+replace\s+)?(?:table|view|function)\s+(?:if\s+not\s+exists\s+)?([\w.\"]+)", text, re.I)]
    elif ext == ".md":
        out = [h.strip() for h in re.findall(r"^#{1,3}\s+(.+)$", text, re.M)]
    return out[:40]


def scan(root: Path) -> dict:
    con = connect(root)
    pats = load_ignores(root)
    known = {r["path"]: (r["size"], r["mtime"]) for r in con.execute("SELECT path,size,mtime FROM files")}
    stats = {"indexados": 0, "sin_cambios": 0, "eliminados": 0, "con_secretos_redactados": 0,
             "omitidos": {"secreto": 0, "ruido": 0, "extension": 0, "ignorado": 0, "binario": 0, "grande": 0, "encoding": 0}}
    seen = set()
    for dirpath, dirnames, filenames in os.walk(root):
        base = Path(dirpath)
        rel_dir = base.relative_to(root).as_posix()
        keep = []
        for d in dirnames:
            rel = d if rel_dir == "." else f"{rel_dir}/{d}"
            if d in SKIP_DIRS or (d.startswith(".") and d not in ALLOWED_DOTDIRS) or ignored(rel, True, pats):
                continue
            keep.append(d)
        dirnames[:] = keep
        for fname in filenames:
            p = base / fname
            rel = fname if rel_dir == "." else f"{rel_dir}/{fname}"
            reason = file_reason(p, rel, pats)
            if reason:
                stats["omitidos"][reason] += 1
                continue
            try:
                if p.is_symlink() and root not in p.resolve().parents:
                    stats["omitidos"]["ignorado"] += 1
                    continue
                st = p.stat()
            except OSError:
                continue
            if st.st_size > MAX_BYTES:
                stats["omitidos"]["grande"] += 1
                continue
            if rel in known and known[rel] == (st.st_size, st.st_mtime):
                seen.add(rel)
                stats["sin_cambios"] += 1
                continue
            raw = p.read_bytes()
            if b"\x00" in raw[:8192]:
                stats["omitidos"]["binario"] += 1
                continue
            text = decode(raw)
            if text is None:
                stats["omitidos"]["encoding"] += 1
                continue
            text, n_red = redact(text)
            if n_red:
                stats["con_secretos_redactados"] += 1
            syms = symbols_of(rel, text)
            con.execute(
                "INSERT INTO files VALUES(?,?,?,?,?,?,?) ON CONFLICT(path) DO UPDATE SET hash=excluded.hash,"
                "size=excluded.size,mtime=excluded.mtime,symbols=excluded.symbols,"
                "redactions=excluded.redactions,content=excluded.content",
                (rel, hashlib.sha256(raw).hexdigest(), st.st_size, st.st_mtime,
                 json.dumps(syms, ensure_ascii=False), n_red, text),
            )
            if FTS:
                con.execute("DELETE FROM fts WHERE path=?", (rel,))
                con.execute("INSERT INTO fts(path, content) VALUES(?,?)", (rel, rel.replace("/", " ") + "\n" + text))
            seen.add(rel)
            stats["indexados"] += 1
    gone = [p for p in known if p not in seen]
    for p in gone:
        con.execute("DELETE FROM files WHERE path=?", (p,))
        if FTS:
            con.execute("DELETE FROM fts WHERE path=?", (p,))
    stats["eliminados"] = len(gone)
    set_meta(con, "last_scan", datetime.now().isoformat(timespec="seconds"))
    set_meta(con, "version", VERSION)
    con.commit()
    con.close()
    return stats


# ---------------------------------------------------------------- búsqueda

def excerpt(text: str, terms: list[str], max_chars=1500, radius=4, windows=3) -> str:
    lines = text.splitlines()
    if len(lines) <= 40 and len(text) <= max_chars:  # archivo chico: entero, es más barato que adivinar
        return "\n".join(f"L{i+1}: {ln}" for i, ln in enumerate(lines))
    stems = [stem(t) for t in terms]
    folded = [fold(ln) for ln in lines]
    hits = [i for i, ln in enumerate(folded) if any(s in ln for s in stems)]
    if not hits:
        return "\n".join(f"L{i+1}: {ln[:220]}" for i, ln in enumerate(lines[: radius * 2]))[:max_chars]

    def density(i):
        block = " ".join(folded[max(0, i - radius): i + radius + 1])
        return sum(1 for s in stems if s in block)

    centers = []
    for i in sorted(hits, key=density, reverse=True):
        if all(abs(i - c) > radius * 2 for c in centers):
            centers.append(i)
        if len(centers) == windows:
            break
    spans = sorted((max(0, c - radius), min(len(lines), c + radius + 1)) for c in centers)
    out, used, last_end = [], 0, None
    for a, b in spans:
        start = a if last_end is None else max(a, last_end)
        if last_end is not None and a > last_end:
            out.append("   …")
        for i in range(start, b):
            ln = f"L{i+1}: {lines[i][:220]}"
            if used + len(ln) > max_chars:
                return "\n".join(out + ["   … (recortado)"])
            out.append(ln)
            used += len(ln) + 1
        last_end = b
    return "\n".join(out)


def search(con, query: str, limit=8) -> list[dict]:
    terms = query_terms(query)
    if not terms:
        return []
    stems = [stem(t) for t in terms]
    rows = []
    if FTS:
        match = " OR ".join(f"{stem(t)}*" if len(t) >= 4 else t for t in terms)
        try:
            rows = [dict(r) for r in con.execute(
                "SELECT f.path AS path, -bm25(fts) AS s, f.content AS content, f.symbols AS symbols "
                "FROM fts JOIN files f ON f.path = fts.path WHERE fts MATCH ? ORDER BY bm25(fts) LIMIT ?",
                (match, limit * 4))]
        except sqlite3.OperationalError:
            rows = []
    if not rows:  # sin FTS5, o la consulta FTS no devolvió nada: BM25 en Python
        docs = con.execute("SELECT path, content, symbols FROM files").fetchall()
        n = max(len(docs), 1)
        toks = {d["path"]: terms_of(d["path"] + " " + d["content"]) for d in docs}
        df = {s: sum(1 for d in docs if any(w.startswith(s) for w in toks[d["path"]])) for s in stems}
        avg = (sum(len(v) for v in toks.values()) / n) or 1
        scored = []
        for d in docs:
            ws = toks[d["path"]]
            score = 0.0
            for s in stems:
                tf = sum(1 for w in ws if w.startswith(s))
                if tf:
                    idf = math.log(1 + (n - df[s] + .5) / (df[s] + .5))
                    score += idf * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * len(ws) / avg))
            if score:
                scored.append({"path": d["path"], "s": score, "content": d["content"], "symbols": d["symbols"]})
        rows = sorted(scored, key=lambda r: r["s"], reverse=True)[: limit * 4]
    results = []
    for r in rows:
        folded = fold(r["path"] + " " + r["content"])
        coverage = sum(1 for s in stems if s in folded) / len(stems)
        path_hits = sum(1 for s in stems if s in fold(r["path"]))
        score = float(r["s"]) * (0.4 + 0.6 * coverage) * (1 + 0.5 * path_hits)
        results.append({"path": r["path"], "score": round(score, 3), "coverage": round(coverage, 2),
                        "symbols": json.loads(r["symbols"] or "[]"), "content": r["content"]})
    results.sort(key=lambda r: r["score"], reverse=True)
    results = results[:max(1, limit)]
    for r in results:
        r["excerpt"] = excerpt(r.pop("content"), terms)
    return results


# ---------------------------------------------------------------- memoria

def norm_key(text: str) -> str:
    return hashlib.sha1(" ".join(terms_of(text)).encode()).hexdigest()


def remember(con, category: str, content: str) -> tuple[int | None, bool]:
    content, _ = redact(content.strip())
    if not content:
        return None, False
    category = fold(category.strip())[:40] or "nota"
    key = norm_key(category + " " + content)
    row = con.execute("SELECT id FROM memories WHERE norm=?", (key,)).fetchone()
    if row:
        return row["id"], False
    cur = con.execute("INSERT INTO memories(category, content, norm) VALUES(?,?,?)", (category, content, key))
    con.commit()
    return cur.lastrowid, True


ALWAYS_CATEGORIES = {"regla", "restriccion"}


def memories(con, query="", limit=8, include_handoff=False) -> list[dict]:
    where = "" if include_handoff else "WHERE category != 'handoff'"
    rows = [dict(r) for r in con.execute(
        f"SELECT id, category, content, created_at FROM memories {where} ORDER BY id DESC")]
    stems = [stem(t) for t in query_terms(query)]
    if not stems:
        return rows[:limit]
    ranked = []
    for r in rows:
        f = fold(r["category"] + " " + r["content"])
        hits = sum(1 for s in stems if s in f)
        if hits or r["category"] in ALWAYS_CATEGORIES:
            ranked.append((hits + (0.5 if r["category"] in ALWAYS_CATEGORIES else 0), r["id"], r))
    ranked.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [r for _, _, r in ranked[:limit]]


def latest_handoff(con) -> dict | None:
    row = con.execute(
        "SELECT id, content, created_at FROM memories WHERE category='handoff' ORDER BY id DESC LIMIT 1").fetchone()
    return dict(row) if row else None


def save_handoff(con, text: str, keep=5) -> int | None:
    hid, _ = remember(con, "handoff", text)
    old = [r[0] for r in con.execute("SELECT id FROM memories WHERE category='handoff' ORDER BY id DESC")][keep:]
    con.executemany("DELETE FROM memories WHERE id=?", [(i,) for i in old])
    con.commit()
    return hid


# ---------------------------------------------------------------- salidas

def outline(con, sub: str = "", max_chars=6000) -> str:
    rows = con.execute("SELECT path, size, symbols FROM files WHERE path LIKE ?", (sub.strip("/") + "%",)).fetchall()
    rows = sorted(rows, key=lambda r: (r["path"].rpartition("/")[0], r["path"]))
    total = sum(r["size"] for r in rows)
    lines = [f"# Mapa del proyecto ({len(rows)} archivos, {kb(total)}, ~{total // 4:,} tokens est. si se pegara todo)"]
    used, cur_dir = 0, None
    for r in rows:
        d, _, name = r["path"].rpartition("/")
        if d != cur_dir:
            lines.append(f"\n{d or '.'}/")
            cur_dir = d
        syms = json.loads(r["symbols"] or "[]")
        sym_txt = ""
        if syms:
            sym_txt = " — " + "; ".join(syms[:10]) + (f" (+{len(syms) - 10})" if len(syms) > 10 else "")
        ln = f"  {name} ({kb(r['size'])}){sym_txt}"
        if used + len(ln) > max_chars:
            lines.append("  … recortado: usá --path CARPETA para ver una parte")
            break
        lines.append(ln)
        used += len(ln)
    return "\n".join(lines)


def pack(con, task: str, max_chars=9000, limit=10) -> dict:
    parts = [f"# Tarea\n{task.strip()}"]
    ho = latest_handoff(con)
    if ho:
        parts.append(f"# Último handoff ({ho['created_at']} UTC)\n{ho['content'][:2500]}")
    mem = memories(con, task, 8)
    if mem:
        parts.append("# Memoria del proyecto\n" + "\n".join(f"- [{m['category']}] {m['content']}" for m in mem))
    hits = search(con, task, limit)
    if hits:  # descarta coincidencias marginales cuando hay otras mucho mejores
        best = max(h["coverage"] for h in hits)
        hits = [h for h in hits if h["coverage"] >= best * 0.5]
    if hits:
        parts.append("# Archivos relevantes\n" + "\n".join(
            (f"- {h['path']} (cubre {int(h['coverage'] * 100)}% de los términos)"
             + (f" — {'; '.join(s.split('(')[0] for s in h['symbols'][:6])}" if h["symbols"] else ""))[:200]
            for h in hits))
    used = sum(len(p) + 2 for p in parts)
    sources = []
    for h in hits:
        sec = f"## {h['path']}\n```\n{h['excerpt']}\n```"
        if used + len(sec) + 2 > max_chars:
            continue
        parts.append(sec)
        used += len(sec) + 2
        sources.append(h["path"])
    context = "\n\n".join(parts)
    full = 0
    for p in sources:
        row = con.execute("SELECT size FROM files WHERE path=?", (p,)).fetchone()
        full += row["size"] if row else 0
    return {
        "context": context, "sources": sources, "memory_items": len(mem), "has_handoff": bool(ho),
        "characters": len(context), "estimated_tokens": estimate_tokens(context),
        "estimated_tokens_full_files": full // 4, "last_scan": get_meta(con, "last_scan"),
        "estimate_note": "Estimación caracteres/4; no es un conteo exacto del proveedor.",
    }


def status(con, root: Path) -> dict:
    files, size, red = con.execute(
        "SELECT COUNT(*), COALESCE(SUM(size),0), COALESCE(SUM(redactions>0),0) FROM files").fetchone()
    mem = con.execute("SELECT COUNT(*) FROM memories WHERE category!='handoff'").fetchone()[0]
    hos = con.execute("SELECT COUNT(*) FROM memories WHERE category='handoff'").fetchone()[0]
    return {"root": str(root), "archivos": files, "bytes": size, "tokens_est_si_se_pega_todo": size // 4,
            "archivos_con_secretos_redactados": red, "memorias": mem, "handoffs": hos,
            "ultimo_scan": get_meta(con, "last_scan"), "fts5": FTS, "version": VERSION}


# ---------------------------------------------------------------- CLI

def read_arg_or_file(value: str) -> str:
    if value == "-":
        return sys.stdin.read()
    p = Path(value)
    if len(value) < 260 and p.is_file():
        return p.read_text(encoding="utf-8", errors="replace")
    return value


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(prog="bto", description="BITFRYX Token Optimizer")
    ap.add_argument("-C", "--root", default=".", help="carpeta del proyecto (por defecto: la actual)")
    ap.add_argument("--json", action="store_true", help="salida JSON")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("init", "scan", "status", "doctor"):
        sub.add_parser(name)
    x = sub.add_parser("outline"); x.add_argument("--path", default=""); x.add_argument("--max-chars", type=int, default=6000)
    x = sub.add_parser("search"); x.add_argument("query"); x.add_argument("--limit", type=int, default=6)
    x = sub.add_parser("pack"); x.add_argument("task"); x.add_argument("--max-chars", type=int, default=9000)
    x = sub.add_parser("remember"); x.add_argument("category"); x.add_argument("content")
    x = sub.add_parser("memory"); x.add_argument("query", nargs="?", default=""); x.add_argument("--limit", type=int, default=10)
    x = sub.add_parser("forget"); x.add_argument("id", type=int)
    x = sub.add_parser("handoff"); x.add_argument("action", choices=["save", "show"]); x.add_argument("source", nargs="?", default="-")
    x = sub.add_parser("tokens"); x.add_argument("paths", nargs="+")
    a = ap.parse_args(argv)
    root = Path(a.root).resolve()

    def out(obj, text=None):
        print(json.dumps(obj, ensure_ascii=False, indent=2) if a.json or text is None else text)

    if a.cmd == "doctor":
        out({"python": sys.version.split()[0], "sqlite": sqlite3.sqlite_version, "fts5": FTS,
             "encoding_stdout": sys.stdout.encoding, "bto": VERSION})
        return
    if a.cmd == "tokens":
        rows, total = [], 0
        for pth in a.paths:
            txt = sys.stdin.read() if pth == "-" else Path(pth).read_text(encoding="utf-8", errors="replace")
            n = estimate_tokens(txt)
            total += n
            rows.append({"archivo": pth, "caracteres": len(txt), "tokens_est": n})
        out({"archivos": rows, "total_tokens_est": total, "nota": "Estimación caracteres/4."},
            "\n".join(f"{r['tokens_est']:>9,}  {r['archivo']}" for r in rows)
            + f"\n{total:>9,}  TOTAL (estimado, caracteres/4)")
        return
    if not root.is_dir():
        sys.exit(f"No existe la carpeta: {root}")
    if a.cmd == "init":
        connect(root).close()
        gi = root / ".gitignore"
        old = gi.read_text(encoding="utf-8", errors="ignore") if gi.exists() else ""
        if f"{STATE}/" not in old:
            gi.write_text(old.rstrip() + ("\n" if old.strip() else "") + f"{STATE}/\n", encoding="utf-8")
        out({"ok": True, "root": str(root)}, f"Listo: índice en {root / STATE} (agregado a .gitignore)")
        return
    if a.cmd == "scan":
        out(scan(root))
        return
    con = connect(root)
    try:
        if a.cmd == "status":
            out(status(con, root))
        elif a.cmd == "outline":
            txt = outline(con, a.path, a.max_chars)
            out({"outline": txt}, txt)
        elif a.cmd == "search":
            hits = search(con, a.query, a.limit)
            out(hits, "\n\n".join(f"[{h['score']}] {h['path']}\n{h['excerpt']}" for h in hits) or "Sin resultados.")
        elif a.cmd == "pack":
            r = pack(con, a.task, a.max_chars)
            foot = (f"\n\n<!-- BTO: ~{r['estimated_tokens']:,} tokens est. vs ~{r['estimated_tokens_full_files']:,} "
                    f"si se pegaran completos los {len(r['sources'])} archivos citados; último scan {r['last_scan']} -->")
            out(r, r["context"] + foot)
        elif a.cmd == "remember":
            mid, new = remember(con, a.category, read_arg_or_file(a.content))
            out({"id": mid, "nuevo": new}, f"Memoria #{mid} " + ("guardada" if new else "ya existía"))
        elif a.cmd == "memory":
            rows = memories(con, a.query, a.limit)
            out(rows, "\n".join(f"#{m['id']} [{m['category']}] {m['content']}" for m in rows) or "Sin memorias.")
        elif a.cmd == "forget":
            n = con.execute("DELETE FROM memories WHERE id=?", (a.id,)).rowcount
            con.commit()
            out({"borradas": n}, f"Borradas: {n}")
        elif a.cmd == "handoff":
            if a.action == "save":
                hid = save_handoff(con, read_arg_or_file(a.source))
                out({"id": hid}, f"Handoff #{hid} guardado (se conservan los últimos 5)")
            else:
                ho = latest_handoff(con)
                out(ho or {}, ho["content"] if ho else "No hay handoff guardado.")
    finally:
        con.close()


if __name__ == "__main__":
    main()
