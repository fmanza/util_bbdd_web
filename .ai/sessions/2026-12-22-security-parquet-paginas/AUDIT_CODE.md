# AUDIT_CODE independiente — `aa64f83 security(backend): tope descomprimido de Parquet por las cabeceras de página`

Auditoría de solo lectura (2026-12-22), según `.github/prompts/audit_code.prompt.md` y, por ser un cambio de seguridad,
con los criterios de `.github/prompts/security_review.prompt.md`. Sin cambios en el código.

El plan que se implementó es el de la remediación, `.ai/sessions/2026-12-22-security-parquet-cabeceras/PLAN_AUDIT_PLAN.md`
(M-4, D-1 a D-6), que sustituye a la mitigación M-1/M-2 de esta sesión porque la medición la descartó (S-4). Este
informe va aquí porque es la sesión del hallazgo S-1.

## PLAN

- **Alcance**: `aa64f83` frente a los dos planes y sus `NOTAS.md`; si un Parquet manipulado puede saltarse el tope
  (cabeceras que mienten, diccionarios, compresiones) y si el proceso de la API sigue expuesto.
- **Archivos analizados**: `backend/app/domain/uploads/parquet_pages.py` (nuevo), `backend/app/domain/uploads/files.py`
  (`_check_parquet`, `_parquet_decoded_bytes`), `backend/tests/unit/test_parquet_pages.py`, `backend/tests/api/test_bulk.py`,
  `docker-compose.yml`, `.env.example`, `CHANGELOG.md`, `docs/adr/ADR-010-carga-bulk.md`.
- **Herramientas**: pyarrow 26.0.1 del `backend/.venv` local (Windows), el generador de la prueba de concepto de esta
  sesión (`scripts/gen_parquet_malo.py`, usado como librería sin modificarlo) y dos scripts de auditoría fuera del
  repositorio (`poc.py`, `poc_c.py`, copiados en la carpeta de notas compartidas de la sesión que encargó la auditoría,
  `audit-code-poc/`). Los ficheros generados no están en el repositorio.

## AUDIT_PLAN — hipótesis priorizadas

| # | Hipótesis | Por qué |
|---|---|---|
| A | El lector Thrift propio y el de Arrow (Thrift C++) leen distinto la misma cabecera | Un tope basado en un segundo *parser* solo vale si los dos leen lo mismo |
| B | Hay expansión que no pasa por el tamaño de página: RLE y diccionario en columnas que no son texto | `_parquet_decoded_bytes` solo lee como diccionario los textos y binarios, y compara **después** de cada bloque |
| C | Arrow lee bytes fuera del rango que recorre `declared_uncompressed` | Relleno PARQUET-816 de Arrow para ficheros de parquet-mr antiguos (`created_by`, que escribe el atacante) |
| D | Compresiones distintas | ¿Alguna esquiva la regla «descomprimir más de lo declarado da error» (H-6)? |
| E | El proceso de la API sigue expuesto | La validación sigue en uvicorn; el `mem_limit` solo cambia qué muere |

## AUDIT_CODE

### Plan frente a commit

✅ Implementa lo aprobado (M-4 en `parquet_pages.py`, llamada desde `_check_parquet`, `mem_limit` de `web` 2 GB y de
`worker` sin tope, fixtures H-1/H-6, ADR-010, `deployment.md`, `.env.example`, CHANGELOG § Security) y nada más.
Pendiente del plan sin cerrar: la prueba con un Parquet de otro escritor (DuckDB/Spark/Polars), que el plan marcaba
«PENDIENTE DE VERIFICAR» y `NOTAS.md` no menciona.

Pruebas locales: `test_parquet_pages.py` + `test_bulk.py` en verde (log `build/logs/audit_code_web_pruebas.txt`); ruff
sin incidencias. CI: run `50937843264` en verde (todos los jobs, también `e2e`).

### Pruebas de concepto de la auditoría (todas confirmadas)

`declarado` es lo que devuelve `declared_uncompressed`; `arrow` es `pq.read_table` sobre el mismo fichero; `pool` es
`pyarrow.default_memory_pool().max_memory()` tras `_check_parquet`.

