# Herramientas externas evaluadas (GitHub)

Criterio: proyectos con muchas estrellas, mantenimiento activo y buena recepción; usar el
repo completo solo si hace falta, si no tomar la idea o una parte. Evaluación de diciembre
2026; verificar versión antes de instalar.

| Herramienta | Qué resuelve | Decisión |
|---|---|---|
| **Repomix** (yamadashy/repomix, ~26–28k ★, MIT) | Empaqueta un repo entero en un archivo para IA, con conteo de tokens, Secretlint y `--compress` con Tree-sitter (~70% menos tokens) | Usar **solo su CLI**, cuando hace falta una foto de *todo* el repo |
| **Serena** (oraios/serena, muy activo) | MCP con lectura y edición a nivel de símbolo vía language servers | **Más adelante**, para repos grandes en Claude Code/Desktop |
| **ccusage** (ryoppippi/ccusage) | Consumo real de tokens y costo de Claude Code leyendo sus JSONL locales | Usar **solo para medir** en Claude Code |
| **bm25s** (xhluca/bm25s) | BM25 ultra rápido en Python | **No adoptado**: suma numpy/scipy; SQLite FTS5 ya trae `bm25()` y alcanza para cientos o miles de archivos |
| **SQLite FTS5** (incluido en Python) | Búsqueda de texto con ranking BM25 y sin tildes | **Adoptado** en `bto.py` (con BM25 en Python como respaldo si falta FTS5) |
| Idea de *repo map* (aider) | Mapa de símbolos por archivo | **Tomada la idea** para `outline`, con `ast`/regex en vez de Tree-sitter para no sumar dependencias |

## Repomix: cuándo y cómo

Para compartir la estructura completa de un repo (por ejemplo cargarlo como conocimiento de un
Proyecto de Claude, o mirar un repo de GitHub sin clonarlo):

```bash
npx repomix --remote usuario/repo --compress --style markdown -o repo.md
npx repomix --include "src/**,supabase/migrations/**" --compress --remove-comments
```

Necesita Node (`npx`). Si en la PC no se puede instalar Node, correrlo en WSL o en un servidor.
Para tareas puntuales, `bto.py pack` es más barato que cualquier empaquetado del repo entero.

## Serena: cuándo vale la pena

Cuando un repo pasa de algunos cientos de archivos y hay que navegar referencias ("quién llama
a esta función") o renombrar en muchos lugares. Requiere `uv` y los language servers de cada
lenguaje: pesado para una notebook de 8 GB, así que conviene en otra máquina o más adelante.

## Medir de verdad

- **Claude Code**: `npx ccusage daily` / `session` (lee los registros locales; no cubre la app
  de Claude).
- **API** (apps propias que llaman a Claude): el endpoint de conteo de tokens de Anthropic da el
  número exacto de un request; para bajar costos ahí, prompt caching del system prompt fijo,
  recortar el historial que se reenvía y usar un modelo chico para tareas simples. Revisar la
  documentación vigente en docs.claude.com antes de implementarlo.
- **App de Claude (chat)**: no hay contador expuesto; usar las estimaciones de los scripts como
  orden de magnitud.
