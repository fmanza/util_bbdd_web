# TRAZABILIDAD

## Metadatos de la sesión
- id: 2026-12-21-w11-carga-gz-parquet
- fecha: 2026-12-21
- rama: develop
- skill: new_feature (Fase B, B-6 del plan `util_bbdd/.ai/sessions/2026-12-20-ola16-pendientes/`)
- fase: PLAN + AUDIT_PLAN + IMPLEMENT + AUDIT_CODE + VERSION (sin release propia: `[Unreleased]`)

## Solicitud recibida
1. «Sí, súbelo y sigue con B-6 y B-7 de la web» (2026-12-21).
2. «Sí, apruebo con tus recomendaciones e implementa B-6 y B-7».
3. «Sí, súbelo todo».

## Resumen de lo ejecutado por la IA
- Mediciones previas (`scripts/medir_gz.py`, `scripts/medir_parquet.py`): 1M de filas son 77 MB en `.csv`, 25 MB en
  `.csv.gz` y 38 MB en Parquet.
- PLAN + AUDIT_PLAN (`0d4134a`), D-1 a D-5 aprobados con la opción a.
- IMPLEMENT (`d29021c`). Hallazgo: el pie de Parquet no acota la memoria de un texto en diccionario; se añadió la
  pasada `_parquet_decoded_bytes` (`NOTAS.md`).
- Verificado:
  - backend: 1124 passed, más ruff, mypy y openapi;
  - frontend: 374 passed (con `--maxWorkers=4`, ver directrices), lint, tipos y build;
  - `zensical build --strict`;
  - puerta: 1M de filas desde `.csv.gz` en PostgreSQL y MariaDB del banco.

## Artefactos generados

| Artefacto | Ruta | Estado |
|---|---|---|
| PLAN + AUDIT_PLAN | `.ai/sessions/2026-12-21-w11-carga-gz-parquet/PLAN_AUDIT_PLAN.md` | aprobado |
| Notas y AUDIT_CODE | `.ai/sessions/2026-12-21-w11-carga-gz-parquet/NOTAS.md` | completado |
| Mediciones y puerta | `.ai/sessions/2026-12-21-w11-carga-gz-parquet/scripts/` | usados |
| Lectura de ficheros | `backend/app/domain/uploads/files.py` | completado |
| Pruebas | `backend/tests/unit/test_upload_formats.py`, `backend/tests/api/test_bulk.py`, `frontend/src/features/bulk/bulk.test.tsx` | completado |

## Directrices para Futuras IAs
- **[uploads]**: `backend/app/domain/uploads/files.py` es el único punto que abre los ficheros de la carga. Un formato
  nuevo se añade en `KINDS` (`Upload.kind` admite 8 caracteres), en `check_content` (contenido real y topes) y en la
  lectura (`_load`, `iter_frames`). Fuera de él solo hay dos ramas por tipo: `_frames` en `jobs/operations/bulk.py` y
  `BulkTab.tsx`.
- **[uploads/seguridad]**: en formatos con codificación (diccionario, RLE), el tamaño «sin comprimir» del fichero no es
  el tamaño leído. Mide lo que ocupan las columnas leídas, sin crearlas: `_parquet_decoded_bytes`.
- **[uploads/rendimiento]**: un `.csv.gz` cuesta unos 0,5 s más por pasada de 1M de filas (detección de codificación
  incluida). La vista previa hace 2 o 3 pasadas.
- **[frontend/pruebas]**: con la suite del backend en marcha, o con la máquina cargada, `npm test` da tiempos agotados
  de 5 s en ficheros que no se han tocado. Antes de buscar el fallo, repite con `npx vitest run --maxWorkers=4` o
  ejecuta el fichero solo.
- **[dependencias]**: `uv sync --frozen` quita los extras instalados a mano (`pyodbc`, `aioodbc`). Si se usan en
  local, usa `uv sync --frozen --extra odbc`.

## Veredicto final
Veredicto: GO (sin release propia; va en la release de la web que fije util_bbdd 9.3.0)
Pendientes:
- riesgo residual sin verificar (Parquet manipulado con tamaños de página falsos): candidato para `/security-review`.
