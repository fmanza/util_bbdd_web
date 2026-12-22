# Notas: correcciones del AUDIT_CODE de `aa64f83` (Parquet) y `18a98d3` (forkserver)

## Decisiones aplicadas (aprobadas el 2026-12-22 «Aprobar recomendaciones»)

- **D-1 a)**: campos 1 a 3 de `PageHeader` como `i32` y una sola vez; si no, Parquet ilegible.
- **D-2 a)**: los `created_by` que activan el relleno PARQUET-816 se rechazan. **Condición del veredicto cumplida**:
  la regla se midió con pyarrow 26.0.1 sobre `h8` cambiando `created_by` (23 variantes). pyarrow rellena si la
  aplicación es `parquet-mr` (con espacios alrededor; sensible a mayúsculas) y la versión tras la primera palabra
  `version` es < 1.2.9 o ilegible (`parquet-mr`, `version abc`, `version 1.2`, `01.2.8`, `1.2.8.5`,
  `version abc version 1.3.0`). `pads_chunks` cubre todas; solo rechaza de más con cadenas raras (`Parquet-MR`,
  `1.2.9x`, `1.2.9.0`, `version1.2.8`, tabulador). **0 huecos.**
- **D-3 a)**: la subida valida el Parquet en un subproceso (`run_isolated`). **Ajuste del diseño**: el plan no
  precargaba el módulo de la tarea; medido, el hijo tardaba 0,24 s por subida porque importar
  `app.domain.uploads.files` (con FastAPI detrás, vía `app.core.errors`) cuesta 0,36 s. Ahora `isolated.configure`
  acepta `extra_preload` y `main.py` le pasa `PARQUET_CHECK_PRELOAD` (`pyarrow.parquet`, `pyarrow.compute`,
  `app.domain.uploads.files`). Así `integrations` sigue sin nombrar módulos de `domain`. Importarlos no abre hilos ni
  crea el motor (la prueba de la precarga los incluye).
- **D-4 a)**: el límite de filas usa `max(Σ filas de los grupos, num_rows del pie)`.
- **D-5 a)**: un tipo sin ancho conocido (que no sea texto, nulo ni *view*) es ilegible.
- **D-6 a)**: dos commits (`security(backend)` y `fix(backend)`).
- **D-7 a)**: `develop`, `[Unreleased]` § Security.

## Cambios

| Fichero | Cambio | Hallazgo |
|---|---|---|
| `backend/app/domain/uploads/parquet_pages.py` | Campos 1–3 `i32` únicos; `pads_chunks(created_by)` | S-5, S-7 |
| `backend/app/domain/uploads/files.py` | `_parquet_rows`, `_parquet_bits_per_row`, `_parquet_fixed_bytes`, `_is_text`; `_check_parquet` comprueba filas por grupo, `created_by` y ancho fijo **antes** de recorrer páginas o leer; `check_content(..., isolated=)`, `_check_parquet_isolated`, `check_parquet_task`, `PARQUET_CHECK_TIMEOUT` (120 s), `PARQUET_CHECK_PRELOAD` | S-6, S-7, S-8, S-11 |
| `backend/app/domain/uploads/service.py` | La subida llama a `check_content(..., isolated=True)` | S-8 |
| `backend/app/integrations/util_bbdd/isolated.py` | `configure(method, extra_preload=())`; `_start(send: object)`; reintento solo con `ConnectionError`/`EOFError` | S-8, F-1, F-2 |
| `backend/app/main.py` | `isolated.configure(..., PARQUET_CHECK_PRELOAD)` | S-8 |
| `backend/app/core/processes.py` | Docstring: la precarga del `forkserver` de la API la fija `isolated` | F-3 |
| `backend/tests/unit/test_parquet_pages.py` | 15 pruebas nuevas (campos repetidos o de otro tipo, `pads_chunks`, `h7`, `h8`, ancho fijo, filas por grupo, validación aislada y hijo muerto), todas las de rechazo con `_parquet_decoded_bytes` sustituido por uno que falla si se llama | S-5–S-9, S-11 |
| `backend/tests/unit/test_isolated_start_method.py` | La prueba de la precarga incluye `PARQUET_CHECK_PRELOAD` | S-8 |
| `backend/tests/fixtures/uploads/` | `h7_campo_repetido_i64.parquet` (1 971 B), `h8_relleno_parquet_mr.parquet` (434 B), `h9_num_rows_falso.parquet` (5 750 B) | S-9 |
| `docs/adr/ADR-010-carga-bulk.md` | Enmienda «lo que la suma de las cabeceras no cubría» | — |
| `CHANGELOG.md` | § Security: la primera entrada ya no dice que ningún legítimo cambia; entrada nueva con S-5/S-6/S-7/S-11 y el subproceso | S-10 |

