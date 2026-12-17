# Modo n8n: workflows sin el peso del export

Un export de n8n trae posiciones, ids, `webhookId`, `pinData` (datos fijados, que pueden ser
cientos de filas), metadatos y el código completo de cada nodo. Para razonar sobre el flujo
alcanza con nombres, tipos, parámetros que importan y conexiones. En pruebas, un workflow con
`pinData` bajó de ~12.600 a ~400 tokens estimados en modo esquema.

## Flujo

1. **Esquema primero**: `python n8n_slim.py workflow.json`
   - nodos con tipo, credencial (solo el nombre), parámetros no vacíos y las primeras líneas de
     cada nodo de código;
   - conexiones `A → B`, con `[true]/[false]` en los IF y `[0]/[1]…` en Switch.
2. **Un nodo en detalle**: `--node "Nombre del nodo"` muestra su JSON completo limpio y qué le
   entra y qué le sale. Usarlo para el nodo que hay que cambiar, no para todos.
3. **JSON limpio**: `--json` cuando hace falta un JSON editable. No es reimportable tal cual:
   le faltan posiciones e ids; para reimportar, editar el nodo en n8n o pegar solo el nodo.
4. Acepta un workflow, una lista o la respuesta de la API (`{"data": [...]}`); `-` lee stdin.

## Con el n8n conectado por MCP

- Pedir un workflow puntual por id o nombre, no listados con detalle de todos.
- Ejecuciones: traer solo las fallidas y del nodo que falló, el mensaje de error y 1–3 ítems de
  muestra con el total ("312 ítems; muestra: …"), no la salida completa de cada nodo.
- Si la herramienta devuelve el workflow entero, guardarlo en un archivo y pasarlo por
  `n8n_slim` antes de seguir razonando con él.

## Al proponer cambios

- Nodos de código: devolver solo el `jsCode` nuevo (o el fragmento que cambia, con su línea).
- Otros nodos: indicar el nodo y los campos que cambian (`options.timeout: 10000 → 20000`), no
  el workflow entero.
- Nodos nuevos: el JSON de ese nodo solo, más la conexión a agregar (`A → Nuevo → B`).

## Secretos

`n8n_slim` reemplaza las credenciales por su nombre y redacta tokens en headers o URLs
(Bearer, JWT, `EAA…` de WhatsApp, etc.). Si en un parámetro aparece `[REDACTADO]`, no pedir el
valor real: el cambio se hace en la credencial de n8n.
