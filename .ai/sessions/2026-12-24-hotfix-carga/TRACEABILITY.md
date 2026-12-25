# TRACEABILITY

## Session metadata

- id: 2026-12-24-hotfix-carga
- fecha: 2026-12-24 (cerrada el 2026-12-25)
- rama: `hotfix/carga-datos` (worktree `.claude/worktrees/hotfix-carga`), desde `develop` en `5b800680`
- skill: hotfix
- fase: PLAN + IMPLEMENT + AUDIT_CODE propio. Sin parada para aprobar tras AUDIT_PLAN. PR 87 fusionado el 2026-12-25; versión 3.18.3

## Prompt issued

«Hotfix de carga — CSV desplazado, Parquet, Excel disperso y número a texto; el resto queda pendiente», tras la auditoría
de la web completa del 2026-12-24.

## Causa y arreglo

| Hallazgo | Causa | Arreglo |
|---|---|---|
| C-1 CSV desplazado | Con más campos que la cabecera en la primera fila, pandas usa las primeras columnas como índice | `files._csv_fields` rechaza el fichero (`uploads.csv_extra_fields`) |
| A-1 enteros de Parquet | `to_pandas()` pasa a `float` un entero con nulos | `integer_object_nulls=True` |
| A-2 índice de Parquet | Los metadatos de pandas sacan esas columnas del `DataFrame` | `ignore_metadata=True` y `files._parquet_range` para el índice que solo está en los metadatos |
| `Int64` con nulos | Mismos metadatos: pandas pedía el tipo `Int64` | `ignore_metadata=True` |
| A-3 número a texto | `BulkCrud` no convierte un número hacia una columna de texto (G104) | `bulk._texts` en la vista previa, el recuento y la carga |
| A-4 Excel disperso | calamine reserva todo el rectángulo y aborta el proceso de la API | `files.describe_upload` lee el libro en un subproceso |

## Validación

- Las pruebas nuevas fallan sin el arreglo y pasan con él (`tests/unit/test_bulk_file_values.py`, más una del endpoint en
  `tests/api/test_bulk.py`).
- Backend completo, con util_bbdd 10.0.1: 576 pruebas de API; 909 unitarias y de integración, y 127 omitidas (piden motores
  reales). ruff, mypy (173 ficheros), contrato OpenAPI y `zensical build --strict`, correctos.
- Frontend: sin cambios y sin ejecutar en local; lo pasa el CI.

## Directrices para Futuras IAs

- **[uploads]**: la API usa `files.describe_upload`, no `files.describe`: con un `.xlsx`, `describe` puede abortar el proceso.
- **[uploads]**: pandas guarda un índice de enteros equiespaciados solo en los metadatos del Parquet (`kind: range`), sin
  columna; el resto de índices, como columna.
- **[bulk]**: `_prepare` recibe el bloque del fichero sin convertir; `_mapped` y `_scan` aplican `_texts`. Un camino nuevo que
  lea bloques tiene que hacerlo también.
- **[entorno]**: con un `.venv` atrasado respecto a `uv.lock`, mypy y pytest dan errores falsos.

## Veredicto final

Veredicto: GO_CONDICIONAL
Pendientes al cierre:

- Fechas y lógicos de un Excel hacia una columna de texto: la vista previa sigue fallando con `CompileError` (G104).
- Un Excel disperso aún puede agotar la memoria del subproceso de un job: no hay tope de celdas.
- Un fichero con nombres de columna repetidos se acepta, y solo se carga una de las columnas. Es anterior al hotfix.
- Sin probar en motores reales ni en el contenedor Linux (`forkserver`); el tiempo del subproceso solo se ha medido en Windows.
- G104 y G105, en la librería. El resto de hallazgos de la auditoría, sin tocar.
