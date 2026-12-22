# Parquet manipulado en la carga bulk (tamaños de página falsos) — PLAN + AUDIT_PLAN

Sesión `2026-12-22-security-parquet-paginas` (web, `security_review`). Origen: pendiente 4 de
`util_bbdd/.ai/HANDOFF.md` § 3 y el riesgo residual de `2026-12-21-w11-carga-gz-parquet/NOTAS.md` § AUDIT_CODE. Esta
sesión se detiene tras AUDIT_PLAN; AUDIT_CODE (prueba de concepto y hallazgos) empieza al aprobarla.

## PLAN

### Superficie (código, 2026-12-22)

| Hecho | Dónde | Consecuencia |
|---|---|---|
| La validación de la subida corre **en el proceso de la API** (uvicorn), no en el worker: `create_upload` → `service.upload` → `check_content(...)` tras escribir el temporal | `backend/app/api/v1/uploads.py:65`, `backend/app/domain/uploads/service.py:106` | Un pico de memoria en la validación afecta a la API entera, no a un job. Es la superficie principal |
| `_check_parquet`: `PAR1` al principio y al final, pie con los límites de Thrift de pyarrow, sin columnas anidadas, suma de `total_byte_size` del pie ≤ `upload_max_uncompressed_mb` y `num_rows` ≤ `bulk_max_rows` | `files.py:147-179` | Todo eso lo declara el pie, que escribe el atacante: es un filtro rápido, no un límite |
| `_parquet_decoded_bytes` lee el fichero entero con `iter_batches(batch_size=CHUNK_ROWS)` y textos como diccionario, y **comprueba el tope después de cada bloque** | `files.py:182-205` | Lo que se descomprime para formar un bloque ya está en memoria antes de comprobar. La unidad mínima que descomprime pyarrow es la **página** (y el diccionario de cada columna de un grupo de filas) |
| La vista previa y la carga leen con `iter_batches` en el hijo del job (worker) | `files.py:328-455`; `jobs/` | Superficie secundaria: un pico ahí mata el job, salvo que agote la memoria del contenedor o de la VM |
| No hay límite de memoria en ningún sitio: ni `mem_limit`/`deploy.resources` en `docker-compose.yml`, ni `resource.setrlimit` en `backend/app` | grep | Un pico grande lo frena el OOM killer del núcleo, que puede matar uvicorn o el worker |
| Topes por defecto: `upload_max_mb` 50 (máx. 2048), `upload_max_uncompressed_mb` 300 (máx. 8192), `bulk_max_rows` 1M | `backend/app/core/config.py:105-108` | Un fichero de hasta 50 MB llega a la validación |
| `pyarrow` 26.0.1 | `backend/uv.lock:929` | Versión a revisar en la prueba de concepto |
| Los errores de lectura salen como `UploadContentError` con el tipo de excepción, sin contenido | `files.py:264-271` | Un `MemoryError` o `ArrowInvalid` ya se informa bien; un OOM kill, no (el proceso muere) |

### Hipótesis a verificar (PENDIENTE DE VERIFICAR: nada de esto se ha probado aún)

Cada página de Parquet lleva en su cabecera (Thrift) `compressed_page_size` y `uncompressed_page_size` (`int32`, hasta
~2 GiB). Para descomprimir, Arrow reserva un búfer del tamaño **declarado** y el códec escribe en él.

