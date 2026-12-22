# Remediación de S-1 y S-2: Parquet con páginas muy comprimidas — PLAN + AUDIT_PLAN

Sesión `2026-12-22-security-parquet-cabeceras` (web, `security(backend)`). Origen: hallazgos S-1 (HIGH) y S-2 (MEDIUM)
de `2026-12-22-security-parquet-paginas/NOTAS.md`. Esta sesión se detiene tras AUDIT_PLAN.

## PLAN

### Hechos medidos (2026-12-22, pyarrow 26.0.1, imagen `backend-dev`)

| Hecho | Consecuencia |
|---|---|
| S-1: un Parquet de 20 KB (página ZSTD de 600 MB de ceros, pie que declara 24 bytes) hace que la validación de la subida llegue a 1,9 GB antes de rechazarlo. Con un límite de 1 GB, el núcleo mata el proceso | La validación tiene que acotar la memoria **antes** de descomprimir |
| H-6: si una página declara menos `uncompressed_page_size` del que descomprime, Arrow la rechaza sin pico de memoria | El tamaño declarado en cada cabecera es un tope real: sumarlo antes de leer acota lo que se descomprime |
| H-2/H-3: declarar **más** no hace que Arrow reserve ese tamaño | La suma declarada es conservadora: un fichero que miente hacia arriba se rechaza por la suma, sin coste |
| pyarrow da, por columna y grupo de filas, `dictionary_page_offset`, `data_page_offset` y `total_compressed_size`, pero no las cabeceras de página | Hace falta leer la cabecera de cada página (`PageHeader`, Thrift *compact*): solo los campos 1–3 (tipo, tamaño descomprimido y comprimido), saltando el resto |
| S-4: `setrlimit` como tope (M-1, M-2) rompe numpy/pyarrow (OpenBLAS aborta; *segfault* con un fichero legítimo y 2 GB) | Se descartan M-1 y M-2 |
| Un Parquet legítimo de 1M de filas (8 columnas, SNAPPY, 10 grupos) llega a 435 MB en la validación actual | Referencia para el límite del contenedor `web` (S-2) |
| La validación de 1M de filas tarda 0,5–0,8 s (W-11) | Puerta de rendimiento: la lectura de cabeceras no debe añadir más de 0,2 s |

### Diseño (M-4)

En `_check_parquet`, tras el pie, las columnas anidadas, `total_byte_size` y `num_rows`, y **antes** de
`_parquet_decoded_bytes`:

1. Para cada grupo de filas y columna: inicio = `dictionary_page_offset` si hay diccionario, si no `data_page_offset`;
   fin = inicio + `total_compressed_size`. Los dos, dentro del fichero; si no, `uploads.parquet_unreadable`.
2. Se recorren las páginas desde el inicio. Se lee cada cabecera con un lector Thrift *compact* mínimo (solo
   enteros, binarios, listas y estructuras anidadas, para saltar campos). La cabecera tiene un máximo de 16 MB (el
   de Arrow por defecto); con más, o si está truncada, mal formada o la página se sale del fragmento,
   `uploads.parquet_unreadable`.
3. Se suma el `uncompressed_page_size` de todas las páginas del fichero. En cuanto pasa de `max_uncompressed`,
   `uploads.parquet_uncompressed_too_large` (el mismo error que hoy). No se descomprime nada.
4. Tope de páginas (D-3) para que un fichero con millones de páginas diminutas no cueste CPU.

`_parquet_decoded_bytes` se queda: sigue cubriendo la expansión de diccionarios (W-11), que no se ve en las páginas.

### Cambios

| Fichero | Cambio |
|---|---|
| `backend/app/domain/uploads/parquet_pages.py` (nuevo) | Lector Thrift *compact* mínimo de `PageHeader` y `declared_uncompressed(path, metadata, limit, max_pages) -> int`, que para en cuanto pasa de `limit`. Sin dependencias nuevas |
| `backend/app/domain/uploads/files.py` | `_check_parquet` llama a `declared_uncompressed` antes de `_parquet_decoded_bytes`; docstrings |
| `docker-compose.yml` | S-2 (D-4): `mem_limit` en `web` y `worker` con variables `UBW_WEB_MEM_LIMIT` y `UBW_WORKER_MEM_LIMIT` |
| `backend/tests/fixtures/uploads/` (nuevo) | Ficheros pequeños de la prueba de concepto: `h1_bomba_zstd_50mb.parquet` (2 KB) y `h6_declara_menos.parquet` (D-5) |
| `backend/tests/unit/test_parquet_pages.py` (nuevo) | Ficheros legítimos (SNAPPY, ZSTD, GZIP y sin compresión; con y sin diccionario; con nulos; páginas v1 y v2; varios grupos de filas): la suma declarada coincide con `total_uncompressed_size` del pie y se aceptan. Cabecera truncada o basura, página que se sale del fragmento, desplazamientos fuera del fichero y demasiadas páginas: `parquet_unreadable`. H-1: `parquet_uncompressed_too_large` **sin** llegar a `_parquet_decoded_bytes` (sustituido por uno que falla si se llama) |
| `backend/tests/api/test_bulk.py` | Subir H-1 da 422 `parquet_uncompressed_too_large` |
| `docs/adr/ADR-010-carga-bulk.md`, `docs/guides/deployment.md`, `docs/architecture.md`, `CHANGELOG.md` | Sección de seguridad (páginas), variables de memoria, `[Unreleased]` § Security |