## Comprobaciones

| Comprobación | Resultado | Log |
|---|---|---|
| Windows: ruff, `ruff format --check`, **mypy (152 ficheros, sin errores: F-1 cerrado)** | sin incidencias | — |
| Windows: `test_parquet_pages.py`, `test_upload_formats.py`, `test_isolated_start_method.py`, `test_architecture.py` | 82 passed, 1 skipped | — |
| Linux (`backend-dev`): `test_isolated_start_method.py`, `test_worker_start_method.py`, `test_parquet_pages.py` (incluye *forkserver* con la precarga de pyarrow y el reinicio tras `SIGKILL` con el reintento acotado) | 64 passed, 2 skipped (las de Windows) | `build/logs/correcciones_auditoria_linux_rapidas.txt` |
| Prueba de concepto, `--memory=1g` (abajo) | A y B rechazados antes de leer; hijo muerto → API viva | `build/logs/correcciones_auditoria_poc.txt` |
| Rendimiento (abajo) | — | `build/logs/correcciones_auditoria_rendimiento.txt` |
| `zensical build --strict` | sin incidencias | `build/logs/correcciones_auditoria_zensical.txt` |
| Backend completo en Linux (ruff, mypy, `export_openapi.py --check`, `pytest`) | ver «Suite completa» | `build/logs/correcciones_auditoria_backend_checks.txt` |

### Prueba de concepto (Linux, `--memory=1g`, pyarrow 26.0.1)

A: `h1` con una página ZSTD de 600 MB (19 575 B) y el campo 2 repetido como `i64`. B: 2 000 columnas `int64` a
cero, 50 000 filas (974 078 B, sin manipular). `+` = pico de RSS menos el de tras importar pyarrow.

| Caso | Antes (lectura sin tope previo) | Ahora, en el proceso | Ahora, aislado (`forkserver`) |
|---|---|---|---|
| A | **proceso muerto (−9)** | `parquet_unreadable`, +7 MB | `parquet_unreadable`, +3 MB |
| B | **proceso muerto (−9)** | `parquet_uncompressed_too_large`, +12 MB | `parquet_uncompressed_too_large`, +0 MB |
| Hijo que lee A entero sin topes (S-8) | — | — | el núcleo mata al hijo (`ProcessDied`); el padre sigue |

### Rendimiento (Linux, `forkserver` con `PARQUET_CHECK_PRELOAD`)

| Fichero | En el proceso | Aislado |
|---|---|---|
| Pequeño (1 000 filas) | 0,001 s | **0,025 s** (0,24 s sin precargar la tarea) |
| `_legitimo_1m` (50 MB, 8 columnas; estimación de ancho fijo 50 MB, por debajo de 300 MB) | 0,21 s | 0,58 s (+0,37 s). La primera llamada tras arrancar, 2,05 s: el servidor seguía precargando |

Servidor `forkserver` de la API: 113 MB de RSS (44 MB antes de añadir pyarrow y la tarea), dentro de los 2 GB del
contenedor `web`.

## Suite completa

Los cambios de esta sesión no tienen commit propio: la sesión `2026-12-22-ajustes-web` los incluyó en
`5c40a6e feat(backend): límites administrables, memoria por job y cierre de los hallazgos de Parquet`, junto con su
funcionalidad. No se pudo hacer D-6 (dos commits separados) sin reescribir ese commit, y no se reescribió.