| # | Fichero manipulado | Qué podría pasar | Qué se mide |
|---|---|---|---|
| H-1 | **Bomba honesta**: una página de, p. ej., 1 GiB de ceros comprimida con ZSTD o GZIP (pocos KB o MB) y el pie con `total_byte_size` falso y pequeño | Pasa el filtro del pie y pyarrow descomprime la página entera (1 GiB) antes de que `_parquet_decoded_bytes` compare con el tope. Con varias columnas así, N × 1 GiB en un solo bloque | RSS máximo del proceso; si la API sobrevive |
| H-2 | **`uncompressed_page_size` falso** (2 GiB) en una página pequeña (SNAPPY, GZIP, ZSTD y sin compresión) | Arrow reserva 2 GiB por página antes de ver que el contenido no los llena. Con *overcommit* puede no tocar memoria real; sin él, `MemoryError`. Por columna y bloque | RSS y memoria virtual máximas; error que sale |
| H-3 | **Página de diccionario** con `num_values` o tamaño enorme, o índices fuera de rango | Reserva grande, o lectura fuera de límites (esto lo debe frenar Arrow con `ArrowInvalid`) | Error que sale; RSS |
| H-4 | **Totales del pie** (`total_uncompressed_size` de la columna, `total_byte_size` del grupo) que no cuadran con las páginas | Si Arrow no los contrasta, el filtro del pie no sirve contra H-1/H-2 | Si Arrow rechaza la incoherencia |
| H-5 | Lo mismo con `.csv.gz` y `.xlsx`, como control | Ya acotados: `GzipFile.read(n)` y el recuento del `.xlsx` (W-11) | Que siguen acotados |

### Pasos de la revisión (AUDIT_CODE)

| # | Qué | Dónde |
|---|---|---|
| 1 | **Generador de ficheros** H-1 a H-4: escribe Parquet válidos con pyarrow y reescribe las cabeceras de página con un codificador Thrift *compact* mínimo (solo `PageHeader`), en un script de la sesión. Los ficheros, en `build/` (fuera de git) | `.ai/sessions/2026-12-22-security-parquet-paginas/scripts/gen_parquet_malo.py` |
| 2 | **Medición** en el contenedor `backend-dev` (Linux, el de producción), con `--memory=1g` para que un pico sea visible sin tumbar la VM: `check_content` y `iter_frames` sobre cada fichero, con RSS máximo (`resource.getrusage`), error devuelto y si el proceso muere | `scripts/medir_parquet_malo.py`; log en `build/logs/sec_parquet_paginas.txt` |
| 3 | **Hallazgos** por severidad (`CRITICAL | HIGH | MEDIUM | LOW`) con `archivo:línea`. Criterio: lo que tumba la API con un fichero ≤ `upload_max_mb` y un usuario con rol de editor es al menos `HIGH` (denegación de servicio autenticada) | esta sesión |
| 4 | Según los hallazgos, plan del cambio `security:` con las mitigaciones aprobadas (abajo) | sesión nueva |

### Mitigaciones posibles

| # | Mitigación | Cubre | Coste |
|---|---|---|---|
| M-1 | **Validar la subida fuera de la API**: `check_content` en un subproceso con tope de memoria (`resource.setrlimit(RLIMIT_AS)`, p. ej. `upload_max_uncompressed_mb` × 2 + base) y tiempo. Si se pasa, el hijo recibe `MemoryError` o muere, y la API responde 422 (`uploads.parquet_uncompressed_too_large` o `uploads.unreadable`) | H-1 a H-4 y cualquier fallo futuro de un lector (también `.xlsx`, `.csv.gz`); no depende de entender Parquet | Un subproceso por subida: ~2,5 s con `spawn`, ~0,05 s con `forkserver` (pendiente 5, sesión `2026-12-22-isolated-forkserver`). `RLIMIT_AS` cuenta memoria virtual: hay que medir la base de pyarrow + pandas |
| M-2 | **Tope de memoria en los hijos de los jobs**: el mismo `setrlimit` al arrancar `run_job` para `bulk_preview` y `bulk_apply` | Superficie secundaria | Bajo; hay que fijar el tope por tipo de job (un volcado legítimo puede necesitar más) |
| M-3 | **Límites de memoria por contenedor** en `docker-compose.yml` (`mem_limit` para `web` y `worker`), documentados en `deployment.md` | Defensa en profundidad: el OOM mata el contenedor, que Docker reinicia, no otro proceso de la VM | Bajo; elegir valores por defecto que no rompan cargas legítimas de 1M de filas (W-11: medido) |
| M-4 | **Pre-escaneo de cabeceras de página** antes de leer: recorrer las columnas desde el pie (`data_page_offset`, `dictionary_page_offset`, `total_compressed_size`), decodificar cada `PageHeader` y rechazar si alguna `uncompressed_page_size` pasa de un tope o si la suma no cuadra con el pie | H-1, H-2, H-4 en la API, sin descomprimir nada | Medio-alto: un decodificador Thrift propio (pyarrow no expone las cabeceras de página en Python), con sus propios fallos; hay que mantenerlo |
| M-5 | **Restringir códecs** (solo `SNAPPY`, `ZSTD`, `GZIP` o sin compresión; rechazar `BROTLI`, `LZ4*`…) | Reduce superficie de código nativo | Bajo, pero no acota la memoria |
| M-6 | Aceptar el riesgo y documentarlo | — | Solo si la prueba de concepto demuestra que Arrow ya lo frena |