### Comprobaciones

- Comandos de desarrollo del backend (ruff, mypy, `pytest`, `export_openapi.py --check` sin cambios) y
  `zensical build --strict`.
- Prueba de concepto de nuevo (`medir_parquet_malo.py` con la bomba de 600 MB y `--memory=1g`): H-1 rechazado con
  `+` < 20 MB y sin proceso muerto. El resto de casos, igual que en la revisión.
- Rendimiento: validación del Parquet legítimo de 1M de filas, antes y después (≤ +0,2 s).
- Carga legítima de 1M de filas en el banco con el script de W-11 (`2026-12-21-w11-carga-gz-parquet/scripts/carga_1m.py`),
  para confirmar que nada legítimo se rechaza.

### Riesgos de regresión

- **Rechazar un Parquet legítimo** por un caso del lector no previsto (cabeceras v2, CRC, estadísticas grandes, índices
  de página): lo cubren las pruebas con ficheros de pyarrow en todas sus variantes. Ante una cabecera que no entiende,
  el lector da `parquet_unreadable`, no la acepta.
- **Ficheros de otros escritores** (Spark, DuckDB, Polars) con páginas de índice (`INDEX_PAGE`) o desplazamientos
  distintos: se acepta cualquier tipo de página y se suma su tamaño; se prueba al menos con un fichero de DuckDB si
  está disponible en la imagen (si no, PENDIENTE DE VERIFICAR).
- **`mem_limit` demasiado bajo**: un job legítimo grande muere por memoria. D-4 lo resuelve con valores medidos y
  variables.

## AUDIT_PLAN

### Decisiones para el usuario

| # | Decisión | Opciones | Recomendación |
|---|---|---|---|
| D-1 | Mitigación de S-1 (sustituye a D-3 a) de la revisión, que resultó inviable) | a) M-4: sumar el `uncompressed_page_size` de las cabeceras antes de descomprimir; b) M-1 con `OPENBLAS_NUM_THREADS=1` y otro tope, que habría que volver a medir; c) mover la validación de Parquet a un job | **a)**: acota la memoria sin descomprimir nada, en el mismo proceso y sin depender del sistema operativo. H-6 demuestra que el tope declarado se cumple. b) depende de detalles de numpy y pyarrow que ya fallaron; c) cambia la experiencia de la subida |
| D-2 | Dónde vive el lector Thrift | a) módulo propio `uploads/parquet_pages.py` (~80 líneas, con pruebas propias); b) dentro de `files.py` | **a)**: aislado y probado por separado; `files.py` sigue siendo el único que abre ficheros de la subida |
| D-3 | Tope de páginas por fichero | a) 1 000 000 de páginas (un fichero de 50 MB no puede tener muchas más) con `parquet_unreadable`; b) sin tope | **a)**: evita minutos de CPU en Python con un fichero de páginas diminutas; un fichero legítimo de 1M de filas tiene del orden de cientos |
| D-4 | S-2, límites de memoria en Compose | a) `UBW_WEB_MEM_LIMIT` con 2 GB por defecto (validación legítima medida: 435 MB) y `UBW_WORKER_MEM_LIMIT` sin límite por defecto, documentado, hasta medir los jobs grandes; b) los dos con valor por defecto ya; c) solo documentarlo | **a)**: protege la VM del caso medido sin arriesgar jobs legítimos cuyo pico no se ha medido (volcado, documentación) |
| D-5 | Ficheros de la prueba de concepto en el repositorio | a) dos fixtures pequeños (2 KB y 20 KB) en `backend/tests/fixtures/uploads/`; b) generarlos en la prueba con el código de la revisión | **a)**: las pruebas no dependen de un reescritor de Parquet; el generador queda en la sesión de la revisión |
| D-6 | Versión | a) `develop`, `[Unreleased]` § Security, sin versión propia; b) release de parche 3.5.1 | **a)** si no hay más usuarios que la instancia local; **b)** si la web está expuesta a usuarios con rol de editor que no son de confianza |

### Cumplimiento

| Regla | Estado |
|---|---|
| Sin cambio de contrato HTTP: mismos códigos y mensajes (`parquet_uncompressed_too_large`, `parquet_unreadable`) | ✅ |
| La web no modifica util_bbdd; `files.py` y el lector nuevo no importan util_bbdd | ✅ |
| Errores sin contenido del fichero (solo la clave del mensaje) | ✅ |
| Tipado estricto, sin dependencias nuevas | ✅ |
| Pruebas deterministas: sin medir memoria en la suite (se comprueba que no se descomprime) | ✅ |
| Documentación: ADR-010, despliegue y CHANGELOG en el mismo cambio | ✅ |

### Veredicto

**GO_CONDICIONAL**: listo para IMPLEMENT al aprobar D-1 a D-6. Sustituye la mitigación aprobada (M-1/M-2) por M-4
porque la medición la descarta (S-4).