| Ejecución | Resultado | Log |
|---|---|---|
| Árbol de trabajo (con cambios sin commit de otra sesión) | 6 fallos, ninguno de esta sesión salvo el de i18n (abajo) | `build/logs/correcciones_auditoria_backend_checks.txt` |
| `5c40a6e` limpio (`git archive`), backend completo en Linux | ruff, mypy y `export_openapi.py --check` sin incidencias; **5 failed**, 1 203 passed, 114 skipped | `build/logs/correcciones_auditoria_head_limpio.txt` |

- `test_i18n.py::test_user_facing_errors_carry_a_msg`: **de esta sesión**. `check_parquet_task` construía
  `PublicError` con argumentos posicionales y la prueba de ADR-015 tomaba el código por un texto para el usuario.
  Corregido por la otra sesión en `34b4b69` (argumentos con nombre). No se vio antes porque en Windows solo se pasaron
  las pruebas de la zona tocada y la suite completa estaba contaminada por cambios ajenos.
- `test_run_progress.py` (4): de `2026-12-22-ajustes-web` (el `_Process` falso de las pruebas no tiene `pid`, que usa
  la medición de memoria del worker).

## AUDIT_CODE

- Los hallazgos S-5, S-6, S-7, S-8 y S-11 del AUDIT_CODE de `aa64f83` quedan cerrados y medidos en Linux con
  `--memory=1g` (tabla de la prueba de concepto). S-9 (pruebas) y S-10 (CHANGELOG), cerrados. F-1, F-2 y F-3 de
  `18a98d3`, cerrados (mypy en Windows sin errores).
- Desviación del plan: la precarga de la tarea de Parquet (`extra_preload` desde `main.py`), medida y justificada en
  D-3.
- **Veredicto:** `APROBADO CON CONDICIONES`. Condición: la suite completa en verde con `34b4b69` y la corrección de
  `test_run_progress.py` de la otra sesión, antes de subir `develop`.
- **Condición cumplida** sobre `8244857` limpio (`git archive`): backend completo en Linux (ruff, mypy,
  `export_openapi.py --check`, 1 214 passed, 114 skipped; `build/logs/correcciones_auditoria_head_limpio.txt`) y
  frontend (format, lint, typecheck, 381 passed, build; `build/logs/correcciones_auditoria_frontend.txt`). Dos pruebas
  del frontend (`bulk.test.tsx`, `tableFilter.test.tsx`) fallaron por *timeout* con la suite del backend corriendo a la
  vez y pasaron sin carga (3 de 3 sueltas, y la suite entera). `develop` subido hasta `8244857`.

## Directrices para futuras IAs

- **[uploads/parquet]**: el lector Thrift de `parquet_pages.py` solo sirve si lee lo mismo que el Thrift C++ de
  pyarrow: campos de tamaño `i32` y únicos. Cualquier campo nuevo que se lea tiene que seguir la misma regla.
- **[uploads/parquet]**: pyarrow lee las filas de cada grupo, no el `num_rows` del pie; los límites de filas y de
  memoria se calculan con `Σ row_group(i).num_rows`.
- **[uploads/parquet]**: lo que ocupan leídas las columnas de ancho fijo se conoce antes de leer (filas × bits por
  fila); RLE y diccionario lo esconden en las páginas.
- **[backend/isolated]**: las tareas que la API lanza con `run_isolated` y viven fuera de `integrations/` se precargan
  con `configure(..., extra_preload)` desde `main.py`; sin precarga, un módulo que importa `app.core.errors` cuesta
  0,36 s por tarea.
- **[pruebas]**: con otra sesión editando el mismo árbol, la suite completa se pasa sobre `git archive HEAD` más los
  ficheros propios, no sobre el árbol de trabajo; y un error público (`PublicError`, `LocalizedError`) se construye
  con argumentos con nombre, o `test_i18n.py` lo toma por texto (ADR-015).
- **[pruebas/forkserver]**: un script con `forkserver` necesita `if __name__ == "__main__"`: el hijo importa el
  `__main__` del padre.
