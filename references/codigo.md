# Modo código: trabajar en un repo sin cargarlo entero

## Flujo

1. **¿Hay índice?** `bto.py -C RUTA status`. Si no hay archivos indexados y el proyecto no es
   chico: `init` y `scan`. Si `ultimo_scan` es viejo o se editó algo, `scan` de nuevo (es
   incremental: solo relee lo que cambió de tamaño o fecha).
2. **Paquete de la tarea**: `bto.py -C RUTA pack "descripción concreta de la tarea"`. Trae el
   último handoff, las reglas guardadas y los extractos con número de línea. Escribir la tarea
   con los nombres que aparecerían en el código (campo, función, mensaje de error, pantalla),
   no solo con el objetivo de negocio.
3. **Si falta evidencia**: `search` con términos más chicos y literales (`"txtPuntoVenta"`,
   `"parse_factura"`, el texto exacto del error). Para ubicarse en una carpeta: `outline --path X`.
4. **Leer el rango justo**: con los `L123` del extracto, leer ±30 líneas alrededor, no el archivo.
5. **Archivo completo** solo para reescribirlo o si es chico (los archivos de hasta ~40 líneas
   ya vienen enteros en el pack).
6. **Después de editar**: `scan` y, si salió una regla o decisión, `remember`.

## Qué guardar en la memoria del proyecto

Lo que va a seguir siendo cierto en un mes y que no se deduce leyendo el código:

- `regla`: reglas de negocio que el código tiene que respetar (entran a todos los packs).
  Ej.: "Facturas mayoristas: punto de venta 0005; el ERP pone 0001 por defecto".
- `restriccion`: lo que no se puede tocar (también entra siempre). Ej.: "Las carpetas ENTRADA /
  PROCESADOS / ERRORES no se renombran (otras PC dependen de esos nombres)".
- `decision`: elecciones de diseño con su porqué en una línea.
- `nota`: lo demás que valga la pena.

No guardar: el estado del bug de hoy (eso va al handoff), secretos, datos personales.

## Respuestas con cambios

Formato preferido para un cambio:

```
erp_driver.py — ErpDriver.cargar (L5-L8)
<solo el bloque nuevo>
```

Si son varios archivos, uno por bloque. Nada de reimprimir funciones que no cambian.

## Ajustes por tipo de proyecto

Crear `.bitfryxignore` en la raíz (mismo formato simple que `.gitignore`; también se respeta el
`.gitignore`) para sacar ruido que el escaneo no reconoce solo. Ejemplos:

```
# React + Supabase (dashboards)
src/types/database.types.ts
supabase/.temp/
# Expo / React Native (si se hizo prebuild)
android/
ios/
# Python de escritorio (RPA)
*.spec
installer/
ENTRADA/
PROCESADOS/
ERRORES/
# workflows de n8n exportados al repo: mejor verlos con n8n_slim
workflows/*.json
```

Ya se omiten solos: `node_modules`, `venv`/`.venv`, `dist`, `build`, `.next`, `.expo`,
`__pycache__`, carpetas ocultas (salvo `.github`), lockfiles, `*.min.js`, binarios, archivos de
más de 500 KB y archivos de secretos.

- **Apps Script** (`.gs`) se indexa con sus funciones.
- **Migraciones SQL** (`supabase/migrations`) son un buen mapa del modelo de datos: el
  `outline` muestra las tablas creadas.
- **Repos en GitHub sin clonar**: para una foto comprimida de todo el repo, Repomix con
  `--remote` y `--compress` (ver `herramientas-externas.md`).

## Límites del índice

- La búsqueda es léxica (palabras), no semántica: si no aparece, probar sinónimos o el nombre
  técnico. Tolera tildes, mayúsculas, plurales simples y `snake_case`.
- El índice vive en `RUTA/.bitfryx/index.sqlite3`; borrar esa carpeta lo reinicia sin tocar el
  proyecto. Si un archivo de código tenía un secreto, en el índice queda `[REDACTADO]`: para
  editar esa línea, leer el archivo real.

## MCP opcional (Claude Desktop / Claude Code)

Solo si se puede instalar el paquete `mcp` (`pip install --user mcp`). Configuración en
`claude_desktop_config.json`, con rutas absolutas:

```json
"bitfryx-bto": {
  "command": "python",
  "args": ["C:\\ruta\\al\\skill\\scripts\\bto_mcp.py", "--root", "C:\\ruta\\al\\proyecto", "--scan"]
}
```

Herramientas: `project_status`, `project_outline`, `search_project_files`,
`build_task_context`, `get_project_memory`, `save_project_memory` (esta última solo escribe en
la memoria local). Un servidor por proyecto. Si no se puede instalar nada, el CLI hace lo mismo.
