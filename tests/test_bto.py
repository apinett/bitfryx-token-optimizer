"""Tests for the BITFRYX Token Optimizer scripts. Standard library only:

    python -m unittest discover -s tests -v

Fake secrets are assembled at runtime so that no real-looking token is stored in the repo.
"""
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "bitfryx-token-optimizer" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import bto  # noqa: E402
import log_trim  # noqa: E402
import n8n_slim  # noqa: E402
import vault  # noqa: E402

FAKE_META = "EAA" + "Gm0PX4ZCpsBA" + "x" * 40
FAKE_ANTHROPIC = "sk-" + "ant-" + "api03-" + "A" * 30
FAKE_JWT = "eyJ" + "hbGciOiJIUzI1NiJ9" + "." + "eyJzdWIiOiIxMjM0NTY3ODkwIn0" + "." + "abcdefghijklmnop"


def write(path: Path, data, binary=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    if binary:
        path.write_bytes(data)
    else:
        path.write_text(data, encoding="utf-8")


class RepoTestCase(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        r = self.dir
        write(r / "erp_driver.py",
              'POINT_OF_SALE_WHOLESALE = "0005"\n\nclass ErpDriver:\n'
              '    def load(self, doc):\n'
              '        # The ERP defaults to 0001; wholesale invoices must use 0005\n'
              '        if doc.kind == "WHOLESALE":\n'
              '            self.set_point_of_sale(POINT_OF_SALE_WHOLESALE)\n'
              '    def set_point_of_sale(self, value):\n        pass\n')
        write(r / "parsers" / "invoice.py", 'def parse_invoice(text):\n    """Invoice parser: códigos de aduana."""\n    return {}\n')
        write(r / "config.py", f'WHATSAPP_TOKEN = "{FAKE_META}"\nTIMEOUT = 30\n')
        write(r / "credentials_store.py", "import keyring\ndef get():\n    return keyring.get_password('erp', 'user')\n")
        write(r / ".env", "API_KEY=supersecret123456\n")
        write(r / "logo.dat", b"x\x00\x01binary", binary=True)
        write(r / "weird.txt", b"x\x00y", binary=True)
        write(r / "node_modules" / "x" / "index.js", "module.exports = 1")
        write(r / "logs" / "old.txt", "old log")
        write(r / ".gitignore", "logs/\n")
        write(r / "notes_cp1252.txt", "Vencimiento de c\xf3digos".encode("cp1252"), binary=True)
        write(r / "package-lock.json", '{"lockfileVersion": 3}')

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def indexed(self):
        con = sqlite3.connect(self.dir / ".bitfryx" / "index.sqlite3")
        try:
            return {p: c for p, c in con.execute("SELECT path, content FROM files")}
        finally:
            con.close()


class ScanTests(RepoTestCase):
    def test_scan_skips_noise_and_secrets(self):
        stats = bto.scan(self.dir)
        files = self.indexed()
        self.assertEqual(set(files), {"erp_driver.py", "parsers/invoice.py", "config.py",
                                      "credentials_store.py", "notes_cp1252.txt"})
        self.assertEqual(stats["skipped"]["binary"], 1)
        self.assertGreaterEqual(stats["skipped"]["secret"], 1)
        self.assertGreaterEqual(stats["skipped"]["noise"], 1)

    def test_secret_redacted_in_index(self):
        bto.scan(self.dir)
        content = self.indexed()["config.py"]
        self.assertNotIn(FAKE_META, content)
        self.assertIn("[REDACTADO]", content)

    def test_cp1252_decoded(self):
        bto.scan(self.dir)
        self.assertIn("códigos", self.indexed()["notes_cp1252.txt"])

    def test_incremental_scan(self):
        bto.scan(self.dir)
        (self.dir / "parsers" / "invoice.py").unlink()
        stats = bto.scan(self.dir)
        self.assertEqual(stats["removed"], 1)
        self.assertEqual(stats["indexed"], 0)
        self.assertGreater(stats["unchanged"], 0)


class SearchAndPackTests(RepoTestCase):
    def setUp(self):
        super().setUp()
        bto.scan(self.dir)
        self.con = bto.connect(self.dir)

    def tearDown(self):
        self.con.close()
        super().tearDown()

    def test_search_finds_driver_with_line_numbers(self):
        hits = bto.search(self.con, "point of sale wholesale", 3)
        self.assertEqual(hits[0]["path"], "erp_driver.py")
        self.assertIn("L1:", hits[0]["excerpt"])

    def test_search_ignores_accents(self):
        paths = [h["path"] for h in bto.search(self.con, "codigos", 5)]
        self.assertIn("parsers/invoice.py", paths)

    def test_python_fallback_without_fts(self):
        old = bto.FTS
        bto.FTS = False
        try:
            paths = [h["path"] for h in bto.search(self.con, "parse invoice", 3)]
        finally:
            bto.FTS = old
        self.assertEqual(paths[0], "parsers/invoice.py")

    def test_pack_includes_rules_and_sources(self):
        bto.remember(self.con, "rule", "Wholesale invoices use point of sale 0005")
        bto.remember(self.con, "note", "Unrelated note about colors")
        r = bto.pack(self.con, "fix point of sale for wholesale")
        self.assertIn("erp_driver.py", r["sources"])
        self.assertIn("Wholesale invoices use point of sale 0005", r["context"])
        self.assertLess(r["characters"], 9000)

    def test_memory_dedupe_and_redaction(self):
        a, new_a = bto.remember(self.con, "decision", "Use FTS5")
        b, new_b = bto.remember(self.con, "decision", "use   fts5")
        self.assertTrue(new_a)
        self.assertFalse(new_b)
        self.assertEqual(a, b)
        bto.remember(self.con, "note", f"key {FAKE_ANTHROPIC}")
        joined = " ".join(m["content"] for m in bto.memories(self.con))
        self.assertNotIn(FAKE_ANTHROPIC, joined)

    def test_handoff_keeps_last_five(self):
        for i in range(7):
            bto.save_handoff(self.con, f"handoff number {i}")
        self.assertEqual(bto.latest_handoff(self.con)["content"], "handoff number 6")
        n = self.con.execute("SELECT COUNT(*) FROM memories WHERE category='handoff'").fetchone()[0]
        self.assertEqual(n, 5)

    def test_outline_lists_symbols(self):
        text = bto.outline(self.con)
        self.assertIn("class ErpDriver(load, set_point_of_sale)", text)
        self.assertEqual(text.count("\n./"), 1)


def workflow():
    code = "\n".join(f"const x{i} = items.length;" for i in range(30))
    return {
        "name": "Units without signal", "active": True,
        "nodes": [
            {"id": "a", "name": "Every day 8 AM", "type": "n8n-nodes-base.scheduleTrigger", "position": [0, 0],
             "parameters": {"rule": {"interval": [{"triggerAtHour": 8}]}}},
            {"id": "b", "name": "Read sheet", "type": "n8n-nodes-base.googleSheets", "position": [1, 0],
             "parameters": {"documentId": {"__rl": True, "value": "1AbC", "mode": "list", "cachedResultName": "Loads 2026"}},
             "credentials": {"googleSheetsOAuth2Api": {"id": "X1", "name": "Google main"}}},
            {"id": "c", "name": "Call API", "type": "n8n-nodes-base.httpRequest", "position": [2, 0],
             "parameters": {"url": "https://api.example.com", "headerParameters": {"parameters": [
                 {"name": "Authorization", "value": "Bearer " + FAKE_JWT}]}, "options": {"timeout": 10000}}},
            {"id": "d", "name": "Filter", "type": "n8n-nodes-base.code", "position": [3, 0], "parameters": {"jsCode": code}},
            {"id": "e", "name": "Any?", "type": "n8n-nodes-base.if", "position": [4, 0], "parameters": {}},
            {"id": "f", "name": "Send", "type": "n8n-nodes-base.whatsApp", "position": [5, 0], "parameters": {}},
            {"id": "g", "name": "Skip", "type": "n8n-nodes-base.noOp", "position": [5, 1], "parameters": {}},
        ],
        "connections": {
            "Every day 8 AM": {"main": [[{"node": "Read sheet"}]]},
            "Read sheet": {"main": [[{"node": "Call API"}]]},
            "Call API": {"main": [[{"node": "Filter"}]]},
            "Filter": {"main": [[{"node": "Any?"}]]},
            "Any?": {"main": [[{"node": "Send"}], [{"node": "Skip"}]]},
        },
        "pinData": {"Read sheet": [{"json": {"PLATE": f"AB{i:03d}CD"}} for i in range(200)]},
        "meta": {"instanceId": "x" * 64},
    }


class N8nTests(unittest.TestCase):
    def run_cli(self, *args):
        tmp = Path(tempfile.mkdtemp())
        try:
            f = tmp / "wf.json"
            f.write_text(json.dumps(workflow()), encoding="utf-8")
            buf = io.StringIO()
            with redirect_stdout(buf):
                n8n_slim.main([str(f), *args])
            return buf.getvalue()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_outline(self):
        out = self.run_cli()
        self.assertIn("Any?[true] → Send", out)
        self.assertIn("Any?[false] → Skip", out)
        self.assertIn("Loads 2026 (1AbC)", out)
        self.assertIn("cred: Google main", out)
        self.assertNotIn("AB150CD", out)          # pinData dropped
        self.assertNotIn(FAKE_JWT, out)           # secret redacted
        self.assertLess(len(out), len(json.dumps(workflow())) / 5)

    def test_single_node(self):
        out = self.run_cli("--node", "call api")
        self.assertIn('"timeout": 10000', out)
        self.assertIn("in: ['Read sheet → Call API']", out)
        self.assertNotIn(FAKE_JWT, out)


class LogTrimTests(unittest.TestCase):
    def test_keeps_traceback_and_collapses_repeats(self):
        lines = [f"2026-12-16 09:00:{i % 60:02d},{i:03d} DEBUG waiting for response (try {i % 5})" for i in range(1500)]
        lines[700:700] = [
            "Traceback (most recent call last):",
            '  File "driver.py", line 88, in load',
            "    page.fill('#field', value)",
            "TimeoutError: Timeout 30000ms exceeded.",
        ]
        out, stats = log_trim.trim("\n".join(lines), tail=10, context=2)
        self.assertIn("TimeoutError: Timeout 30000ms exceeded.", out)
        self.assertIn('File "driver.py", line 88', out)
        self.assertIn("lines omitted", out)
        self.assertRegex(out, r"\(×\d+\)")
        self.assertLess(stats["lines_out"], 40)


class ExactCountTests(unittest.TestCase):
    def test_requires_api_key(self):
        env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
        with unittest.mock.patch.dict(os.environ, env, clear=True):
            with self.assertRaisesRegex(RuntimeError, "ANTHROPIC_API_KEY"):
                bto.count_exact("hello", "claude-sonnet-5-5")

    def test_anthropic_request_is_redacted(self):
        sent = {}

        class Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return b'{"input_tokens": 42}'

        def fake_urlopen(req, timeout=None):
            sent["url"] = req.full_url
            sent["headers"] = {k.lower(): v for k, v in req.header_items()}
            sent["body"] = json.loads(req.data.decode("utf-8"))
            return Resp()

        with unittest.mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test-key"}), \
                unittest.mock.patch("urllib.request.urlopen", fake_urlopen):
            n, method = bto.count_exact(f"config token = \"{FAKE_ANTHROPIC}\"", "claude-sonnet-5-5")
        self.assertEqual((n, method), (42, "anthropic:claude-sonnet-5-5"))
        self.assertTrue(sent["url"].endswith("/v1/messages/count_tokens"))
        self.assertEqual(sent["headers"]["anthropic-version"], "2023-06-01")
        self.assertNotIn(FAKE_ANTHROPIC, json.dumps(sent["body"]))

    def test_openai_models_use_tiktoken(self):
        try:
            import tiktoken  # noqa: F401
        except ImportError:
            with self.assertRaisesRegex(RuntimeError, "tiktoken"):
                bto.count_exact("hello", "gpt-4o")
        else:
            n, method = bto.count_exact("hello world", "gpt-4o")
            self.assertGreater(n, 0)
            self.assertEqual(method, "tiktoken:gpt-4o")


class VaultTests(unittest.TestCase):
    WORDS = "Login with Supabase, no passwords.\n\n  - only  e-mail (ñ, \"quotes\", <!-- x -->)"

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp()).resolve()
        env = {"BTO_HOME": str(self.dir / "home"), "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
        patch = unittest.mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(shutil.rmtree, self.dir, True)
        vault.init(self.dir / "me", "personal", "es")
        self.v = vault.pick_vault()
        self.v.new_project("Orbyx", "Business software")
        self.v.new_project("Shop")

    def test_words_are_kept_exactly(self):
        r = self.v.save("orbyx", "decision", "Login", self.WORDS, summary="My summary")
        note = self.v.find(r["ref"])
        self.assertEqual((note.text, note.summary), (self.WORDS, "My summary"))
        self.assertFalse(self.v.save("orbyx", "decision", "Again", self.WORDS)["new"])

    def test_link_follows_replacement_and_copy_does_not(self):
        self.v.save("orbyx", "decision", "Login", self.WORDS)
        self.v.link("orbyx/login", "shop")
        copied = self.v.copy("orbyx/login", "shop")
        self.v.save("orbyx", "decision", "Login 2", "Now with Google", replaces="orbyx/login")
        self.assertIn("Now with Google", self.v.show("shop/orbyx-login"))
        self.assertEqual(self.v.find(copied["ref"]).text, self.WORDS)
        self.assertEqual(self.v.find("orbyx/login").text, self.WORDS)  # history stays
        self.assertNotIn("orbyx/login", [h["ref"] for h in self.v.search("login supabase")])
        self.assertIn("orbyx/login", [h["ref"] for h in self.v.search("login supabase", everything=True)])
        self.assertEqual(self.v.check(), [])

    def test_open_never_hides_rules(self):
        for i in range(30):
            self.v.save("orbyx", "rule", f"Rule number {i}", f"rule {i} " + "x" * 400)
        self.v.save("_global", "style", "Tone", "Short sentences")
        self.v.close("orbyx", "## Next\nTest it")
        text = self.v.open("orbyx", 3000)
        for expected in ["Short sentences", "Business software", "Test it", *(f"Rule number {i}:" for i in range(30))]:
            self.assertIn(expected, text)

    def test_open_uses_the_summary_of_a_long_rule(self):
        self.v.save("orbyx", "rule", "Long", "step " * 300 + "LAST STEP", summary="Do every step, also the last one")
        text = self.v.open("orbyx")
        self.assertIn("Do every step, also the last one (exact words: show orbyx/long)", text)
        self.assertIn("LAST STEP", self.v.show("orbyx/long"))

    def test_vaults_do_not_mix(self):
        self.v.save("orbyx", "note", "Private", "personal thing")
        vault.init(self.dir / "work", "work", "en")
        work = vault.pick_vault("work")
        work.new_project("rpa")
        with self.assertRaises(vault.VaultError):
            vault.pick_vault()
        self.assertEqual(vault.pick_vault(project="rpa").name, "work")
        with self.assertRaises(vault.VaultError):
            work.copy("orbyx/private", "rpa")
        self.assertEqual(work.search("personal thing"), [])

    def test_names_cannot_leave_the_vault(self):
        for bad in ("../../etc", "C:\\Windows", "con", "日本"):
            self.assertEqual(self.v.project_dir(bad).parent, self.v.root / "proyectos")
        with self.assertRaises(vault.VaultError):
            self.v.save("orbix", "note", "typo", "project does not exist")

    def test_notes_edited_in_obsidian(self):
        p = self.v.root / "proyectos" / "orbyx" / "ideas.md"
        write(p, "---\ntags:\n  - ui\n  - 'dark mode'\n---\nUse the blue palette\n")
        self.assertEqual(self.v.find("ideas").meta["tags"], ["ui", "dark mode"])
        self.assertEqual(self.v.search("palette")[0]["ref"], "orbyx/ideas")
        self.v.save("orbyx", "note", "Palette", "Green now", replaces="orbyx/ideas")
        after = p.read_text(encoding="utf-8")
        self.assertIn("  - 'dark mode'\nstatus: \"replaced\"", after)
        self.assertIn("Use the blue palette", after)

    def test_import_repo_memory_once(self):
        repo = self.dir / "repo"
        repo.mkdir()
        con = bto.connect(repo)
        bto.remember(con, "regla", "Always in pesos")
        bto.save_handoff(con, "# Handoff\nnext: test")
        con.close()
        self.assertEqual(self.v.import_memory(repo, "shop"), {"imported": 2, "already_there": 0})
        self.assertEqual(self.v.import_memory(repo, "shop"), {"imported": 0, "already_there": 2})
        self.assertIn("[rule] Always in pesos", self.v.open("shop"))

    def test_secrets_are_redacted_and_block_sync(self):
        self.assertEqual(self.v.save("orbyx", "note", "Key", f"it is {FAKE_ANTHROPIC}")["redacted"], 1)
        self.assertNotIn(FAKE_ANTHROPIC, self.v.show("orbyx/key"))
        vault.git(self.v.root, "init", "-q")
        write(self.v.root / "by-hand.md", FAKE_ANTHROPIC)
        with self.assertRaisesRegex(vault.VaultError, "by-hand.md"):
            self.v.sync()

    def test_sync_refuses_public_repository(self):
        vault.git(self.v.root, "init", "-q")
        vault.git(self.v.root, "remote", "add", "origin", "https://github.com/a/b.git")
        with unittest.mock.patch.object(vault, "is_public", return_value=True):
            with self.assertRaisesRegex(vault.VaultError, "PUBLIC"):
                self.v.sync()

    def test_two_devices_and_conflict(self):
        remote = self.dir / "remote.git"
        remote.mkdir()
        vault.git(remote, "init", "-q", "--bare")
        a = vault.Vault(Path(vault.init(self.dir / "a", "shared", "en", str(remote))["path"]))
        a.new_project("shop")
        a.save("shop", "rule", "Prices", "In pesos")
        self.assertTrue(a.sync()["pushed"])
        os.environ["BTO_HOME"] = str(self.dir / "home-b")
        r = vault.init(self.dir / "b", "ignored", "es", str(remote))
        self.assertEqual((r["name"], r["created"]), ("shared", False))
        b = vault.Vault(Path(r["path"]))
        self.assertEqual(b.find("shop/prices").text, "In pesos")
        for v, word in ((a, "dollars"), (b, "euros")):
            p = v.find("shop/prices").path
            vault.write_text(p, vault.read_text(p).replace("In pesos", f"In {word}"))
        a.sync()
        with self.assertRaisesRegex(vault.VaultError, "prices.md"):
            b.sync()
        self.assertEqual(b.find("shop/prices").text, "In euros")

    def test_start_connects_syncs_and_opens(self):
        remote = self.dir / "remote.git"
        remote.mkdir()
        vault.git(remote, "init", "-q", "--bare")
        vault.git(remote, "symbolic-ref", "HEAD", "refs/heads/main")
        a = vault.Vault(Path(vault.init(self.dir / "a", "shared", "en", str(remote))["path"]))
        a.new_project("shop")
        a.save("shop", "rule", "Prices", "In pesos")
        a.sync()
        self.assertFalse(a.sync()["pushed"])  # nothing new to upload
        os.environ["BTO_HOME"] = str(self.dir / "home-b")
        url, into = remote.as_uri(), str(self.dir / "b")
        r = vault.start(url, "shop", into)
        self.assertEqual((r["vault"], r["sync"], r["warning"][:9]), ("shared", "up to date", "Could not"))
        self.assertIn("In pesos", r["context"])
        a.save("shop", "rule", "Currency", "Never dollars")
        a.sync()
        for source in (url, "shared", into):  # already on this device: reused, not cloned again
            r = vault.start(source, "shop")
            self.assertEqual(Path(r["path"]), Path(into).resolve())
            self.assertIn("Never dollars", r["context"])
        shutil.move(str(remote), str(self.dir / "gone.git"))
        r = vault.start("shared", "shop")
        self.assertEqual(r["sync"], "NOT SYNCED")
        self.assertIn("out of date", r["warning"])
        self.assertIn("In pesos", r["context"])

    def test_start_never_creates_or_accepts_unsafe_sources(self):
        for source in ("me/vault", "github.com/me/vault", "https://github.com/me/vault/"):
            self.assertEqual(vault.repo_url(source), "https://github.com/me/vault")
        self.assertTrue(vault.same_repo("git@github.com:Me/vault.git", "https://github.com/me/vault"))
        self.assertFalse(vault.same_repo("https://github.com/me/vault2", "https://github.com/me/vault"))
        with self.assertRaisesRegex(vault.VaultError, "token"):
            vault.start("https://user:pass@github.com/me/vault")
        with unittest.mock.patch.object(vault, "is_public", return_value=True):
            with self.assertRaisesRegex(vault.VaultError, "PUBLIC"):
                vault.start("me/vault", into=str(self.dir / "p"))
        empty = self.dir / "empty.git"
        empty.mkdir()
        vault.git(empty, "init", "-q", "--bare")
        with self.assertRaisesRegex(vault.VaultError, "no vault yet"):
            vault.start(empty.as_uri(), into=str(self.dir / "e"))
        self.assertFalse((self.dir / "e" / vault.META_FILE).exists())


class SessionModeTests(unittest.TestCase):
    HOOK = ROOT / "hooks" / "session-start.sh"

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def bto(self, *args):
        r = subprocess.run([sys.executable, str(SCRIPTS / "bto.py"), "--json", "-C", str(self.dir), *args],
                           capture_output=True, text=True, encoding="utf-8", check=True)
        return json.loads(r.stdout)

    def hook(self, **env):
        e = dict(os.environ, CLAUDE_PROJECT_DIR=str(self.dir), CLAUDE_PLUGIN_ROOT=str(ROOT), **env)
        if "BTO_SESSION_MODE" not in env:
            e.pop("BTO_SESSION_MODE", None)
        return subprocess.run(["bash", str(self.HOOK)], capture_output=True, text=True, encoding="utf-8",
                              env=e, check=True).stdout

    def test_session_on_off_status(self):
        self.assertFalse(self.bto("session", "status")["session_mode"])
        self.assertTrue(self.bto("session", "on")["session_mode"])
        self.assertTrue((self.dir / ".bitfryx" / "session-mode").exists())
        self.assertFalse(self.bto("session", "off")["session_mode"])

    def test_skill_has_session_block(self):
        skill = (ROOT / "skills" / "bitfryx-token-optimizer" / "SKILL.md").read_text(encoding="utf-8")
        start, end = skill.index("<!-- session-mode:start -->"), skill.index("<!-- session-mode:end -->")
        self.assertIn("## Session mode", skill[start:end])

    @unittest.skipIf(os.name == "nt" or not shutil.which("bash"), "hook test needs a POSIX bash")
    def test_hook_is_opt_in(self):
        self.assertEqual(self.hook(), "")
        self.bto("session", "on")
        out = self.hook()
        self.assertIn("session mode is ON", out)
        self.assertIn("## Session mode", out)
        self.assertNotIn("session-mode:start", out)
        self.assertEqual(self.hook(BTO_SESSION_MODE="0"), "")
        self.bto("session", "off")
        self.assertIn("## Session mode", self.hook(BTO_SESSION_MODE="1"))

    def test_hooks_json_points_to_script(self):
        cfg = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))
        cmd = cfg["hooks"]["SessionStart"][0]["hooks"][0]["command"]
        self.assertIn("${CLAUDE_PLUGIN_ROOT}/hooks/session-start.sh", cmd)
        self.assertTrue(self.HOOK.exists())


