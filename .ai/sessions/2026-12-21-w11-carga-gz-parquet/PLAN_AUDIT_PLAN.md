# B-6 (W-11): `.csv.gz` y Parquet en la carga bulk — PLAN + AUDIT_PLAN

Sesión `2026-12-21-w11-carga-gz-parquet` (web, `new_feature`). Origen: B-6 de
`util_bbdd/.ai/sessions/2026-12-20-ola16-pendientes/PLAN_AUDIT_PLAN.md` § 4.

## PLAN

### Hechos comprobados (2026-12-21)

- **Todo lo que lee el fichero está en un módulo**: `backend/app/domain/uploads/files.py` (`kind_for`, `check_content`,
  `describe`, `read_frame`, `iter_frames`). Fuera de él, solo dos ramas por tipo:
  - `jobs/operations/bulk.py::_frames` (`if kind == "csv"`: por bloques; si no, se lee una vez y se reutiliza);
  - `frontend/src/features/bulk/BulkTab.tsx` (`kind === 'xlsx'`: hoja en vez de separador y codificación).
- **`Upload.kind` es `String(8)`**: caben `csv.gz` (6) y `parquet` (7). No hace falta migración de Alembic.
- **Ya existe `upload_max_uncompressed_mb`** (300 MB por defecto, administrable, ADR-012), pero solo se aplica a
  `.xlsx` y plantillas.
- **`upload_max_mb` frente a `bulk_max_rows`**: los valores por defecto son 50 MB y 1 000 000 de filas. Medido con
  1M de filas de 8 columnas (`scripts/medir_gz.py`):

  | Formato | Tamaño | Una pasada por bloques de 50 000 filas |
  |---|---|---|
  | `.csv` | 76,6 MB: no cabe en 50 MB | 1,7–1,9 s |
  | `.csv.gz` (nivel 6) | 25,0 MB | 1,9–2,2 s (+0,1–0,5 s) |
  | Parquet (snappy, 10 grupos de filas) | 37,5 MB (68,1 MB sin comprimir) | 0,33–0,65 s |

  Descomprimir el `.gz` entero para contar bytes cuesta 0,3 s.
- **Parquet necesita `pyarrow`**, que la web no tiene. `pyarrow` 26.0.1 tiene wheels para Python 3.15 en Linux
  (manylinux_2_28) y Windows, dentro del corte `exclude-newer = 2026-12-10` de `backend/pyproject.toml`. Instalado
  ocupa unos 87 MB en Windows. Con pandas 3.1.2, `read_parquet` da `int64`, `float64` y `StringDtype` (sin
  `ArrowDtype`): los mismos tipos que llegan hoy desde un CSV.
- **La integración no convierte tipos**: pasa el `DataFrame` tal como lo infiere pandas a util_bbdd. Una columna
  Parquet con tipo (fecha, decimal, booleano) llega con su tipo, sin inferencia de texto.

### Diseño

`files.py` sigue siendo el único punto que abre ficheros. Se añaden dos tipos: `csv.gz` y `parquet`. Se guardan en
disco tal como llegan (comprimidos), y cada lectura descomprime por bloques.

**`.csv.gz`**:

- **Subida** (`check_content`):
  - empieza por `1f 8b`;
  - se descomprime entero por bloques de 1 MB, contando bytes. Si supera `upload_max_uncompressed_mb`, error. Es el
    tope que pide la condición de entrada; frena las bombas gzip sin escribir nada descomprimido;
  - sin bytes NUL en los primeros 64 KB descomprimidos, como un CSV;
  - un gzip corrupto o truncado da error.
- **Lectura**: las mismas funciones del CSV (`_decodes`, `_csv_format`, `_read_csv` con `compression="gzip"`) a través
  de un `_open_bytes(path, kind)`. Separador y codificación se detectan como en un `.csv`.

**Parquet**:

- **Subida** (`check_content`):
  - `PAR1` al principio y al final;
  - se abre solo el pie (`pyarrow.parquet.ParquetFile`) con los límites de Thrift de pyarrow;
  - la suma de `total_byte_size` de los grupos de filas no puede superar `upload_max_uncompressed_mb`;
  - las columnas anidadas (`struct`, `list`, `map`) se rechazan: no tienen equivalente en una tabla de destino;
  - sin macros ni contenido ejecutable que buscar.