| Caso | Fichero | Declarado | Lo que hace Arrow | `_check_parquet` |
|---|---|---|---|---|
| A: H-1 (página ZSTD de 50 MB de ceros, pie falso) con el **campo 2 repetido**: primero `i32` = 50 MB (el real), al final otra vez como `i64` = 10 | 1 971 B | **10 bytes** | lee la fila de 52 428 804 bytes: usa el `i32` y salta el `i64` | lo rechaza solo **después** de descomprimir, en `_parquet_decoded_bytes`; pool 157 MB con un tope de 10 MB |
| B: fichero **legítimo, sin manipular**: 1 000 columnas `int64` a cero, 50 000 filas, `use_dictionary=True`, ZSTD | 485 746 B | 47 000 bytes (pie: 256 000) | — | rechazado tras leer el primer bloque: **pool 541 MB** con el tope por defecto de 300 MB |
| C: dos páginas; la segunda (82 bytes: ZSTD de 1 MB) queda **fuera** de `total_compressed_size`, y `created_by = "parquet-mr version 1.2.8"` | ~400 B | **5 bytes** | lee las 2 filas (1 048 585 bytes): suma hasta 100 bytes de relleno tras el fragmento | no medido (mismo camino que A) |

### Hallazgos

| # | Gravedad | Estado | Hallazgo y escenario de explotación | Dónde | Remediación |
|---|---|---|---|---|---|
| S-5 | **HIGH** | Confirmado (A) | **El lector Thrift acepta tipos que Arrow ignora, y S-1 sigue abierto.** `_struct` guarda en `ints` cualquier campo entero (`i16`/`i32`/`i64`) y se queda con el último. El código Thrift C++ de Arrow solo asigna `uncompressed_page_size` si el campo llega como `i32`; si no, lo salta. Un usuario con rol de editor sube el fichero de S-1 (20 KB, página ZSTD de cientos de MB) con un campo 2 extra de tipo `i64` y valor pequeño al final de la cabecera: el tope nuevo ve unos bytes y lo deja pasar, y `_parquet_decoded_bytes` lo descomprime en el proceso de uvicorn antes de comparar. Con el mismo efecto que S-1 (600 MB → 1,9 GB, medido en la revisión), ahora contra el `mem_limit` de 2 GB del contenedor `web`: el núcleo lo mata, Docker lo reinicia y se puede repetir. Lo mismo vale para el campo 3 (`compressed_page_size`), que desalinea el recorrido de páginas respecto al de Arrow | `backend/app/domain/uploads/parquet_pages.py:131-132` (`_struct`: `kind in _INTS`), `:150-156` (`_read_page_header`) | Exigir que los campos 1, 2 y 3 lleguen como `i32` (compact tipo 5), una sola vez; cualquier otra cosa → `PageHeaderError`. Prueba con los dos casos (campo 2 y campo 3 duplicados con otro tipo) |
| S-6 | **HIGH** | Confirmado (B), escala extrapolada | **Expansión al decodificar columnas que no son texto, anterior a este commit pero no cubierta por él.** Las páginas de enteros con diccionario/RLE declaran muy poco (B: 47 KB) y se expanden a `filas × columnas × ancho` al leer. `_parquet_decoded_bytes` compara después de cada bloque de `CHUNK_ROWS` (50 000) filas, así que el pico es un bloque entero: con 1 000 columnas, 541 MB en un fichero de 485 KB; con unas 4 000 columnas (un fichero de ~2 MB, legítimo, escrito por pyarrow) pasaría de los 2 GB del contenedor `web` (extrapolación lineal, no medida). No necesita manipular nada | `backend/app/domain/uploads/files.py:194-217` (`_parquet_decoded_bytes`, `iter_batches(batch_size=CHUNK_ROWS)` en `:212`) | Antes de leer, calcular lo que ocuparán las columnas de ancho fijo y los índices de los diccionarios a partir del pie y del esquema (`Σ num_rows` de los grupos × `Σ` anchos) y rechazar si pasa del tope; y/o un máximo de columnas por fichero. Las filas que entrega Arrow son las del pie de cada grupo |
| S-7 | MEDIUM | Confirmado (C) | **Relleno PARQUET-816.** Si `created_by` dice parquet-mr < 1.2.9, Arrow amplía el rango de cada fragmento hasta 100 bytes; `declared_uncompressed` se para en `end` y no cuenta una página que empiece ahí. Cada fragmento puede esconder una página (≈1 MB con ZSTD en 82 bytes; más con códecs de mayor razón). El efecto por fragmento es acotado, pero se multiplica por grupos de filas y columnas | `parquet_pages.py:173-183` (`_chunk_range`), `:204` (`while pos < end`) | Rechazar (`parquet_unreadable`) los ficheros cuyo `metadata.created_by` active el relleno, o recorrer también el relleno con la misma regla que Arrow. Prueba con el caso C |
| S-8 | LOW | Confirmado | **El proceso de la API sigue expuesto.** La validación sigue en uvicorn (D-1 lo decidió así). El `mem_limit` (S-2) protege la máquina, pero no la API: cualquier vía que se salte el tope (S-5, S-6) tumba el contenedor `web` entero, con todos los usuarios, y el reinicio no impide repetirlo | `backend/app/domain/uploads/service.py:106`; `docker-compose.yml` (`mem_limit` de `web`) | Mientras S-5 y S-6 sigan abiertos, valorar de nuevo validar el Parquet fuera del proceso de uvicorn (subproceso `forkserver` de `isolated`, ya a ~0,02 s, sin `setrlimit`), además de corregir S-5/S-6 |
| S-9 | LOW | Confirmado | **Pruebas que faltan**: ninguna de las 34 de `test_parquet_pages.py` cubre campos duplicados o con otro tipo, `created_by` antiguo, ni expansión de columnas numéricas; tampoco un Parquet de otro escritor (pendiente del plan) | `backend/tests/unit/test_parquet_pages.py` | Añadir los casos A, B y C como fixtures pequeños (los tres ocupan menos de 500 KB; B se puede generar en la prueba) |
| S-10 | LOW | Confirmado | **El CHANGELOG da S-1 por corregido** («ahora, antes de descomprimir nada… se rechaza») y dice que «ningún Parquet legítimo cambia de resultado». Lo primero no es cierto mientras siga S-5 | `CHANGELOG.md:8-14` | Ajustar el texto al corregir S-5 |

