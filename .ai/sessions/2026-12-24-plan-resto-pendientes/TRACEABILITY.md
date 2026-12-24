# TRACEABILITY

## Session metadata

- id: 2026-12-24-plan-resto-pendientes
- fecha: 2026-12-24
- rama: web `claude/plan-resto-pendientes-888725`; librería `claude/pendientes-10-0-2` (worktree propio)
- fase: PLAN + AUDIT_PLAN + IMPLEMENT. PR 83 (web) y 62 (librería) fusionados el 2026-12-24; versiones web 3.18.1 y librería 10.0.2

## Resultado

| Punto | Estado |
|---|---|
| 1. `safe_path` en Windows | Hecho. La prueba nueva falla sin el arreglo y pasa con él |
| 2. «Primeras filas» | Hecho. Comprobado con Playwright a 375 y 320 px, también con el teclado |
| 3. `_create_flat_sheet` | Hecho. El Excel de una BD SQLite de ejemplo es idéntico antes y después |
| 4. Etiquetas | `v0.18.1` local alineada con GitHub (`3468c104`; antes `38c94ada`). Las otras cuatro, sin tocar |
| 5. Ejemplo de Oracle | Probado en Oracle 11.2 XE en modo thick, y documentado |

## Cambios sobre el plan

- Punto 3: `_process_view` también creaba una lista que nadie leía (`data_flat_tmp`). Se quita con lo demás.
- Punto 5: la prueba de integración sí necesitaba un cambio, `DEFAULT TABLESPACE USERS` al crear su usuario. Sin él, en
  Oracle 11 XE da `ORA-01950`. No se ha repetido en Oracle 23.

## Otras tablas a 375 px (decisión D2)

Arregladas después de la 3.18.1, en la rama `fix/tablas-movil`, con `components/ScrollTable.tsx`. Medidas todas las vistas
de ejecuciones, carga, motores y conexiones a 375 y 320 px, con los datos de sus pruebas y con un nombre largo: ninguna
se corta. Queda la de inicio, que solo muestra versiones cortas. Antes del arreglo:

| Tabla | Recorte medido | Con un nombre de 43 caracteres más |
|---|---|---|
| Columnas del formulario de carga (`BulkTab.tsx:302`) | 403 px, con un valor largo de ejemplo | 656 px |
| Ficheros subidos (`UploadCard.tsx:31`) | 15 px | 316 px |
| Una tabla sin nombre accesible de la comparación (probablemente `DiffViewer.tsx:44`) | 0 | 162 px |

También se cortaban los índices, las particiones y el contador del resultado de la carga, los historiales, la ficha del
motor y la de la conexión. Las constraints del volcado y las FK circulares parten el texto y caben.

## Validación

- Web: backend 879 pruebas unitarias y 575 de API; `ruff` en los ficheros tocados, `mypy` y contrato OpenAPI; frontend
  completo, `lint`, formato y `build`.
- E2E en una instancia aislada (puerto 8097): todo pasa salvo la prueba contra el bench PostgreSQL, que no estaba
  levantado. Seis pruebas fallaron primero por la configuración de esa instancia; corregida, pasan.
- Librería: 9473 pruebas unitarias, `ruff`, `mypy` y `zensical build --strict`.

## Directrices para Futuras IAs

- **[workspace]**: en Windows, `Path.resolve()` puede devolver `\\?\C:\…` si otro proceso crea la carpeta padre a la vez. Quita
  el prefijo antes de `is_relative_to`.
- **[frontend]**: `Card` recorta (`overflow: hidden`). Una tabla que pueda no caber usa `components/ScrollTable.tsx`.
- **[e2e]**: tras cambiar el ancho de la ventana, mide con `expect.poll`: el diseño tarda en asentarse.
- **[oracle]**: los ejemplos admiten `oracle_client_mode` y `oracle_client_path` en la URL.

## Veredicto final

Veredicto: GO (la publicación la autoriza el responsable)