- **Lectura**: por bloques, con `iter_batches(batch_size=CHUNK_ROWS)` → `to_pandas()`. `describe` da columnas y 5
  filas, sin hojas, separador ni codificación. `bulk_max_rows` se comprueba al leer, como hoy; además, en la subida,
  con `metadata.num_rows`, para avisar antes de lanzar nada (D-4).

**`upload_max_mb` frente a `bulk_max_rows`** (D-3): no se cambian los valores por defecto. La interfaz explica la
relación:

- junto al selector de fichero;
- en la ayuda de *Administración → Almacenamiento*;
- en una fila de `troubleshooting.md` para el 413: un CSV de 1 000 000 de filas suele pasar de 50 MB; súbelo como
  `.csv.gz` o Parquet.

`upload_max_uncompressed_mb` pasa a valer también para `.csv.gz` y Parquet. La clave y la API no cambian; solo los
textos.

### Cambios

| Área | Fichero | Cambio |
|---|---|---|
| Backend | `backend/app/domain/uploads/files.py` | `Kind` con `csv.gz` y `parquet`; `kind_for` reconoce `.csv.gz` (doble sufijo) y `.parquet`; `parse_kind`; `check_content` por tipo (arriba); `_open_bytes`; lectura Parquet por bloques; `describe` sin opciones de CSV para Parquet; errores de pyarrow como `UploadContentError` (solo el tipo, como hoy) |
| Backend | `backend/app/jobs/operations/bulk.py` | `_frames`: por bloques todo lo que no sea `xlsx` |
| Backend | `backend/app/api/v1/uploads.py` | Descripción del campo y del 415 |
| Backend | `backend/app/core/config.py`, `backend/app/domain/storage/settings.py`, `backend/app/api/v1/schemas_storage.py` | Descripciones de `upload_max_uncompressed_mb` (`.xlsx`, `.csv.gz` y Parquet) |
| Backend | `backend/app/i18n/catalog/runs.py` | Mensajes nuevos en español e inglés: gzip no válido, descomprimido demasiado grande, Parquet no válido, columnas anidadas, demasiadas filas en la subida |
| Dependencia | `backend/pyproject.toml`, `backend/uv.lock` | `pyarrow>=26.0.1`; override de mypy para `pyarrow.*` (sin stubs) |
| Contrato | `openapi/`, `frontend/src/api/schema.d.ts` | Regenerados (solo cambian descripciones) |
| Frontend | `frontend/src/features/bulk/UploadCard.tsx` | `accept=".csv,.csv.gz,.xlsx,.parquet"` |
| Frontend | `frontend/src/features/bulk/BulkTab.tsx` | Separador y codificación para `csv` y `csv.gz`; nada para Parquet |
| Frontend | `frontend/src/i18n/{es,en}/features.json` | Ayuda de la subida, límite descomprimido y relación filas/tamaño |
| Docs | `docs/guides/carga.md`, `docs/adr/ADR-010-carga-bulk.md` (enmienda), `docs/guides/troubleshooting.md`, `docs/security/ASVS_L2.md` (12.1.x), `CHANGELOG.md` (`[Unreleased]` → `### Added`) | Formatos, tope y relación de límites |

### Pruebas

- **Unitarias de `files.py`**:
  - `.csv.gz`: correcto; varios miembros; por encima del tope (bomba pequeña: 1 MB que descomprime a más del tope);
    NUL; corrupto; truncado; extensión `.csv.gz` sin gzip; separador y codificación detectados;
  - Parquet: correcto; `total_byte_size` por encima del tope; columna anidada; extensión sin `PAR1`; pie corrupto;
    `num_rows` por encima de `bulk_max_rows`; tipos (fecha, decimal, booleano, nulos);
  - `iter_frames` da bloques de `chunk_rows` en los dos; `describe` sin opciones CSV en Parquet.
- **API** (`tests/api`): subir `.csv.gz` y `.parquet` (201), contenido no válido (422), extensión desconocida (415),
  `/describe` de los dos.
- **Job** (SQLite): `bulk_preview` y `bulk_apply` desde `.csv.gz` y desde Parquet; mismo resultado que desde el `.csv`
  equivalente.
