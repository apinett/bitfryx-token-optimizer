#!/usr/bin/env python3
"""BTO vault: project memory as plain Markdown notes (Obsidian-compatible), standard library only.

A vault is a folder (usually a PRIVATE Git repository) with one subfolder per project plus
`_global`. Markdown files are the only source of truth: open them in Obsidian or any editor.
What the user decided is stored word for word, apart from any summary the agent adds.

    python vault.py init PATH --name personal --lang es [--remote GIT_URL]
    python vault.py start OWNER/REPO orbyx          # any device: connect, sync and open in one step
    python vault.py new orbyx --summary "Business management software"
    python vault.py open orbyx                      # rules, style, last session: start of a chat
    python vault.py save orbyx decision "Login" --text "The user's exact words" [--summary "..."]
    python vault.py save orbyx decision "Login v2" --text "..." --replaces orbyx/login
    python vault.py search "login supabase"         # every project in the vault
    python vault.py link orbyx/login --into shop    # follows later changes
    python vault.py copy orbyx/login --into shop    # frozen copy that remembers its origin
    python vault.py close orbyx SESSION.md          # session summary
    python vault.py sync                            # commit, pull, push

Several vaults can be registered (e.g. personal and work). They never mix: a reference is only
looked up inside its own vault, and nothing is copied or linked across vaults.
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bto  # noqa: E402

META_FILE = "vault.json"
GLOBAL = "_global"
TYPES = ("decision", "rule", "style", "piece", "note", "session", "link")
ALIASES = {
    "decisiones": "decision", "decisión": "decision", "regla": "rule", "reglas": "rule", "constraint": "rule",
    "restriccion": "rule", "restricción": "rule", "estilo": "style", "formato": "style", "format": "style",
    "pieza": "piece", "piezas": "piece", "nota": "note", "notas": "note", "sesion": "session", "sesión": "session",
    "handoff": "session",
}
LANGS = {
    "es": {"projects": "proyectos", "index": "_indice", "decision": "decisiones", "rule": "reglas",
           "style": "estilo", "piece": "piezas", "note": "notas", "session": "sesiones", "link": "enlaces",
           "summary": "Resumen", "verbatim": "Textual", "linked": "Enlace a", "project": "Proyecto"},
    "en": {"projects": "projects", "index": "_index", "decision": "decisions", "rule": "rules",
           "style": "style", "piece": "pieces", "note": "notes", "session": "sessions", "link": "links",
           "summary": "Summary", "verbatim": "Verbatim", "linked": "Link to", "project": "Project"},
}
WINDOWS_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(10)), *(f"lpt{i}" for i in range(10))}


class VaultError(RuntimeError):
    """An expected problem, with a message the user can act on."""


# ---------------------------------------------------------------- helpers

def slugify(text: str) -> str:
    slug = "-".join(bto.terms_of(text))[:60].strip("-")
    if not slug:  # a title with no Latin letters or digits
        slug = "note-" + hashlib.sha1(text.encode("utf-8")).hexdigest()[:8]
    return slug + "-note" if slug in WINDOWS_RESERVED else slug


def canonical_type(name: str) -> str:
    t = name.strip().lower()
    t = ALIASES.get(t, t)
    if t not in TYPES:
        raise VaultError(f"Unknown note type '{name}'. Use one of: decision, rule, style, piece, note.")
    return t


def write_text(path: Path, text: str) -> None:
    """Atomic write with LF endings, so Git shows only real changes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(tmp, path)


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    text = bto.decode(raw)
    return (raw.decode("utf-8", "replace") if text is None else text).replace("\r\n", "\n")


def dump_value(v) -> str:
    return json.dumps(v, ensure_ascii=False)  # a JSON scalar or list is valid YAML


def load_value(raw: str):
    raw = raw.strip()
    if raw[:1] in ('"', "["):
        try:
            return json.loads(raw)
        except ValueError:
            pass
    if len(raw) >= 2 and raw[0] == raw[-1] == "'":
        return raw[1:-1].replace("''", "'")
    return raw


def split_frontmatter(text: str) -> tuple[dict, str]:
    """Read the simple YAML that BTO and Obsidian write: scalars, [inline] lists and '- item' lists."""
    if not text.startswith("---\n"):
        return {}, text
    end = text.find("\n---", 3)
    if end < 0:
        return {}, text
    meta, key = {}, None
    for line in text[4:end].splitlines():
        item = re.match(r"\s*-\s+(.*)$", line)
        if item and key:
            if not isinstance(meta[key], list):
                meta[key] = []
            meta[key].append(load_value(item.group(1)))
            continue
        m = re.match(r"([\w-]+):\s*(.*)$", line)
        if m:
            key = m.group(1)
            meta[key] = load_value(m.group(2))
    return meta, text[end + 4:].lstrip("\n")


def between(text: str, name: str) -> str | None:
    """Exact text between <!-- bto:NAME --> and the LAST <!-- /bto:NAME -->."""
    a, b = f"<!-- bto:{name} -->\n", f"\n<!-- /bto:{name} -->"
    i, j = text.find(a), text.rfind(b)
    return text[i + len(a):j] if i >= 0 and j >= i + len(a) else None


def shorten(text: str, limit: int) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


