# BITFRYX Token Optimizer

Skill para Claude que ahorra tokens y contexto en el trabajo diario: en vez de pegar archivos,
exports o logs enteros, le da a Claude solo lo que necesita para decidir bien.

- **Repos de código**: índice local (SQLite + FTS5) con mapa del proyecto, búsqueda tolerante a
  tildes y plurales, y paquetes de contexto con extractos `L123:` dentro de un presupuesto.
- **n8n**: convierte un export de workflow en un esquema compacto (nodos, parámetros, conexiones).
- **Logs**: conserva tracebacks y errores con contexto, el final del log, y colapsa repeticiones.
- **Sesiones largas**: plantilla de handoff para seguir en un chat nuevo sin arrastrar todo.
- **Seguridad**: excluye `.env`, claves y credenciales, y redacta por contenido tokens de
  Anthropic, Meta/WhatsApp, Resend, GitHub, Google, JWT y cadenas de conexión.

Mediciones de ejemplo (estimadas, caracteres/4):

| Caso | Antes | Después |
|---|---|---|
| Workflow de n8n con `pinData` | ~12.600 tokens | ~400 |
| Log de 2.500 líneas | ~43.000 tokens | ~270 |
| Tarea en un repo de 39 archivos (5 archivos relevantes) | ~44.000 tokens | ~2.200 |

## Instalación

**Como skill de Claude:** descargar el repo como `.zip` (o empaquetar la carpeta) y subirlo
donde se administran los skills en Claude, o copiar la carpeta a `~/.claude/skills/` para
Claude Code.

**Scripts sueltos:** Python 3.9+, solo biblioteca estándar. No hace falta instalar nada.

```bash
python scripts/bto.py doctor                       # verifica Python, SQLite y FTS5
python scripts/bto.py -C RUTA init                 # crea RUTA/.bitfryx/ y lo agrega a .gitignore
python scripts/bto.py -C RUTA scan                 # indexa (incremental)
python scripts/bto.py -C RUTA outline              # mapa: archivos + clases/funciones
python scripts/bto.py -C RUTA pack "tarea"         # contexto listo para pegar
python scripts/n8n_slim.py workflow.json           # workflow de n8n compacto
python scripts/log_trim.py app.log --grep PED-10   # log recortado
```

`scripts/bto_mcp.py` expone lo mismo como servidor MCP (requiere `pip install mcp`, compatible
con las versiones 1.x y 2.x del SDK).

## Estructura

```
SKILL.md                      # instrucciones y tabla de situaciones
references/                   # una guía por caso: código, n8n, logs y datos, sesiones, herramientas
scripts/bto.py                # índice, búsqueda, pack, memoria, handoff, tokens
scripts/n8n_slim.py           # workflows de n8n
scripts/log_trim.py           # logs
scripts/bto_mcp.py            # servidor MCP opcional
```

## Notas

- Las cifras de tokens son estimaciones (caracteres/4), no conteos del tokenizador.
- La búsqueda es léxica, no semántica.
- Herramientas externas evaluadas (Repomix, Serena, ccusage, bm25s) y por qué se usan o no:
  ver `references/herramientas-externas.md`.

Hecho por **BIFRYX** · Licencia [MIT](LICENSE).