## AUDIT_PLAN

### Decisiones para el usuario

| # | Decisión | Opciones | Recomendación |
|---|---|---|---|
| D-1 | Alcance de la revisión | a) prueba de concepto medida (H-1 a H-5) antes de decidir mitigaciones; b) mitigar sin medir | **a)**: el riesgo está «sin verificar» desde W-11; medir dice si es `HIGH` o un falso positivo, y con qué mitigación basta |
| D-2 | Dónde se mide | a) contenedor `backend-dev` desechable con `--memory=1g`; b) la instancia local desplegada | **a)**: no toca el despliegue de 3.5.0 y reproduce Linux; el límite de memoria evita tumbar la VM (8 GB, con el banco ocupando 5,7) |
| D-3 | Mitigación principal si H-1 o H-2 se confirman | a) M-1 (validación en subproceso con tope de memoria); b) M-4 (pre-escaneo de páginas); c) las dos | **a)**: acota cualquier lector y cualquier fallo futuro sin escribir un parser de Thrift propio. M-4 solo si M-1 no basta (p. ej. *overcommit* que no frena H-2) |
| D-4 | Defensa en profundidad | a) M-2 + M-3; b) solo M-3; c) ninguna | **a)**: dos cambios pequeños que protegen también de fallos que no son de Parquet. Valores medidos con la puerta de 1M de filas de W-11 |
| D-5 | Coste de M-1 por subida | a) ligarlo al pendiente 5 (`forkserver` en `isolated.py`): M-1 reutiliza ese subproceso a ~0,05 s; b) M-1 con `spawn` (~2,5 s más por subida) | **a)**: hacer primero el pendiente 5, o en la misma ola; con `spawn`, una subida de un CSV pequeño pasaría de inmediata a 2,5 s |
| D-6 | M-5 (códecs) | a) no por ahora; b) sí | **a)**: no acota la memoria; se revisa si la prueba de concepto da un fallo específico de un códec |
| D-7 | Cambio y versión | a) `security(backend)` en `develop`, `[Unreleased]` § Security, con pruebas que usen los ficheros de H-1/H-2 generados en la prueba (pequeños, en `tests/fixtures/`); b) release de parche inmediata | **a)** si el hallazgo es `HIGH` o menor; **b)** si sale `CRITICAL` (p. ej. caída de la API sin autenticar, que no se espera: subir exige rol de editor) |

### Cumplimiento

| Regla | Estado |
|---|---|
| Solo lectura en esta fase; los ficheros manipulados no se suben al repositorio salvo como fixtures pequeños (D-7) | ✅ |
| Secretos: la prueba no usa conexiones ni credenciales | ✅ |
| La web no modifica util_bbdd; `files.py` sigue sin importar util_bbdd (ADR-006) | ✅ |
| Operaciones pesadas como jobs (regla 4): M-1 mantiene la validación síncrona de la subida pero en un subproceso acotado; si se prefiere un job, es otra decisión de producto | ⚠️ anotado |
| ADR-010 (carga bulk): la mitigación elegida se añade a su sección de seguridad | ✅ (en el cambio `security:`) |
| Logs de la medición en `build/logs/` | ✅ |

### Veredicto

**GO_CONDICIONAL**: listo para AUDIT_CODE (prueba de concepto H-1 a H-5) al aprobar D-1 y D-2. D-3 a D-7 se confirman
con los resultados de la medición. Sin medir, la gravedad provisional es **MEDIUM** (denegación de servicio de la API
por un usuario autenticado con rol de editor, con un fichero ≤ 50 MB).
