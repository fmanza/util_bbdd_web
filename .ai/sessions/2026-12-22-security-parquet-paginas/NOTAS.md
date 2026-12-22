# Notas: Parquet manipulado en la carga bulk — AUDIT_CODE

## Decisiones aplicadas (aprobadas el 2026-12-22 «con las recomendaciones»)

- **D-1 a)**: prueba de concepto medida antes de mitigar.
- **D-2 a)**: contenedor `backend-dev` desechable (imagen de `develop`) con `--memory=1g --memory-swap=1g`; la
  instancia desplegada no se toca.
- **D-3 a) → no se sostiene; se aplica la salvedad «M-4 si M-1 no basta»**: el tope por `setrlimit` (M-1) no es fiable
  con esta pila (abajo). Se propone M-4 (lectura de las cabeceras de página) en la sesión de remediación, **pendiente de
  aprobación** porque cambia la mitigación aprobada.
- **D-4 a) → M-2 cae por el mismo motivo** (`setrlimit` en los hijos de los jobs). M-3 (`mem_limit` por contenedor)
  sigue en pie.
- **D-5 a)**: hecho (el pendiente 5, `forkserver` en `isolated.py`, va primero). Con M-4 ya no hace falta un
  subproceso por subida.
- **D-6 a)**: sin restricción de códecs. Ningún fallo depende del códec: H-2 falla igual con los cuatro.
- **D-7 a)**: el hallazgo es HIGH, no CRITICAL → `security(backend)` en `develop`, `[Unreleased]` § Security.

## Ficheros y medición

Scripts de la sesión: `gen_parquet_malo.py` (Thrift *compact* mínimo; reescribe cabeceras de página, cuerpos y pie, y
recalcula los desplazamientos), `medir_parquet_malo.py` (`check_content` e `iter_frames`, un subproceso por caso) y
`medir_rlimit.py` (M-1). Los ficheros manipulados están en `build/sec_parquet/` (fuera de git). Comprobado antes de
medir que son coherentes: H-1 se lee como N MB de ceros, aunque su pie declara 24 bytes.

`check` es la validación de la subida (proceso de la API) con un tope de 10 MB; `iter` es `iter_frames` (job). `+` es
la memoria máxima del subproceso menos la que tenía tras importar pandas y pyarrow (unos 130 MB).

| Caso | Fichero | `check` | `iter` |
|---|---|---|---|
| H-1, bomba ZSTD honesta (pie falso: 24 bytes), 50 MB | 2 KB | rechazado (`parquet_uncompressed_too_large`), **+160 MB** | +162 MB |
| H-1, 200 MB | 7 KB | rechazado, **+610 MB** | +612 MB |
| H-1, 600 MB | 20 KB | **proceso muerto por el núcleo (−9)** con 1 GB | muerto (−9) |
| H-1, 600 MB, sin límite de memoria | 20 KB | rechazado, pico **1,9 GB** | — |
| H-2, `uncompressed_page_size` = 2³¹−1, SNAPPY, GZIP y ZSTD | ~350 B | rechazado (`unreadable`), +11 MB | igual |
| H-2, lo mismo sin compresión | ~350 B | aceptado, +10 MB (Arrow usa el tamaño comprimido) | 1 fila |
| H-3, página de diccionario con 2³¹−1 bytes y valores | ~390 B | rechazado (`unreadable`), +11 MB | igual |
| H-4, pie con `total_byte_size` de 1 TB (control) | ~350 B | rechazado por el filtro del pie, +5 MB | — |
| H-5, `.csv.gz` de 600 MB (control) | 600 KB | rechazado (`gz_uncompressed_too_large`), +4 MB | `too_many_rows`, +12 MB |
| H-6, H-1 con la página declarando **menos** (1000 bytes) | 20 KB | rechazado (`unreadable`), pico 107 MB | — |

Logs: `build/logs/sec_parquet_paginas_50mb.txt`, `build/logs/sec_parquet_paginas.txt` (200 y 600 MB),
`build/logs/sec_parquet_h6.txt` y `build/logs/sec_parquet_rlimit.txt`.

