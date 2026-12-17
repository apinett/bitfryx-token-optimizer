# Logs, planillas, PDFs y capturas

## Logs y salidas de consola

`python log_trim.py archivo.log` conserva:
- tracebacks completos de Python y líneas con error/exception/fail/timeout/warning (más 3 de
  contexto, `--context N`);
- las últimas 120 líneas (`--tail N`);
- con `--grep TEXTO`, todo lo que mencione un pedido, un cliente, un id de documento;
- y colapsa líneas repetidas que solo cambian en hora o números ("Esperando respuesta… (×240)").

En una prueba, un log de 2.500 líneas (~43.000 tokens est.) quedó en 18 líneas (~270) sin
perder el traceback ni los avisos. Si el error no está en lo recortado, pedir la ventana de
tiempo en que ocurrió o subir `--tail`, en vez de leer el log entero.

Para un traceback suelto: el último frame y la línea del error suelen alcanzar; si hay
"During handling of the above exception…", hace falta la cadena completa.

## Planillas (Google Sheets, Excel, CSV)

1. **Estructura primero**: nombres de pestañas (metadatos del archivo) y la fila de
   encabezados de la pestaña que importa.
2. **Rango justo**: pedir solo las columnas y filas necesarias (por ejemplo `A1:J200` de la
   pestaña de la semana en curso), no todo el libro.
3. **Para entender datos**: total de filas + 5 de muestra + las filas que cumplen el filtro
   (id, fecha, estado). Contar y filtrar con código, no leyendo filas en el chat.

Vistazo rápido a un CSV local sin instalar nada:

```python
import csv, itertools, sys
with open(sys.argv[1], newline="", encoding="utf-8-sig") as f:
    r = csv.reader(f); head = next(r); rows = list(r)
print(head); print(len(rows), "filas")
for row in itertools.islice(rows, 5): print(row)
```

## PDFs (facturas, remitos, documentos escaneados)

- Extraer texto solo de la página o páginas relevantes; un documento así rara vez necesita más de 1–2.
- Para diseñar o corregir un parser: 1–2 documentos representativos por tipo (y el que falla),
  no veinte. Mostrar el texto extraído alrededor del campo, no el documento completo.
- Si el PDF es escaneado (sin texto), recién ahí verlo como imagen.

## Capturas de pantalla e imágenes

Una imagen cuesta aproximadamente ancho × alto / 750 tokens (por ejemplo 1000×1000 px ≈ 1.300).
Recortar a la zona que importa (el formulario, el mensaje de error) y achicar a ≤ 1000
px de ancho antes de enviarla; para leer texto, a veces conviene copiar el texto en vez de la
captura.