**Compresiones distintas (D)**: no he encontrado una vía propia de un códec. La regla de H-6 («descomprimir más de lo
declarado da error») es de Arrow y vale para todos los códecs; el problema es que el lector propio no siempre lee la
misma cabecera que Arrow (S-5, S-7). No he probado BROTLI ni LZ4 (supuesto: se comportan como ZSTD respecto a H-6).

**Diccionarios**: los de texto y binario están cubiertos por `read_dictionary` + `take` de longitudes; los de columnas
de ancho fijo, no (S-6).

**Lo que está bien**: el recorrido respeta la regla de Arrow para el inicio del fragmento (`ComputeColumnChunkRange`,
incluido `num_values == 0`), es estricto con páginas que se salen del fragmento, acota la cabecera a 16 MB, el
anidamiento a 32 y el número de páginas a 1 000 000; los errores no llevan contenido del fichero; sin cambios de
contrato HTTP ni de i18n.

**Veredicto:** `RECHAZADO`. El objetivo del commit (cerrar S-1, HIGH) no se cumple: S-5 lo reabre con un fichero de
2 KB, y S-6 consigue el mismo efecto con un Parquet legítimo. No hay `CRITICAL` (hace falta una cuenta con rol de
editor), pero el commit ya está en `develop` y declara corregido un fallo que sigue abierto: S-5 y S-6 deben
corregirse y verificarse (con la prueba de concepto en el contenedor con `--memory`) antes de publicar una versión con
este cambio.

## VERSION

- Commits derivados sugeridos:
  - `security(backend): cabeceras de página de Parquet con tipos estrictos, como Thrift C++` (S-5, S-7, S-9, S-10).
  - `security(backend): tope de memoria de Parquet antes de leer columnas de ancho fijo` (S-6).
- Checklist de validación tras la remediación:
  - [ ] Casos A, B y C de esta auditoría rechazados **antes** de `_parquet_decoded_bytes` (sustituido en la prueba por
        uno que falle si se llama, como ya se hace con H-1).
  - [ ] Prueba de concepto en `backend-dev` con `--memory=1g`: A con una página de 600 MB y B con 4 000 columnas,
        rechazados con un pico pequeño y sin proceso muerto.
  - [ ] Ficheros legítimos (los 16 de `test_parquet_pages.py`, el de 1M de filas de W-11 y uno de otro escritor) siguen
        aceptados.
  - [ ] CHANGELOG § Security al día.