class Note:
    def __init__(self, vault: Vault, path: Path):
        self.vault, self.path = vault, path
        self.meta, self.body = split_frontmatter(read_text(path))

    @property
    def project(self) -> str:
        parts = self.path.relative_to(self.vault.root).parts
        return GLOBAL if parts[0] == GLOBAL else parts[1]

    @property
    def ref(self) -> str:
        return f"{self.project}/{self.path.stem}"

    @property
    def wikilink(self) -> str:
        return f"[[{self.path.relative_to(self.vault.root).with_suffix('').as_posix()}|{self.ref}]]"

    @property
    def type(self) -> str:
        t = str(self.meta.get("type", "note"))
        return ALIASES.get(t, t)

    @property
    def title(self) -> str:
        return str(self.meta.get("title") or self.path.stem)

    @property
    def active(self) -> bool:
        return self.meta.get("status", "active") != "replaced"

    @property
    def created(self) -> str:
        return str(self.meta.get("created", ""))

    @property
    def text(self) -> str:
        """The user's exact words (or the session text); the whole body for hand-written notes."""
        for name in ("verbatim", "session"):
            found = between(self.body, name)
            if found is not None:
                return found
        return self.body.strip()

    @property
    def summary(self) -> str:
        head = self.body.split("<!-- bto:verbatim -->", 1)[0]
        m = re.search(rf"^## {re.escape(self.vault.words['summary'])}\n+(.*?)(?=^## |\Z)", head, re.M | re.S)
        return m.group(1).strip() if m else ""

    def set_meta(self, **values) -> None:
        """Change only these properties; the rest of the file stays as the user left it."""
        text = read_text(self.path)
        end = text.find("\n---", 3) if text.startswith("---\n") else -1
        if end < 0:
            text, end = "---\n---\n\n" + text, 3
        head, tail = text[:end], text[end:]
        for k, v in values.items():
            line = f"{k}: {dump_value(v)}"
            pat = re.compile(rf"^{re.escape(k)}:.*$", re.M)
            head = pat.sub(lambda _: line, head, count=1) if pat.search(head) else head + "\n" + line
        write_text(self.path, head + tail)
        self.meta.update(values)


# ---------------------------------------------------------------- registry

def config_path() -> Path:
    return Path(os.environ.get("BTO_HOME") or Path.home() / ".bitfryx") / "config.json"


def registered() -> dict[str, str]:
    try:
        return dict(json.loads(config_path().read_text(encoding="utf-8")).get("vaults", {}))
    except (OSError, ValueError):
        return {}


def register(root: Path) -> str:
    vault = Vault(root)
    vaults = registered()
    other = vaults.get(vault.name)
    if other and Path(other) != vault.root and (Path(other) / META_FILE).is_file():
        raise VaultError(f"Another vault is already called '{vault.name}': {other}")
    vaults[vault.name] = str(vault.root)
    write_text(config_path(), json.dumps({"vaults": vaults}, ensure_ascii=False, indent=2) + "\n")
    return vault.name


def pick_vault(name: str | None = None, project: str | None = None) -> Vault:
    """The vault asked for, the only one, or the only one that has the project. Never a guess."""
    vaults = registered()
    if name:
        if name in vaults:
            return Vault(Path(vaults[name]))
        if (Path(name).expanduser() / META_FILE).is_file():
            return Vault(Path(name).expanduser())
        raise VaultError(f"No vault called '{name}'. Registered: {', '.join(vaults) or 'none'}.")
    found = [Vault(Path(p)) for p in vaults.values() if (Path(p) / META_FILE).is_file()]
    if not found:
        raise VaultError("No vault yet. Create one: vault.py init PATH --name NAME (or register an existing folder).")
    if len(found) == 1:
        return found[0]
    if project and project not in (GLOBAL, "global"):
        having = [v for v in found if v.has_project(project)]
        if len(having) == 1:
            return having[0]
    raise VaultError("Several vaults are registered; say which one with --vault: " + ", ".join(v.name for v in found))


# ---------------------------------------------------------------- vault

