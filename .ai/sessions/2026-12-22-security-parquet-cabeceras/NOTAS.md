# Notas — IMPLEMENT y AUDIT_CODE

Aprobado: «Aprobado el plan de Parquet con las recomendaciones, sigue con IMPLEMENT» (D-1 a D-6 con la opción
recomendada; D-6: `[Unreleased]` § Security, sin versión propia).

## Cambios

| Fichero | Cambio |
|---|---|
| `backend/app/domain/uploads/parquet_pages.py` (nuevo) | Lector Thrift *compact* mínimo de `PageHeader` (campos 1 a 3; salta el resto, anidamiento ≤ 32) y `declared_uncompressed()`: recorre las páginas de cada fragmento de columna con el rango de Arrow (`ComputeColumnChunkRange`: diccionario si está antes; `num_values == 0` no lee nada) y suma `uncompressed_page_size`, parando al pasar el tope. Cabecera ilegible, truncada, > 16 MB o fuera de su fragmento, fragmento fuera del fichero o más de 1 000 000 de páginas → `PageHeaderError` |
| `backend/app/domain/uploads/files.py` | `_check_parquet`: entre el pie y `_parquet_decoded_bytes`, `declared_uncompressed()`; `PageHeaderError` → `uploads.parquet_unreadable`, suma > tope → `uploads.parquet_uncompressed_too_large` (mensajes existentes, sin i18n nueva). Docstrings |
| `backend/tests/unit/test_parquet_pages.py` (nuevo) | 34 pruebas: 16 combinaciones legítimas (compresión × diccionario × versión de página, varios grupos y páginas pequeñas) con suma ≤ pie y aceptadas; sin filas; parada al pasar el tope; tope de páginas; bomba (suma exacta y rechazo sin llamar a `_parquet_decoded_bytes`); H-6; 6 cabeceras mal formadas; cabecera válida; fragmentos fuera del fichero; página que se sale; cabecera de 20 KB (lectura que se amplía) |
| `backend/tests/fixtures/uploads/` | `h1_bomba_zstd_50mb.parquet` (1 968 bytes) y `h6_declara_menos.parquet` (1 966 bytes), de `scripts/gen_parquet_malo.py` de la revisión (D-5) |
| `backend/tests/api/test_bulk.py` | `test_upload_limits_size_and_uncompressed_size`: subir la bomba da 422 «descomprimido pasa de 1 MB» |
| `docker-compose.yml`, `.env.example` | `mem_limit` de `web` (`UBW_WEB_MEM_LIMIT`, 2g) y de `worker` (`UBW_WORKER_MEM_LIMIT`, 0 = sin tope) (D-4) |
| `docs/adr/ADR-010-carga-bulk.md` | Enmienda 2026-12-22: cabeceras de página, alternativa descartada (rlimit) y tope del contenedor |
| `docs/guides/deployment.md` | Variables que pasa el compose; tope de memoria de los contenedores en «Ficheros grandes en la carga» |
| `CHANGELOG.md` | `[Unreleased]` § Security |

Hallazgo de paso: un Parquet sin filas trae `data_page_offset=0` (y el diccionario en 4). La primera versión lo
rechazaba como fragmento fuera del fichero; la prueba de 0 filas lo detectó y se aplicó la regla de Arrow
(`num_values == 0`).

## Comprobaciones

| Comprobación | Resultado | Log |
|---|---|---|
| ruff format, ruff, mypy (146 ficheros), pruebas de Parquet y de la subida (53) | sin incidencias | — |
| Prueba de concepto de la revisión, `--memory=1g`, bomba de 600 MB | `check`: rechazada con +6 MB (antes: proceso muerto, −9); H-2 (las cuatro compresiones, también `none`, que antes se aceptaba), H-3 y H-4: `parquet_uncompressed_too_large` con +5 MB; H-6: `unreadable`, +8 MB | `build/logs/sec_parquet_cabeceras_poc.txt` |
| Ficheros legítimos (`_base_*`, `_legitimo_1m` de 50 MB y 10 grupos) | aceptados; suma de cabeceras = pie (84,0 MB); recorrido de 490 páginas: 6 ms en el disco del contenedor (primera lectura 4 KB), 125 ms en un volumen montado desde Windows; `check_content` entero 0,48 s | `build/logs/sec_parquet_cabeceras_rendimiento.txt` |
| `docker compose config` | `web` 2 GB; `worker` sin tope, o 4 GB con `UBW_WORKER_MEM_LIMIT=4g` | — |
| `zensical build --strict` | sin incidencias | `build/logs/parquet_zensical.txt` |
| Backend completo (Linux, `backend-dev`): ruff format, ruff, mypy, `export_openapi.py --check` y `pytest` | sin incidencias; 1164 passed, 114 skipped (18 min). La primera lectura de 4 KB y la prueba de la cabecera de 20 KB llegaron con la suite ya en marcha: se pasaron después con las de Parquet y la subida (53 passed) | `build/logs/parquet_backend_checks.txt` |

`iter_frames` con la bomba sigue muriendo con 1 GB: es la lectura del job, a la que solo llega un fichero que pasó
`check_content` en la subida (los ficheros del workspace solo vienen de ahí).

## AUDIT_CODE

- **Cobertura del tope**: Arrow lee cada fragmento dentro de `[col_start, col_start + total_compressed_size)` y
  descomprime cada página como mucho hasta su `uncompressed_page_size` (H-6). La suma recorre ese mismo rango, así
  que acota lo que se descomprime. Más estricto que Arrow en dos puntos, sin efecto en ficheros legítimos: suma
  páginas que Arrow no llegaría a leer (tras `num_values`) y rechaza una página que se sale del fragmento (Arrow lo
  tolera con el relleno de ficheros antiguos de parquet-mr).
- **Coste acotado**: ≤ 1 000 000 de cabeceras; cada una, ≤ 16 MB leídos y anidamiento ≤ 32. Una lista que declara un
  tamaño enorme se queda sin datos y es `PageHeaderError`, no un bucle largo (prueba `\x19\xf8…`).
- **Proceso**: sigue en el proceso de la API, sin subprocesos ni `setrlimit` (D-1).
- **Sin cambios de contrato**: mensajes y códigos existentes; OpenAPI sin cambios.
- **Pendiente fuera de alcance**: medir el pico de los jobs grandes para dar un `UBW_WORKER_MEM_LIMIT` por defecto
  (D-4).

## Veredicto

GO.