**Lectura**:

- La hipótesis original (tamaños de página **falsos**, H-2/H-3) no es explotable en pyarrow 26.0.1: Arrow no reserva el
  tamaño declarado sin más; rechaza la página o, sin compresión, ignora el dato.
- Lo explotable es una página **honesta** muy comprimida con un **pie falso** (H-1). El filtro del pie no la ve, y
  `_parquet_decoded_bytes` compara con el tope **después** de descomprimir cada bloque. La memoria crece unas 3 veces
  lo descomprimido (búfer de la página, valores decodificados y copia).
- H-6 da la garantía para la mitigación: si una página declara menos de lo que descomprime, Arrow la rechaza sin
  gastar memoria. **El `uncompressed_page_size` de cada cabecera es un tope real** de lo que se descomprime.

## Hallazgos

| # | Severidad | Hallazgo | Dónde |
|---|---|---|---|
| S-1 | **HIGH** | Denegación de servicio de la API. Un usuario con rol de editor en un proyecto sube un Parquet de unos 20 KB (página ZSTD de cientos de MB de ceros, pie que declara 24 bytes). La validación de la subida lo descomprime en el proceso de uvicorn antes de comparar con el tope: 600 MB descomprimidos dan unos 1,9 GB. Sin límite de memoria en Compose, el OOM del núcleo mata uvicorn u otro proceso de la VM; con `restart: unless-stopped` vuelve, y se puede repetir. El límite real lo pone un valor de 2³¹−1 bytes por página, multiplicado por páginas y columnas | `backend/app/domain/uploads/files.py:147-179` (`_check_parquet`), `:182-205` (`_parquet_decoded_bytes`: compara tras cada bloque); llamado en `backend/app/domain/uploads/service.py:106` |
| S-2 | MEDIUM | Sin límite de memoria por contenedor (`web`, `worker`). Cualquier pico (S-1 u otro) puede afectar a toda la VM, no solo al contenedor | `docker-compose.yml` (sin `mem_limit`/`deploy.resources`) |
| S-3 | LOW | `iter_frames` (vista previa y carga en el job) tiene el mismo patrón, pero solo lee ficheros que pasaron la validación. Si se corrige S-1 en la validación, queda cubierto | `files.py:328-455` |
| S-4 | INFO | M-1 (`setrlimit`) no es viable: con `RLIMIT_AS`/`RLIMIT_DATA` de 768 MB a 1 GB, OpenBLAS (numpy) aborta al importar; con `RLIMIT_AS` de 2 GB, el Parquet **legítimo** de 1M de filas (pico de 435 MB sin tope) termina en *segfault* (−11) | `build/logs/sec_parquet_rlimit.txt` |

Sin CRITICAL: hace falta una cuenta con rol de editor en algún proyecto.

## Siguiente paso

Remediación de S-1 y S-2 en la sesión `2026-12-22-security-parquet-cabeceras` (PLAN + AUDIT_PLAN), pendiente de
aprobación porque sustituye M-1/M-2 por M-4.

## Directrices para futuras IAs

- **[uploads/parquet]**: en pyarrow 26, el `uncompressed_page_size` de cada cabecera de página es un tope real de lo que
  se descomprime (declarar menos da error; declarar más no reserva memoria). El pie (`total_byte_size`,
  `total_uncompressed_size`) no lo es: Arrow no lo contrasta con las páginas.
- **[backend/procesos]**: no uses `resource.setrlimit` como tope de memoria con numpy/pandas/pyarrow: OpenBLAS reserva
  memoria virtual al importarse y aborta, y pyarrow puede acabar en *segfault*.
- **[seguridad/poc]**: `.ai/sessions/2026-12-22-security-parquet-paginas/scripts/gen_parquet_malo.py` reescribe
  Parquet (cabeceras de página, cuerpos y pie) con desplazamientos coherentes; sirve para pruebas futuras de lectores.