class Vault:
    def __init__(self, root: Path):
        self.root = Path(root).expanduser().resolve()
        try:
            info = json.loads((self.root / META_FILE).read_text(encoding="utf-8"))
        except OSError:
            raise VaultError(f"Not a vault (missing {META_FILE}): {self.root}") from None
        except ValueError:
            raise VaultError(f"Damaged {META_FILE} in {self.root}") from None
        self.name = str(info.get("name") or self.root.name)
        self.words = LANGS.get(info.get("lang"), LANGS["en"])

    # -- projects

    def project_dir(self, project: str) -> Path:
        if project in (GLOBAL, "global"):
            return self.root / GLOBAL
        return self.root / self.words["projects"] / slugify(project)

    def has_project(self, project: str) -> bool:
        return self.project_dir(project).is_dir()

    def projects(self) -> list[str]:
        base = self.root / self.words["projects"]
        return sorted(p.name for p in base.iterdir() if p.is_dir() and not p.name.startswith(".")) if base.is_dir() else []

    def need_project(self, project: str) -> Path:
        d = self.project_dir(project)
        if not d.is_dir():
            raise VaultError(f"No project '{project}' in vault '{self.name}'. Projects: "
                             f"{', '.join(self.projects()) or 'none'}. Create it with: vault.py new {slugify(project)}")
        return d

    def index_path(self, project: str) -> Path:
        return self.project_dir(project) / f"{self.words['index']}.md"

    def new_project(self, project: str, summary: str = "") -> tuple[str, bool]:
        path = self.index_path(project)
        name = path.parent.name
        if path.exists():
            return name, False
        summary, _ = bto.redact(summary.strip())
        title = "Global" if name == GLOBAL else project.strip()
        write_text(path, f"---\ntype: index\nproject: {dump_value(name)}\ntitle: {dump_value(title)}\n---\n\n"
                         f"# {title}\n\n## {self.words['summary']}\n\n{summary}\n")
        return name, True

    # -- notes

    def notes(self, project: str | None = None) -> list[Note]:
        if project:
            bases = [self.need_project(project)]
        else:
            bases = [self.root / GLOBAL] + [self.project_dir(p) for p in self.projects()]
        out = []
        for base in bases:
            for p in sorted(base.rglob("*.md")):
                rel = p.relative_to(base)
                if p.stem != self.words["index"] and not any(x.startswith(".") for x in rel.parts):
                    out.append(Note(self, p))
        return out

    def find(self, ref: str) -> Note:
        """Accepts project/note, a bare note name if unique, a vault path or a [[wikilink]]."""
        clean = ref.strip().strip("[]").split("|", 1)[0].replace("\\", "/")
        clean = clean[:-3] if clean.endswith(".md") else clean
        parts = [p for p in clean.split("/") if p]
        if len(parts) > 2 and parts[0] == self.words["projects"]:
            parts = parts[1:]
        if not parts:
            raise VaultError("Empty note reference.")
        name = parts[-1]
        project = parts[0] if len(parts) > 1 else None
        pool = self.notes(project)
        hits = [n for n in pool if n.path.stem == name] or [n for n in pool if n.path.stem == slugify(name)]
        if len(hits) == 1:
            return hits[0]
        if hits:
            raise VaultError(f"'{ref}' is ambiguous: {', '.join(n.ref for n in hits)}")
        near = [h["ref"] for h in self.search(name.replace("-", " "), 3, project)]
        raise VaultError(f"No note '{ref}' in vault '{self.name}'." + (f" Similar: {', '.join(near)}" if near else ""))

    def current(self, note: Note) -> Note:
        """Follow links and 'replaced by' up to the note in force."""
        seen = set()
        while note.path not in seen:
            seen.add(note.path)
            nxt = note.meta.get("target") if note.type == "link" else (
                note.meta.get("replaced_by") if not note.active else None)
            if not nxt:
                return note
            note = self.find(str(nxt))
        raise VaultError(f"Circular reference at {note.ref}")

    def free_path(self, project: str, kind: str, slug: str) -> Path:
        base = self.need_project(project)
        taken = {p.stem for p in base.rglob("*.md")}
        name, i = slug, 2
        while name in taken:
            name, i = f"{slug}-{i}", i + 1
        return base / self.words[kind] / f"{name}.md"

    def write_note(self, project: str, kind: str, title: str, content: str, slug: str = "", created: str = "",
                   **meta) -> Note:
        path = self.free_path(project, kind, slug or slugify(title))
        title = shorten(title, 120)
        props = {"type": kind, "project": path.parent.parent.name, "title": title,
                 "created": created or datetime.now().isoformat(timespec="seconds"), "status": "active"}
        props.update({k: v for k, v in meta.items() if v})
        index = self.index_path(project).relative_to(self.root).with_suffix("").as_posix()
        head = "\n".join(f"{k}: {v if k in ('type', 'created', 'status') else dump_value(v)}" for k, v in props.items())
        write_text(path, f"---\n{head}\n---\n\n# {title}\n\n{self.words['project']}: [[{index}|{props['project']}]]\n\n"
                         f"{content}\n")
        return Note(self, path)

    def save(self, project: str, kind: str, title: str, text: str, summary: str = "", session: str = "",
             replaces: str = "", confirmed: bool = False, tags: list[str] | None = None,
             origin: str = "", created: str = "") -> dict:
        kind = canonical_type(kind)
        if kind in ("session", "link"):
            raise VaultError("Use 'close' for sessions and 'link' for links.")
        self.need_project(project)
        text = text.replace("\r\n", "\n").strip("\n")
        if not text.strip() or not title.strip():
            raise VaultError("A note needs a title and the user's text.")
        text, n1 = bto.redact(text)
        summary, n2 = bto.redact(summary.strip())
        title, n3 = bto.redact(title.strip())
        old = self.find(replaces) if replaces else None
        if old and not old.active:
            raise VaultError(f"{old.ref} was already replaced by {self.current(old).ref}; replace that one instead.")
        for n in self.notes(project):
            if n.type == kind and n.active and n.text == text:
                return {"ref": n.ref, "path": str(n.path), "new": False, "redacted": 0}
        body = (f"## {self.words['summary']}\n\n{summary}\n\n" if summary else "") + \
            f"## {self.words['verbatim']}\n\n<!-- bto:verbatim -->\n{text}\n<!-- /bto:verbatim -->"
        note = self.write_note(project, kind, title, body, created=created, session=session,
                               decided="confirmed" if confirmed else "explicit", tags=tags,
                               replaces=old.wikilink if old else "", origin=origin)
        if old:
            old.set_meta(status="replaced", replaced_by=note.wikilink)
        return {"ref": note.ref, "path": str(note.path), "new": True, "redacted": n1 + n2 + n3,
                "replaced": old.ref if old else None}

    def link(self, ref: str, into: str) -> dict:
        target = self.current(self.find(ref))
        self.need_project(into)
        if target.project == self.project_dir(into).name:
            raise VaultError(f"{target.ref} already belongs to that project.")
        for n in self.notes(into):
            if n.type == "link" and self.current(n).path == target.path:
                return {"ref": n.ref, "target": target.ref, "new": False}
        note = self.write_note(into, "link", target.title, f"{self.words['linked']} {target.wikilink}",
                               slug=f"{target.project.strip('_')}-{target.path.stem}", target=target.wikilink)
        return {"ref": note.ref, "target": target.ref, "new": True}

    def copy(self, ref: str, into: str) -> dict:
        src = self.current(self.find(ref))
        if src.type == "session":
            raise VaultError("Sessions are not copied; save the decision you need as a note.")
        r = self.save(into, src.type if src.type in TYPES else "note", src.title, src.text, src.summary,
                      confirmed=True, tags=src.meta.get("tags") or None, origin=src.wikilink)
        return {**r, "origin": src.ref}

    def close(self, project: str, text: str, title: str = "") -> dict:
        self.need_project(project)
        text, red = bto.redact(text.replace("\r\n", "\n").strip())
        if not text:
            raise VaultError("The session summary is empty.")
        for n in self.notes(project):
            if n.type == "session" and n.text == text:
                return {"ref": n.ref, "path": str(n.path), "new": False, "redacted": 0}
        now = datetime.now()
        slug = f"{now:%Y-%m-%d-%H%M}"
        if title.strip():
            slug += "-" + slugify(title)[:40].strip("-")
        note = self.write_note(project, "session", title.strip() or f"{now:%Y-%m-%d %H:%M}",
                               f"<!-- bto:session -->\n{text}\n<!-- /bto:session -->", slug=slug)
        return {"ref": note.ref, "path": str(note.path), "new": True, "redacted": red}

    # -- reading

    def search(self, query: str, limit: int = 6, project: str | None = None, everything: bool = False) -> list[dict]:
        """BM25 over all notes, indexed in memory on each call: never stale, nothing to rebuild."""
        notes = {n.ref: n for n in self.notes(project) if n.type != "link" and (everything or n.active)}
        con = sqlite3.connect(":memory:")
        con.row_factory = sqlite3.Row
        try:
            con.execute("CREATE TABLE files(path TEXT PRIMARY KEY, content TEXT, symbols TEXT)")
            if bto.FTS:
                con.execute("CREATE VIRTUAL TABLE fts USING fts5(path UNINDEXED, content, "
                            "tokenize='unicode61 remove_diacritics 2')")
            for ref, n in notes.items():
                tags = n.meta.get("tags") or []
                tags = " ".join(map(str, tags)) if isinstance(tags, list) else str(tags)
                content = "\n".join(x for x in (n.title, tags, n.summary, n.text) if x)
                con.execute("INSERT INTO files VALUES(?,?,'[]')", (ref, content))
                if bto.FTS:
                    words = ref.replace("/", " ").replace("-", " ")
                    con.execute("INSERT INTO fts VALUES(?,?)", (ref, words + "\n" + content))
            hits = bto.search(con, query, limit)
        finally:
            con.close()
        return [{"ref": h["path"], "type": notes[h["path"]].type, "title": notes[h["path"]].title,
                 "status": "active" if notes[h["path"]].active else "replaced",
                 "created": notes[h["path"]].created[:10], "excerpt": h["excerpt"]} for h in hits]

    def show(self, ref: str) -> str:
        asked = self.find(ref)
        n = self.current(asked)
        lines = [f"# {n.title}  [{n.type}] {n.ref}  ({n.created[:10]})"]
        if n.path != asked.path:
            lines.append(f"(reached from {asked.ref})")
        for key in ("origin", "replaces", "tags"):
            if n.meta.get(key):
                lines.append(f"{key}: {n.meta[key]}")
        if n.summary:
            lines.append(f"\nSummary: {n.summary}")
        return "\n".join(lines) + "\n\n" + n.text

    def open(self, project: str, max_chars: int = 6000) -> str:
        """What a new chat needs: rules and style word for word, last session, and titles of the rest."""
        self.need_project(project)
        name = self.project_dir(project).name
        shared = [n for n in self.notes(GLOBAL) if n.active] if name != GLOBAL and self.has_project(GLOBAL) else []
        own = sorted((n for n in self.notes(project) if n.active), key=lambda n: (n.created, n.path.stem), reverse=True)
        links, broken = [], []
        for n in own:
            if n.type == "link":
                try:
                    links.append(self.current(n))
                except VaultError as e:
                    broken.append(f"- {n.ref}: {e}")
        used = 0
        out: list[str] = []

        def add(line: str) -> None:
            nonlocal used
            out.append(line)
            used += len(line) + 1

        def binding(n: Note) -> str:  # rules and style are always listed, shorter once over budget
            limit = 600 if used < max_chars * 0.6 else 160
            whole = shorten(n.text, len(n.text))
            if len(whole) <= limit:
                return f"- [{n.type}] {n.title}: {whole} ({n.ref})"
            # half a rule is misleading: prefer its summary, and always say where the exact words are
            return f"- [{n.type}] {n.title}: {shorten(n.summary or whole, max(limit, 300))} (exact words: show {n.ref})"

        add(f"# {name} (vault: {self.name})")
        idx = self.index_path(project)
        if idx.is_file():
            about = Note(self, idx).summary
            if about:
                add(shorten(about, 800))
        for title, group in (("Global rules and style", shared), ("Project rules and style", own),
                             ("Linked rules and style", links)):
            items = [n for n in group if n.type in ("rule", "style")]
            if items:
                add(f"\n## {title}")
                for n in items:
                    add(binding(n))
        last = next((n for n in own if n.type == "session"), None)
        if last:
            text = last.text
            add(f"\n## Last session ({last.created[:16].replace('T', ' ')}, {last.ref})")
            add(text if len(text) <= 2000 else text[:2000].rstrip() + f"\n… (full: show {last.ref})")
        skip = ("rule", "style", "session", "link")
        rest = [n for group in (own, links, shared) for n in group if n.type not in skip]
        hidden = 0
        if rest:
            add("\n## Decisions and notes (newest first)")
            for n in rest:
                line = f"- [{n.type}] {n.ref}: {n.title}"
                if n.type != "piece" or n.summary:
                    line += f". {shorten(n.summary or n.text, 140)}"
                if used + len(line) > max_chars:
                    hidden += 1
                else:
                    add(line)
        if hidden:
            add(f"… {hidden} more not shown; find them with: search \"words\"")
        if broken:
            add("\n## Broken links\n" + "\n".join(broken))
        return "\n".join(out)

    def check(self) -> list[str]:
        problems = []
        for n in self.notes():
            if not n.meta:
                problems.append(f"{n.ref}: no properties (hand-written note; it is searched as a plain note)")
            for key in ("target", "replaced_by", "replaces", "origin"):
                if n.meta.get(key):
                    try:
                        self.find(str(n.meta[key]))
                    except VaultError as e:
                        problems.append(f"{n.ref}: {key}: {e}")
        return problems

    # -- migration

    def import_memory(self, repo: Path, project: str) -> dict:
        """Copy the per-repo memory of bto.py (rules, decisions, notes, handoffs) into a project."""
        if not (Path(repo) / bto.STATE / bto.DB_NAME).is_file():
            raise VaultError(f"No BTO index in {repo}")
        self.need_project(project)
        con = bto.connect(Path(repo))
        try:
            rows = [dict(r) for r in con.execute("SELECT category, content, created_at FROM memories ORDER BY id")]
        finally:
            con.close()
        done = {"imported": 0, "already_there": 0}
        for r in rows:
            kind = ALIASES.get(r["category"], r["category"])
            content = r["content"].strip()
            created = str(r["created_at"]).replace(" ", "T")
            title = shorten(content.lstrip("# ").splitlines()[0], 70)
            if kind == "session":
                new = not any(n.type == "session" and n.text == content for n in self.notes(project))
                if new:
                    self.write_note(project, "session", title, f"<!-- bto:session -->\n{content}\n<!-- /bto:session -->",
                                    slug=created[:16].replace("T", "-").replace(":", ""), created=created)
            else:
                new = self.save(project, kind if kind in TYPES and kind != "link" else "note", title, content,
                                confirmed=True, created=created)["new"]
            done["imported" if new else "already_there"] += 1
        return done

    # -- git

    def sync(self, message: str = "", allow_public: bool = False) -> dict:
        """Commit, rebase on the remote and push. Stops on secrets, public repositories and conflicts."""
        if not (self.root / ".git").exists():
            raise VaultError("This vault is not a Git repository yet: run 'git init' in it and add a private remote.")
        listed = git(self.root, "ls-files", "-co", "--exclude-standard", "-z").split("\0")
        leaks = [f for f in listed if f and has_secret(self.root / f)]
        if leaks:
            raise VaultError("Nothing was uploaded: these files seem to contain secrets: " + ", ".join(leaks))
        result = {"committed": False, "pulled": False, "pushed": False, "warning": ""}
        remote = git(self.root, "remote", "get-url", "origin", check=False)
        if remote:
            public = is_public(remote)
            if public and not allow_public:
                raise VaultError(f"Nothing was uploaded: {remote} is PUBLIC. Make it private first.")
            if public is None:
                result["warning"] = "Could not confirm that the remote is private; check it yourself."
        git(self.root, "add", "-A")
        if git(self.root, "status", "--porcelain"):
            git(self.root, "commit", "-q", "-m", message or f"Vault update {datetime.now():%Y-%m-%d %H:%M}")
            result["committed"] = True
        if not remote:
            result["warning"] = "Saved locally only: the vault has no 'origin' remote."
            return result
        branch = git(self.root, "symbolic-ref", "--short", "HEAD")
        if git(self.root, "ls-remote", "--heads", "origin", branch):
            git(self.root, "fetch", "-q", "origin", branch)
            before = git(self.root, "rev-parse", "HEAD")
            try:
                git(self.root, "rebase", "-q", "FETCH_HEAD")
            except VaultError:
                files = git(self.root, "diff", "--name-only", "--diff-filter=U", check=False).splitlines()
                git(self.root, "rebase", "--abort", check=False)
                raise VaultError("The same notes changed on two devices; nothing was lost or uploaded. "
                                 "Resolve by hand: " + (", ".join(files) or "see git status")) from None
            head = git(self.root, "rev-parse", "HEAD")
            result["pulled"] = head != before
            if head == git(self.root, "rev-parse", "FETCH_HEAD"):
                return result  # the remote already has everything
        git(self.root, "push", "-q", "-u", "origin", branch)
        result["pushed"] = True
        return result


