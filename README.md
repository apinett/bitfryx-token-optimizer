# BITFRYX Token Optimizer

An [Agent Skill](https://agentskills.io) that saves tokens and context in everyday AI-assisted
work. Instead of pasting whole files, exports or logs, it gives the agent only what it needs to
decide well. Works with Claude, Codex, Cursor, GitHub Copilot, Gemini CLI and other compatible
agents.

- **Code repositories**: local index (SQLite + FTS5) with a project map, accent- and
  plural-tolerant search, and context packs of `L123:` excerpts within a budget.
- **n8n**: turns a workflow export into a compact outline (nodes, parameters, connections).
- **Logs**: keeps tracebacks and errors with context plus the end of the log, collapsing repeats.
- **Long sessions**: a handoff template to continue in a fresh chat without dragging everything.
- **Vault**: decisions, rules and style as Markdown notes shared across chats and projects, compatible
  with Obsidian and synced through your own private Git repository.
- **Security**: skips `.env`, keys and credential files, and redacts tokens by content
  (Anthropic, OpenAI, Meta/WhatsApp, Resend, GitHub, Google, Slack, JWTs, connection strings).

Example measurements (estimated, characters/4):

| Case | Before | After |
|---|---|---|
| n8n workflow with `pinData` | ~12,600 tokens | ~400 |
| 2,500-line log | ~43,000 tokens | ~270 |
| Task in a 39-file repo (5 relevant files) | ~44,000 tokens | ~2,200 |

The skill itself costs about 250 tokens while idle (its description) and about 2.3k when it fires (estimates).

## Install

```bash
npx skills add apinett/bitfryx-token-optimizer      # any compatible agent
```

```text
/plugin install bitfryx-token-optimizer --marketplace apinett/bitfryx-token-optimizer   # Claude Code
```

```bash
pipx install bitfryx-token-optimizer                # Python package: bitfryx, bitfryx-n8n, bitfryx-log, bitfryx-vault, bitfryx-mcp
```

Claude app: upload the `.skill` file from the
[latest release](https://github.com/apinett/bitfryx-token-optimizer/releases/latest).
MCP setup for Claude Desktop, Cursor, VS Code, Codex and Gemini CLI, manual install and agents
without skills: **[docs/INSTALL.md](docs/INSTALL.md)**.

## Session mode: one command for the whole chat

Invoke the skill once at the start of a conversation and it stays in that chat's context:
from the first message Claude answers compactly, loads context on demand, keeps a silent
ledger of decisions and offers a handoff when a phase ends. Claude confirms with one line; say
**"normal mode"** (or "modo normal") to turn it off.

### Start it: the right `/` for each environment

| Where | Type this as your first message |
|---|---|
| Claude app (web, desktop, mobile) | `/bitfryx-token-optimizer`, or type `/`, search "bitfryx" and pick it. You can add your first task after it. |
| Claude Code, skill installed with `npx skills` or copied | `/bitfryx-token-optimizer session` |
| Claude Code, installed as a plugin | `/bitfryx-token-optimizer:bitfryx-token-optimizer session` (type `/bitfryx` and use autocomplete) |
| Codex, Cursor, GitHub Copilot, Gemini CLI | *"Use the bitfryx-token-optimizer skill in session mode"* (plain text works in every agent) |

Saying *"session mode"* or *"modo sesión"* in any chat where the skill is installed works too.

### Make it the default (no command needed)

| Where | What to set |
|---|---|
| Claude app, one Project (recommended) | Add the line below to the Project's instructions. Only that Project's chats use it. |
| Claude app, every chat | Add the line below in **Settings → Instructions for Claude** (personal preferences). |
| Claude Code, plugin installed | Run `bitfryx session on` (or `python skills/bitfryx-token-optimizer/scripts/bto.py -C . session on`) in the project. The plugin's SessionStart hook then injects the rules at every start, `/clear` and compaction. `session off` turns it off; `BTO_SESSION_MODE=1` in your Claude Code `env` settings turns it on everywhere. Needs `bash` (Git Bash on Windows). |
| Claude Code without the plugin | Add the line below to the project's `CLAUDE.md`. |
| Codex, Cursor, Copilot, Gemini CLI | Add the line below to `AGENTS.md` (or `.cursor/rules`, `.github/copilot-instructions.md`, `GEMINI.md`). |

Line to copy:

```text
Use the bitfryx-token-optimizer skill in session mode from the first message of every conversation.
```

In Spanish: `Usá el skill bitfryx-token-optimizer en modo sesión desde el primer mensaje de cada conversación.`

**Cost and limits.** Invoking the skill costs about 2.3k tokens once; the Claude Code hook adds
about 510 tokens when the project turned it on and nothing when it did not. It changes how the
conversation is handled from that moment on; it does not shrink what was already in the chat,
and the Claude app exposes no live token counter. In very long chats the history may be
summarized: in Claude Code the hook re-applies the rules after compaction; elsewhere, invoke
the skill again or start a new chat from the handoff.

## Vault: one memory for all your projects

A vault is a folder of Markdown notes, with one subfolder per project and a `_global` one. What you
decide is stored **in your exact words**, separate from any summary. It opens in Obsidian, but
Obsidian is not required.

1. Create an **empty, private** repository on GitHub, e.g. `my-vault` (no README).
2. Create the vault (`--lang es` for Spanish folder names):

   ```bash
   bitfryx-vault init ~/vaults/personal --name personal --remote https://github.com/YOU/my-vault.git
   bitfryx-vault new shop --summary "Online shop"
   bitfryx-vault sync
   ```

   On another device, `bitfryx-vault start YOU/my-vault shop` connects, syncs and opens the project
   in one step. Without the PyPI package, use `python skills/bitfryx-token-optimizer/scripts/vault.py` instead of `bitfryx-vault`.
3. In a chat with the skill, just say it:

| You say | What happens |
|---|---|
| "Open project shop" | Loads its rules, style, last session and decisions |
| "We'll use Stripe, save it" | Saves your words as a decision and tells you where |
| "Bring the login from orbyx here" | Links the note (follows changes) or copies it (frozen, with its origin) |
| "Close the session" | Saves the summary and proposes what else is worth keeping; you choose |

- Only what you **explicitly** decide is saved on the spot. A replaced decision stays as history.
- Work and personal? Create two vaults: they never mix, and each one syncs with its own repository.
- `sync` uploads nothing if it finds a secret, if the GitHub repository is public, or if the same
  note changed on two devices.
- Coming from `bto.py remember`? `bitfryx-vault import-memory REPO --into PROJECT`.

**Where it works.** Any agent that can run commands on the machine that has the vault (Claude Code,
Codex, Cursor…), Claude Desktop through MCP ([docs/INSTALL.md](docs/INSTALL.md)), and the Claude app.

### From your phone or the web

No server needed: GitHub is the meeting point. Set it up once:

1. Add the skill to Claude, and connect GitHub to Claude with access to your private vault repository.
2. Add this line to your personal instructions in Claude's settings:

   > My BTO vault is github.com/YOU/my-vault. When I ask to open a project, use the
   > bitfryx-token-optimizer skill and open it from there.

From then on, start any new chat with **"Open project shop"**. Without step 2, name the repository in
the message: "session mode, my vault is github.com/YOU/my-vault, open project shop".

The app's workspace is not kept between chats, so the agent pushes each note as it saves it. This
needs a chat that can run commands and reach your repository; if it cannot, the agent should say so.
Opening a vault this way was checked in the Claude mobile app in December 2026.

## Claude Desktop, step by step

There are two routes, and they work well together:

| | A. Skill | B. MCP server |
|---|---|---|
| What it gives you | The working method + scripts, used by Claude when it fits | Tools that index and search **folders on your own computer** |
| Where it runs | Claude's workspace | Your computer |
| Needs | Nothing to install | Python 3.9+ and [uv](https://docs.astral.sh/uv/) (or pip) |

### A. Add the skill (2 minutes)

1. Check that code execution is on: **Settings → Capabilities → "Code execution and file
   creation"** (called "Create and edit files" in the newer settings layout). Skills need it.
   On Team or Enterprise plans an owner must allow plugins and skills for the organization.
2. Download `bitfryx-token-optimizer.skill` from the
   [latest release](https://github.com/apinett/bitfryx-token-optimizer/releases/latest).
3. Open **Plugins** in the sidebar (older layouts: **Customize → Skills**), choose **Add →
   Upload plugin** and select the file. It is a ZIP; if the dialog does not accept the
   `.skill` extension, rename it to `.zip` and upload again.
4. Make sure the skill is switched on in your list.
5. Try it in a new chat: *"I'm going to paste a 3,000-line log, help me find the error without
   wasting tokens"*. Claude should use the skill on its own; you can also pick it by typing `/`.

The skill syncs to your account, so it also works on the web, on mobile and in Claude Code
when you sign in with the same account.

### B. Connect the MCP server to a local project (optional)

Use this when the project lives on your computer and you want Claude Desktop to index it
there, without uploading files.

1. **Install uv** (once), following [its install guide](https://docs.astral.sh/uv/getting-started/installation/),
   then find its full path: `where uvx` (Windows) or `which uvx` (macOS/Linux).
   Claude Desktop does not always see your `PATH`, so use the full path in step 3.
2. **Open the config file**: in Claude Desktop open the app's **Settings** (on Windows from the
   menu or the system tray icon; on macOS from the **Claude** menu in the top bar), go to
   **Developer** and click **Edit Config**. It opens `claude_desktop_config.json`:
   - Windows: `%APPDATA%\Claude\claude_desktop_config.json`
   - macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`
3. **Add the server** inside `mcpServers` (keep any servers you already have). Windows example;
   in JSON every `\` is written `\\`:

   ```json
   {
     "mcpServers": {
       "bitfryx-bto": {
         "command": "C:\\Users\\YOUR_USER\\.local\\bin\\uvx.exe",
         "args": [
           "--from", "bitfryx-token-optimizer[mcp]",
           "bitfryx-mcp",
           "--root", "C:\\path\\to\\your\\project",
           "--scan"
         ]
       }
     }
   }
   ```

   On macOS use the path from `which uvx` (e.g. `/Users/you/.local/bin/uvx`) and a normal
   project path. For a second project, add another entry with a different name
   (`"bitfryx-bto-other"`) and its own `--root`.
4. **Save and restart Claude Desktop completely** (quit it from the tray/menu, not just the
   window). The first start takes a little longer while uv downloads the package.
5. **Check it**: in a new chat, open **+ → Connectors** (or the tools icon) and look for
   `bitfryx-bto` with its six tools (`project_status`, `project_outline`,
   `search_project_files`, `build_task_context`, `get_project_memory`,
   `save_project_memory`). Then ask: *"Use bitfryx-bto to give me the project map"*.

**Without uv** (for example on a machine where you cannot install programs):
`pip install --user "bitfryx-token-optimizer[mcp]"`, find the command with
`where bitfryx-mcp` (Windows) or `which bitfryx-mcp`, and use that full path as `"command"`
with only `["--root", "C:\\path\\to\\your\\project", "--scan"]` as `"args"`.

**If it does not show up**

- Validate the JSON (a missing comma or a single `\` breaks the whole file).
- Make sure `command` and `--root` are full paths that exist.
- Read the logs: `%APPDATA%\Claude\logs` (Windows) or `~/Library/Logs/Claude` (macOS);
  `mcp-server-bitfryx-bto.log` shows the server's own errors.
- Run the same command in a terminal: if it prints an error there, that is the problem;
  if it waits silently, the server works (stop it with Ctrl+C).

The index is stored in `<project>/.bitfryx/` and added to that project's `.gitignore`.

## Use the scripts directly

Python 3.9+, standard library only. Nothing to install.

```bash
S=skills/bitfryx-token-optimizer/scripts
python $S/bto.py doctor                          # check Python, SQLite and FTS5
python $S/bto.py -C PATH init                    # create PATH/.bitfryx/ and add it to .gitignore
python $S/bto.py -C PATH scan                    # index (incremental)
python $S/bto.py -C PATH outline                 # map: files + classes/functions
python $S/bto.py -C PATH pack "task"             # ready-to-paste context
python $S/n8n_slim.py workflow.json              # compact n8n workflow
python $S/log_trim.py app.log --grep ORD-10      # trimmed log
python $S/vault.py --help                        # memory shared across projects
```

## Layout

```
skills/bitfryx-token-optimizer/   # the skill (SKILL.md, references/, scripts/)
.claude-plugin/                   # Claude Code plugin and marketplace manifests
hooks/                            # opt-in SessionStart hook for session mode (Claude Code)
integrations/AGENTS.md            # core rules for agents without skills
docs/INSTALL.md                   # every install route
tests/                            # unittest suite (no dependencies)
```

## Notes

- Token figures are estimates (characters/4). For exact counts, `bto.py tokens FILE --exact` uses
  Anthropic's free counting endpoint (`ANTHROPIC_API_KEY`; secrets are redacted before sending)
  or `tiktoken` for OpenAI models (`--model gpt-4o`).
- Search is lexical, not semantic.
- External tools evaluated (Repomix, Serena, ccusage, bm25s) and why they are used or not:
  `skills/bitfryx-token-optimizer/references/external-tools.md`.
- Run the tests with `python -m unittest discover -s tests -v`.

## En español

Skill para ahorrar tokens y contexto al trabajar con agentes de IA: mapa del proyecto y
extractos con número de línea en vez de archivos enteros, workflows de n8n compactos, logs
recortados y handoffs para seguir en un chat nuevo. Instalación: `npx skills add
apinett/bitfryx-token-optimizer`, el plugin de Claude Code de arriba, o el archivo `.skill` de
la última release para la app de Claude. El skill entiende pedidos en español.

### Modo sesión: un comando para todo el chat

Invocá el skill una vez al principio y queda activo en ese chat: respuestas compactas, contexto
a demanda, minuta interna de decisiones y aviso de handoff al terminar cada fase. Claude lo
confirma en una línea; para apagarlo decí **"modo normal"**.

| Dónde | Qué escribir como primer mensaje |
|---|---|
| App de Claude (web, escritorio, celular) | `/bitfryx-token-optimizer`, o escribí `/`, buscá "bitfryx" y elegilo |
| Claude Code (skill instalado con `npx skills` o copiado) | `/bitfryx-token-optimizer session` |
| Claude Code (instalado como plugin) | `/bitfryx-token-optimizer:bitfryx-token-optimizer session` (escribí `/bitfryx` y usá el autocompletado) |
| Codex, Cursor, Copilot, Gemini CLI | *"Usá el skill bitfryx-token-optimizer en modo sesión"* |

Para que quede **por defecto** sin escribir nada, pegá esta línea en las instrucciones de un
Proyecto de Claude (recomendado), en **Configuración → Instrucciones para Claude** (todos los
chats), en `CLAUDE.md` o en `AGENTS.md`:

```text
Usá el skill bitfryx-token-optimizer en modo sesión desde el primer mensaje de cada conversación.
```

En Claude Code con el plugin, también podés correr `bitfryx session on` en el proyecto: el hook
aplica las reglas al iniciar cada sesión y después de cada compactación (`session off` lo apaga).

### Vault: una memoria para todos tus proyectos

Un vault es una carpeta de notas Markdown, con una subcarpeta por proyecto y una `_global`. Lo que
decidís se guarda **con tus palabras textuales**, aparte de cualquier resumen. Se abre con Obsidian,
pero no hace falta tenerlo.

1. Creá en GitHub un repo **privado y vacío** (sin README), por ejemplo `mi-vault`.
2. Creá el vault:

   ```bash
   bitfryx-vault init ~/vaults/personal --name personal --lang es --remote https://github.com/VOS/mi-vault.git
   bitfryx-vault new tienda --summary "Tienda online"
   bitfryx-vault sync
   ```

   En otra PC, `bitfryx-vault start VOS/mi-vault tienda` conecta, sincroniza y abre el proyecto en un
   solo paso.
3. En el chat, con el skill activo:

| Decís | Qué hace |
|---|---|
| "Abrí el proyecto tienda" | Carga reglas, estilo, última sesión y decisiones |
| "Vamos con Stripe, guardalo" | Guarda tus palabras como decisión y te dice dónde |
| "Traé el login de orbyx a este proyecto" | Lo enlaza (sigue los cambios) o lo copia (queda fijo, con su origen) |
| "Cerrá la sesión" | Guarda el resumen y te propone qué más conservar; elegís vos |

Se guarda en el momento sólo lo que decidís **explícitamente**. Para separar trabajo y personal, creá
dos vaults: no se mezclan nunca. `sync` no sube nada si encuentra un secreto, si el repo de GitHub es
público o si la misma nota cambió en dos dispositivos.

**Desde el celular o la web.** No hace falta un servidor: el punto de encuentro es GitHub. Se prepara
una sola vez:

1. Agregá el skill a Claude y conectá GitHub a Claude con acceso al repo privado de tu vault.
2. Sumá esta línea a tus instrucciones personales, en la configuración de Claude:

   > Mi vault de BTO está en github.com/VOS/mi-vault. Cuando pida abrir un proyecto, usá el skill
   > bitfryx-token-optimizer y abrilo desde ahí.

Después, en cualquier chat nuevo alcanza con **"Abrí el proyecto tienda"**. Sin el paso 2, nombrá el
repo en el mensaje: "modo sesión, mi vault está en github.com/VOS/mi-vault, abrí el proyecto tienda".

La app no conserva los archivos entre chats, así que el agente sube cada nota apenas la guarda. El chat
tiene que poder ejecutar comandos y llegar a tu repo; si no puede, el agente debería avisarte. Abrir un
vault de esta forma se comprobó en la app de Claude para celular en diciembre de 2026.

### Claude Desktop paso a paso

**A. Skill (sin instalar nada)**

1. En **Configuración → Capacidades**, activá "Ejecución de código y creación de archivos"
   (en el diseño nuevo: "Crear y editar archivos").
2. Descargá `bitfryx-token-optimizer.skill` de la
   [última release](https://github.com/apinett/bitfryx-token-optimizer/releases/latest).
3. Andá a **Plugins** en la barra lateral (en versiones anteriores: **Personalizar → Skills**),
   **Agregar → Subir plugin** y elegí el archivo. Si no acepta la extensión `.skill`,
   renombralo a `.zip` (es un ZIP) y subilo de nuevo.
4. Verificá que quede activado y probalo en un chat nuevo, por ejemplo: *"te voy a pegar un log
   largo, ayudame a encontrar el error sin gastar tokens"*.

**B. Servidor MCP para proyectos de tu PC (opcional)**

1. Instalá [uv](https://docs.astral.sh/uv/getting-started/installation/) y buscá su ruta
   completa con `where uvx`.
2. En Claude Desktop abrí la **Configuración** de la app (menú o ícono de la bandeja del
   sistema) → **Developer** → **Edit Config**. Se abre
   `%APPDATA%\Claude\claude_desktop_config.json`.
3. Agregá dentro de `mcpServers` el bloque `bitfryx-bto` del ejemplo de arriba, con tu ruta de
   `uvx.exe` y la carpeta de tu proyecto en `--root` (en JSON, cada `\` va doble: `\\`).
4. Guardá y **cerrá Claude Desktop por completo** (desde la bandeja, no solo la ventana) y
   volvé a abrirlo.
5. En un chat nuevo, en **+ → Conectores**, tiene que aparecer `bitfryx-bto` con 6
   herramientas. Probá: *"usá bitfryx-bto y dame el mapa del proyecto"*.

Sin uv: `pip install --user "bitfryx-token-optimizer[mcp]"`, buscá la ruta con
`where bitfryx-mcp` y usala como `"command"`, con `["--root", "C:\\ruta\\proyecto", "--scan"]`
como `"args"`. Si no aparece: revisá que el JSON sea válido, que las rutas existan y mirá
`%APPDATA%\Claude\logs\mcp-server-bitfryx-bto.log`.

Made by **BIFRYX** · [MIT](LICENSE) license.
