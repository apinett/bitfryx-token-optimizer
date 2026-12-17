# Sesiones largas y handoff

Cada mensaje nuevo arrastra toda la conversación anterior. Un chat que ya pasó por varios
archivos, logs y salidas de herramientas cuesta cada vez más por turno, y además la información
vieja compite con la nueva. Cortar a tiempo y seguir en un chat nuevo con un buen handoff es,
en el día a día, el mayor ahorro.

## Cuándo proponer un corte

- Se terminó un entregable o una fase y lo que sigue es otra cosa.
- Cambió el tema (del RPA a n8n, de un bug a una función nueva).
- La conversación ya tiene muchas salidas grandes (archivos, logs, workflows) que no se van a
  volver a necesitar.
- El usuario dice "seguimos mañana", "pasame un resumen", "arranco otro chat".

Proponerlo en una línea, sin insistir; la decisión es del usuario.

## Plantilla de handoff (≤ 350 palabras)

```markdown
# Handoff — <proyecto> — <fecha>
## Objetivo
<una o dos líneas: qué se busca y cómo se sabe que está terminado>
## Estado
- Hecho y verificado: …
- Hecho sin verificar: …   ← separar siempre estas dos
## Decisiones (con el porqué en una línea)
- …
## Archivos tocados
- ruta/archivo.py — qué cambió (función/zona)
## Pendiente / bloqueos
- …
## Próximo paso concreto
<la primera acción del próximo chat, con el comando o archivo>
## Cómo verificar
<prueba o dato real para confirmar>
```

Sin secretos ni datos personales. Nombres de archivo y funciones exactos (sirven de términos
de búsqueda para el `pack` del chat siguiente).

## Dónde dejarlo

- Si el proyecto tiene índice: `bto.py -C RUTA handoff save -` (se conservan los últimos 5) y
  el próximo `pack` lo incluye solo.
- Si no: entregarlo como bloque de texto para pegar al abrir el chat nuevo, o guardarlo como
  `HANDOFF.md` en el repo si el usuario lo prefiere.
- Lo que sea durable (reglas, restricciones) va además a `remember`, porque el handoff se
  reemplaza y la memoria no.

## Al abrir el chat nuevo

Pegar el handoff y pedir el `pack` del próximo paso. No re-pegar el código ni los logs del chat
anterior: si hacen falta, se buscan de nuevo con `search` o se recortan otra vez.