# ---------------------------------------------------------------- git helpers

def git(root: Path, *args: str, check: bool = True) -> str:
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    try:
        r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", env=env, timeout=180, stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        raise VaultError("Git is not installed on this machine.") from None
    except subprocess.TimeoutExpired:
        raise VaultError(f"git {args[0]} took too long.") from None
    if r.returncode:
        if check:
            raise VaultError(f"git {args[0]} failed: {(r.stderr or r.stdout).strip()[:400]}")
        return ""
    return r.stdout.strip()


def has_secret(path: Path) -> bool:
    name = path.name.lower()
    if name != ".env.example" and any(fnmatch.fnmatch(name, g.lower()) for g in bto.HARD_SECRET_GLOBS):
        return True
    try:
        if path.stat().st_size > 2_000_000:
            return False
        raw = path.read_bytes()
    except OSError:
        return False
    text = None if b"\x00" in raw[:8192] else bto.decode(raw)
    return bool(text and bto.redact(text)[1])


def is_public(remote: str) -> bool | None:
    """True/False for github.com repositories; None when it cannot be known."""
    m = re.search(r"github\.com[:/]([\w.-]+)/([\w.-]+?)(?:\.git)?/?$", remote)
    if not m:
        return None
    req = urllib.request.Request(f"https://api.github.com/repos/{m.group(1)}/{m.group(2)}",
                                 headers={"User-Agent": "bitfryx-token-optimizer"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return not json.loads(resp.read().decode("utf-8")).get("private", False)
    except urllib.error.HTTPError as e:
        return False if e.code == 404 else None  # anonymous requests cannot see private repositories
    except (OSError, ValueError):
        return None


def init(path: Path, name: str, lang: str = "en", remote: str = "") -> dict:
    """Create a vault, or clone it if the remote already has one, and register it on this machine."""
    root = Path(path).expanduser().resolve()
    if (root / META_FILE).is_file():
        return {"name": register(root), "path": str(root), "created": False}
    if root.exists() and any(p.name != ".git" for p in root.iterdir()):
        raise VaultError(f"The folder is not empty: {root}")
    if remote:
        if is_public(remote):
            raise VaultError(f"{remote} is PUBLIC. A vault holds your decisions: use a private repository.")
        root.mkdir(parents=True, exist_ok=True)
        if not (root / ".git").exists():
            git(root, "init", "-q")
            git(root, "symbolic-ref", "HEAD", "refs/heads/main")
        if not git(root, "remote", "get-url", "origin", check=False):
            git(root, "remote", "add", "origin", remote)
        if git(root, "ls-remote", "--heads", "origin", "main"):
            git(root, "fetch", "-q", "origin", "main:refs/remotes/origin/main")
            git(root, "checkout", "-q", "-B", "main", "origin/main")
            if (root / META_FILE).is_file():
                return {"name": register(root), "path": str(root), "created": False}
    write_text(root / META_FILE, json.dumps({"name": slugify(name), "lang": lang, "format": 1}, indent=2) + "\n")
    write_text(root / ".gitignore", ".obsidian/workspace*\n.obsidian/cache\n.trash/\n*.tmp\n.env\n.env.*\n")
    vault = Vault(root)
    (root / vault.words["projects"]).mkdir(exist_ok=True)
    vault.new_project(GLOBAL)
    return {"name": register(root), "path": str(root), "created": True}


def repo_url(source: str) -> str:
    """Clone URL for OWNER/REPO, github.com/OWNER/REPO or any Git URL; '' if it is none of them."""
    s = source.strip().rstrip("/")
    if re.match(r"https?://[^/]*@", s):
        raise VaultError("Do not put a token or password in the URL. Sign in to Git on this machine instead.")
    if re.match(r"(https?|ssh|file)://|[\w.-]+@[\w.-]+:", s):
        return s
    m = re.fullmatch(r"(?:(?:www\.)?github\.com/)?([\w-]+/[\w.-]+)", s)
    return f"https://github.com/{m.group(1)}" if m else ""


def same_repo(a: str, b: str) -> bool:
    def key(url: str) -> str:
        url = re.sub(r"^(\w+://)?([^/@]*@)?", "", url.strip()).replace(":", "/")
        return re.sub(r"(\.git)?/*$", "", url).lower()
    return key(a) == key(b)


def connect(source: str, into: str = "") -> Vault:
    """An existing vault, from its registered name, its folder or its repository. Never creates one."""
    vaults = registered()
    if source in vaults and (Path(vaults[source]) / META_FILE).is_file():
        return Vault(Path(vaults[source]))
    folder = Path(source).expanduser()
    if folder.is_dir():
        name = register(folder)
        return Vault(Path(registered()[name]))
    url = repo_url(source)
    if not url:
        raise VaultError(f"'{source}' is not a registered vault, a folder or a repository (OWNER/REPO or URL).")
    for path in vaults.values():
        if (Path(path) / META_FILE).is_file() and same_repo(git(Path(path), "remote", "get-url", "origin", check=False), url):
            return Vault(Path(path))
    if is_public(url):
        raise VaultError(f"{url} is PUBLIC. A vault holds your decisions: make the repository private first.")
    name = re.sub(r"\.git$", "", re.split(r"[/:]", url)[-1])
    root = (Path(into).expanduser() if into else Path.home() / "vaults" / name).resolve()
    if root.exists() and any(root.iterdir()):
        if not same_repo(git(root, "remote", "get-url", "origin", check=False), url):
            raise VaultError(f"{root} already has something else; choose another folder with --into.")
    else:
        root.parent.mkdir(parents=True, exist_ok=True)
        git(root.parent, "clone", "-q", url, str(root))
    if not (root / META_FILE).is_file():
        raise VaultError(f"{url} was cloned to {root}, but it has no vault yet. "
                         f"If it is an empty repository, create one: vault.py init \"{root}\" --name NAME")
    register(root)
    return Vault(root)


def start(source: str, project: str = "", into: str = "", max_chars: int = 6000) -> dict:
    """Connect, sync and open: everything a new chat needs. If sync stops, open the local copy and say so."""
    v = connect(source, into)
    result = {"vault": v.name, "path": str(v.root), "projects": [], "context": "", "warning": ""}
    try:
        r = v.sync()
        result["sync"] = ", ".join(w for w in ("committed", "pulled", "pushed") if r[w]) or "up to date"
        result["warning"] = r["warning"]
    except VaultError as e:
        result["sync"] = "NOT SYNCED"
        result["warning"] = f"This is the local copy and may be out of date. {e}"
    result["projects"] = v.projects()
    if project:
        result["context"] = v.open(project, max_chars)
    return result


# ---------------------------------------------------------------- CLI

def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="vault", description="BTO vault: project memory in plain Markdown")
    ap.add_argument("--vault", help="vault name or folder (needed when several could match)")
    ap.add_argument("--json", action="store_true", help="JSON output")
    sub = ap.add_subparsers(dest="cmd", required=True)
    x = sub.add_parser("init", help="create a vault, or connect to an existing one")
    x.add_argument("path"); x.add_argument("--name", required=True)
    x.add_argument("--lang", choices=sorted(LANGS), default="en", help="language of folders and headings")
    x.add_argument("--remote", default="", help="URL of a PRIVATE Git repository")
    x = sub.add_parser("start", help="start of a chat: connect to a vault, sync it and open a project")
    x.add_argument("source", help="registered name, folder, OWNER/REPO or Git URL"); x.add_argument("project", nargs="?", default="")
    x.add_argument("--into", default="", metavar="FOLDER", help="where to clone it (default: ~/vaults/REPO)")
    x.add_argument("--max-chars", type=int, default=6000)
    x = sub.add_parser("register", help="use an existing vault folder on this machine"); x.add_argument("path")
    sub.add_parser("list", help="registered vaults and their projects")
    x = sub.add_parser("new", help="create a project"); x.add_argument("project"); x.add_argument("--summary", default="")
    x = sub.add_parser("open", help="context to start a chat"); x.add_argument("project")
    x.add_argument("--max-chars", type=int, default=6000)
    x = sub.add_parser("save", help="save something the user decided, word for word")
    x.add_argument("project", help="project name, or _global"); x.add_argument("type"); x.add_argument("title")
    g = x.add_mutually_exclusive_group(required=True)
    g.add_argument("--text", help="the user's exact words, or - for stdin")
    g.add_argument("--file", help="read them from a file")
    x.add_argument("--summary", default=""); x.add_argument("--session", default="", help="chat title or link")
    x.add_argument("--replaces", default="", metavar="REF"); x.add_argument("--tags", default="", help="comma-separated")
    x.add_argument("--confirmed", action="store_true", help="proposed by the agent and accepted by the user")
    x = sub.add_parser("show", help="one note in full"); x.add_argument("ref")
    x = sub.add_parser("search", help="search every project in the vault"); x.add_argument("query")
    x.add_argument("--project"); x.add_argument("--limit", type=int, default=6)
    x.add_argument("--all", action="store_true", help="include replaced notes")
    for cmd, text in (("link", "bring a note into another project, following its changes"),
                      ("copy", "bring a frozen copy into another project")):
        x = sub.add_parser(cmd, help=text)
        x.add_argument("ref"); x.add_argument("--into", required=True, metavar="PROJECT")
    x = sub.add_parser("close", help="save the session summary"); x.add_argument("project")
    x.add_argument("source", help="file, or - for stdin"); x.add_argument("--title", default="")
    x = sub.add_parser("import-memory", help="migrate the memory of a repo indexed with bto.py")
    x.add_argument("repo"); x.add_argument("--into", required=True, metavar="PROJECT")
    x = sub.add_parser("sync", help="commit, pull and push"); x.add_argument("-m", "--message", default="")
    x.add_argument("--allow-public", action="store_true")
    sub.add_parser("check", help="find broken references")
    for x in sub.choices.values():  # also accept --vault and --json after the command
        x.add_argument("--vault", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
        x.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    return ap


def run(a: argparse.Namespace) -> tuple[object, str]:
    def warn(n: int) -> str:
        return f"\nWARNING: {n} secret(s) replaced with {bto.REDACTED}" if n else ""

    if a.cmd == "init":
        r = init(Path(a.path), a.name, a.lang, a.remote)
        return r, f"Vault '{r['name']}' {'created' if r['created'] else 'connected'}: {r['path']}"
    if a.cmd == "start":
        r = start(a.source, a.project, a.into, a.max_chars)
        head = f"Vault '{r['vault']}' ({r['path']}): {r['sync']}" + (f"\nWARNING: {r['warning']}" if r["warning"] else "")
        return r, f"{head}\n\n{r['context']}" if r["context"] else f"{head}\nProjects: {', '.join(r['projects']) or 'none yet'}"
    if a.cmd == "register":
        name = register(Path(a.path))
        return {"name": name}, f"Vault '{name}' registered"
    if a.cmd == "list":
        rows, lines = [], []
        for name, path in registered().items():
            projects = Vault(Path(path)).projects() if (Path(path) / META_FILE).is_file() else None
            rows.append({"name": name, "path": path, "projects": projects})
            lines.append(f"{name}  {path}\n  " + ("FOLDER NOT FOUND" if projects is None
                                                  else ", ".join(projects) or "(no projects yet)"))
        return rows, "\n".join(lines) or "No vaults registered."
    project = getattr(a, "project", None) or getattr(a, "into", None)
    if not project and "/" in getattr(a, "ref", ""):
        project = a.ref.split("/")[0]
    v = pick_vault(a.vault, project)
    if a.cmd == "new":
        name, created = v.new_project(a.project, a.summary)
        return ({"project": name, "created": created},
                f"Project {name} {'created' if created else 'already existed'} in vault '{v.name}'")
    if a.cmd == "open":
        text = v.open(a.project, a.max_chars)
        return {"context": text, "est_tokens": bto.estimate_tokens(text)}, text
    if a.cmd == "save":
        text = sys.stdin.read() if a.text == "-" else a.text if a.text is not None else read_text(Path(a.file))
        tags = [t.strip() for t in a.tags.split(",") if t.strip()]
        r = v.save(a.project, a.type, a.title, text, a.summary, a.session, a.replaces, a.confirmed, tags)
        if not r["new"]:
            return r, f"Already saved: {r['ref']}"
        old = f" (replaces {r['replaced']})" if r["replaced"] else ""
        return r, f"Saved {r['ref']} in vault '{v.name}'{old}" + warn(r["redacted"])
    if a.cmd == "show":
        text = v.show(a.ref)
        return {"note": text}, text
    if a.cmd == "search":
        hits = v.search(a.query, a.limit, a.project, a.all)
        return hits, "\n\n".join(f"{h['ref']} [{h['type']}{', replaced' if h['status'] == 'replaced' else ''}] "
                                 f"{h['title']} ({h['created']})\n{h['excerpt']}" for h in hits) or "No results."
    if a.cmd == "link":
        r = v.link(a.ref, a.into)
        return r, f"Linked {r['target']} as {r['ref']}" if r["new"] else f"Already linked: {r['ref']}"
    if a.cmd == "copy":
        r = v.copy(a.ref, a.into)
        return r, f"Copied {r['origin']} as {r['ref']}" if r["new"] else f"Already there: {r['ref']}"
    if a.cmd == "close":
        r = v.close(a.project, sys.stdin.read() if a.source == "-" else read_text(Path(a.source)), a.title)
        return r, (f"Session saved: {r['ref']}" if r["new"] else f"Already saved: {r['ref']}") + warn(r["redacted"])
    if a.cmd == "import-memory":
        r = v.import_memory(Path(a.repo), a.into)
        return r, f"Imported {r['imported']}, already there {r['already_there']}"
    if a.cmd == "sync":
        r = v.sync(a.message, a.allow_public)
        done = ", ".join(w for w in ("committed", "pulled", "pushed") if r[w]) or "nothing to do"
        return r, f"Vault '{v.name}': {done}" + (f"\nWARNING: {r['warning']}" if r["warning"] else "")
    problems = v.check()
    return problems, "\n".join(problems) or "No problems found."


def main(argv=None):
    for stream in (sys.stdout, sys.stdin):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    a = build_parser().parse_args(argv)
    try:
        obj, text = run(a)
    except (VaultError, OSError) as e:
        sys.exit(f"vault: {e}")
    print(json.dumps(obj, ensure_ascii=False, indent=2) if a.json else text)


if __name__ == "__main__":
    main()