- **Frontend** (vitest): `accept` del selector; opciones de CSV visibles con `csv.gz` y ocultas con `parquet`.
- **Puerta de salida, 1M de filas desde `.csv.gz`**: script de sesión (`scripts/carga_1m.py`) que ejecuta
  `run_preview` y `run_apply` del backend contra PostgreSQL y MariaDB del banco, con el fichero de 25 MB medido arriba.
  Se comparan tiempo y filas con el `.csv` equivalente (`upload_max_mb` subido solo en la prueba). Las URLs vienen
  del entorno de la sesión, nunca del repositorio.

### Riesgos de regresión

- **CSV y Excel**: el camino del `.csv` pasa a abrir el fichero con `_open_bytes`. Las pruebas actuales de
  `test_bulk_chunks.py`, `test_bulk_units.py` y las de API lo cubren.
- **Imagen**: crece con `pyarrow` (unos 90 MB). La imagen se construye en el cierre de la versión, no en esta sesión.
- **Tipos de Parquet** que pandas no convierte bien (`decimal256`, `timestamp` fuera de rango, tipos de extensión):
  error de lectura legible (`uploads.unreadable` con el tipo de excepción), no un fallo del job.

## AUDIT_PLAN

### Decisiones para el usuario

| Id | Pregunta | Opciones | Recomendación |
|---|---|---|---|
| D-1 | Parquet | a) admitirlo con `pyarrow` (dependencia nueva, ~90 MB en la imagen); b) solo `.csv.gz` ahora y Parquet aparte | **a)**: es la mitad de W-11, `pyarrow` tiene wheels para 3.15 dentro del corte de la cadena de suministro y Parquet es el formato más rápido medido (0,3–0,6 s por pasada de 1M de filas) |
| D-2 | Dónde se descomprime | a) guardar comprimido y descomprimir en cada lectura; b) descomprimir una vez en la subida y guardar el `.csv` | **a)**: la cuota y el disco cuentan lo subido (25 MB, no 77); cada pasada cuesta 0,1–0,5 s más y el tope de la subida acota todas las lecturas (el fichero no cambia) |
| D-3 | `upload_max_mb` frente a `bulk_max_rows` | a) mantener los valores y explicar la relación (selector, administración, `troubleshooting.md`); b) subir `upload_max_mb` por defecto a 200 MB | **a)**: con `.csv.gz` o Parquet, 1M de filas caben en 50 MB. Subir el valor deja entrar ficheros sin comprimir más grandes sin necesidad |
| D-4 | Filas en la subida | a) en Parquet, rechazar en la subida si `num_rows` supera `bulk_max_rows` (está en el pie, no cuesta nada); b) solo al leer, como hoy | **a)**: avisa antes de lanzar una vista previa. En `.csv.gz` no se cuenta en la subida (habría que parsearlo): se queda al leer, como el `.csv` |
| D-5 | Release | a) en `develop`, sin versión propia; va en la release de la web que fije util_bbdd 9.3.0; b) web 3.5.0 en cuanto esté | **a)**: el criterio de la ola es «subir todo a una versión» |

### Cumplimiento

- **Permisos**: sin cambios (editor del proyecto; `upload_guard.py` igual).
- **util_bbdd**: sin cambios. La integración recibe un `DataFrame`, como hoy.
- **Seguridad**:
  - tope descomprimido medido en la subida, por bloques, sin escribir lo descomprimido;
  - pie de Parquet con los límites de Thrift de pyarrow;
  - errores sin contenido del fichero (solo el tipo de excepción);
  - `ASVS_L2.md` 12.1.x actualizado.
- **Contrato HTTP**: los valores de `kind` crecen (`csv.gz`, `parquet`); el esquema lo declara como texto, así que
  no hay ruptura.

### Verificaciones previstas

- Backend: ruff, ruff format, mypy y pytest completos.
- Frontend: lint, typecheck y vitest.
- `openapi` regenerado sin más diferencias que las descripciones.
- `zensical build --strict`.
- Puerta de salida: 1M de filas desde `.csv.gz` en PostgreSQL y MariaDB del banco.

### Veredicto

**GO_CONDICIONAL**: listo para IMPLEMENT cuando se aprueben D-1 a D-5.