class CliAndManifestTests(unittest.TestCase):
    def test_doctor_and_tokens(self):
        r = subprocess.run([sys.executable, str(SCRIPTS / "bto.py"), "doctor"], capture_output=True, text=True,
                           encoding="utf-8", check=True)
        self.assertIn('"bto"', r.stdout)
        r = subprocess.run([sys.executable, str(SCRIPTS / "bto.py"), "--json", "tokens", str(ROOT / "README.md")],
                           capture_output=True, text=True, encoding="utf-8", check=True)
        self.assertGreater(json.loads(r.stdout)["total_est_tokens"], 100)

    def test_manifests_are_consistent(self):
        plugin = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
        self.assertEqual(market["plugins"][0]["name"], plugin["name"])
        self.assertEqual(plugin["version"], bto.VERSION)
        skill = (ROOT / "skills" / plugin["name"] / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(skill.startswith("---\nname: " + plugin["name"] + "\n"))
        desc = next(ln for ln in skill.splitlines() if ln.startswith("description: "))
        self.assertLessEqual(len(desc) - len("description: "), 1024)

    @unittest.skipUnless(os.environ.get("BTO_TEST_MCP"), "set BTO_TEST_MCP=1 with the mcp package installed")
    def test_mcp_server_loads(self):
        import asyncio
        import bto_mcp
        names = [t.name for t in asyncio.run(bto_mcp.mcp.list_tools())]
        self.assertIn("build_task_context", names)
        self.assertNotIn("vault_save", names)  # only with --vault
        with tempfile.TemporaryDirectory() as d, unittest.mock.patch.dict(os.environ, {"BTO_HOME": d}):
            vault.init(Path(d) / "v", "test", "en")
            bto_mcp.use_vault("test")
            names = [t.name for t in asyncio.run(bto_mcp.mcp.list_tools())]
            bto_mcp.vault_new_project("shop")
            bto_mcp.vault_save("shop", "rule", "Prices", "In pesos")
            self.assertIn("In pesos", bto_mcp.vault_open("shop"))
        self.assertIn("vault_save", names)


if __name__ == "__main__":
    unittest.main()
