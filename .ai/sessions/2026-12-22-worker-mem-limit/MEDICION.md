# Medición de la memoria del worker — 2026-12-22

Plan: `PLAN_AUDIT_PLAN.md` (aprobado: «Aprobado D-1 a D-8 con las recomendaciones»). Datos crudos:
`build/logs/worker_mem_resumen.txt` (una línea JSON por escenario) y `build/logs/worker_mem_<escenario>.jsonl`
(muestras cada 0,2 s y resumen por proceso).

## Entorno

- Proyecto Compose aparte `ubw_mem` (puerto 8095; el 8090 lo ocupa otra aplicación), imagen construida desde este
  worktree (`aa64f83` + los cambios de esta sesión, D-5 y D-6 incluidos). Docker Desktop, cgroup v2, 25 GB, 32 CPU.
- Override `build/mem/compose.mem.yml`: `mem_limit`/`memswap_limit` del worker 12g (salvo en V-1 a V-4),
  `UBW_WORKER_CONCURRENCY` 1 o 2, `UBW_UPLOAD_MAX_MB=200` (el Excel de 1M filas comprimido ocupa 66 MB),
  `UBW_UPLOAD_MAX_UNCOMPRESSED_MB=512` (solo para E-4, por encima del tope por defecto; el resto cabe en 300) y
  `UBW_USER_QUOTA_MB=0` (las salidas de la documentación llenaron la cuota de 1 GB y bloquearon las validaciones).
- Antes de cada escenario se reinicia el worker (cgroup nuevo) y se espera a la precarga del forkserver.
- Columnas: **anon** = máximo muestreado de `anon` en `memory.stat` (lo que el núcleo no puede liberar; con lo que se
  decide), **peak** = `memory.peak` (incluye caché de página de las salidas, que se libera bajo el tope), **job** =
  `VmHWM` del hijo de cada ejecución, **dot** = mayor `VmHWM` de Graphviz.

## Datos

| Fichero | Contenido | Tamaño |
|---|---|---|
| `m1.csv` / `m1.csv.gz` / `m1.parquet` | 1M filas, esquema de W-11 (8 columnas, textos) | 102 / 24 / 29 MB |
| `m1.xlsx` | 1M filas | 66 MB; **440 MB descomprimido**: no cabe en el tope por defecto (300 MB) |
| `tope.xlsx` | 661 363 filas (lo que cabe en el 97 % del tope) | 43 MB; 291 MB descomprimido |
| `esquema_500.db` / `_v2` / `esquema_2000.db` | 500 / 500 (10 % cambiado) / 2000 tablas con FK, índices y vistas | 6 / 6 / 25 MB |
| `volcado_origen.db` | 20 tablas × 100 000 filas + `lob` (50 000 × 10 KB) | 913 MB |

Generadores en `scripts/` (`gen_datos.py`, `gen_esquema.py`, `gen_volcado.py`); conductor `medir_worker_mem.py`,
muestreo `muestreo.py`.

## Resultados (concurrencia 1, sin tope)

Base del contenedor tras arrancar (E-0): **213–222 MB** de anon (worker 133 MB y forkserver 129 MB de RSS, con
páginas compartidas).

| Id | Escenario | Job (MB) | dot | anon | peak | Duración |
|---|---|---|---|---|---|---|
| E-1 | Carga CSV 1M → SQLite (vista previa + carga) | 265 / 260 | — | 379 | 487 | 11 s |
| E-2 | Carga `.csv.gz` 1M | 273 / 264 | — | 392 | 497 | 16 s |
| E-3 | Carga Parquet 1M | 434 / 420 | — | 548 | 681 | 12 s |
| **E-4b** | **Carga Excel al tope por defecto (291 MB descomprimido)** | **1202 / 1202** | — | **1310** | 1329 | 23 s |
| E-4 | Carga Excel 1M (440 MB descomprimido, tope subido) | 1737 / 1737 | — | 1815 | 1864 | 37 s |
| E-5 | INSERT 1M con «Paralelo» → PostgreSQL | 293 / 280 | — | 403 | 409 | 21 s |
| E-6 | UPDATE 1M con «Paralelo» (4 hilos, junta el fichero) → PostgreSQL | 488 / 280 | — | 599 | 606 | 18 s |
| E-7 | Documentación 500 tablas, 4 formatos + diagramas | 400 | 73 | 563 | 621 | 69 s |
| E-8 | Documentación 2000 tablas | 843 | 434 | 1002 | 1464 | 383 s |
| E-9 | Grafo de todas las tablas, 500 y 2000 | 149 / 125 | 13 | 313 | 352 | 25 s |
| E-10 | Comparación 500 vs 500 | 260 | — | 352 | 389 | 2 s |
| E-10b | Plan de migración `ubw_mem` (21 tablas, PostgreSQL) → MariaDB | 134 | — | 283 | 289 | 2 s |
| E-11 | Volcado SQLite → SQLite, por defecto | 321 / 207 | — | 441 | 1550 | 34 s |
| E-12 | Volcado, `chunk_size` 100 000 y 4 tablas en paralelo | 799 / 215 | — | 918 | 935 | 54 s |
| E-12b | Igual → PostgreSQL | 823 / 223 | — | 926 | 942 | 94 s |

Job: «vista previa / aplicación» donde hay dos ejecuciones. Primera pasada de E-1 a E-4, E-11 y E-12: la aplicación
falló porque `docker cp` dejó las BD SQLite de root (*readonly database*); se repitieron tras corregirlo (el `setup` lo
hace ya) y la tabla recoge la repetición. Las vistas previas dieron lo mismo en las dos pasadas.

Hallazgos:

- El **Excel** es el mayor pico: ~4,1 MB de memoria por MB descomprimido (1202 MB / 291 MB; 1737 / 440). El tope
  descomprimido (`upload_max_uncompressed_mb`) acota de hecho la memoria del job.
- E-5: para INSERT en PostgreSQL el plan da **1 hilo** (util_bbdd: «no gana en paralelo») y la carga va por bloques.
  E-6 (UPDATE, 4 hilos) junta el fichero: 488 MB con 1M filas, menos que un Excel.
- E-8: la documentación de 2000 tablas tiene el job en 843 MB y un `dot` de 434 MB, pero no a la vez en su máximo:
  anon total 1002 MB (≈ 790 MB sobre la base).
- `peak` supera a `anon` en hasta 1,1 GB (E-11) por la caché de página de lo que se escribe: no cuenta para el OOM.

## Concurrencia 2 (sin tope)

| Id | Escenario | Jobs (MB) | anon | Resultado |
|---|---|---|---|---|
| C-tope2 | Dos vistas previas de Excel al tope a la vez | 1187 + 1179 | **2316** | bien |
| C-xlsx2 | Excel 1M (440 MB, tope subido) + Excel al tope | 1735 + 1200 | 2447 | bien |
| C-doc2 | Documentación 2000 + 500 tablas | 843 + 397 (dot 434) | 1107 | bien |

Dos **cargas** no pueden escribir a la vez en la misma conexión destino (`runs.write_in_progress`, 409): la
concurrencia se midió con dos vistas previas, que leen el Excel entero igual que la carga (E-4b: mismo pico).
El contenedor suma: 0,22 GB + 2 × 1,05 GB ≈ 2,32 GB.

## Valor (regla de D-3)

B = 0,22 GB; P = 1,2 GB (job de E-4b, VmHWM; 1,1 GB sobre la base en anon); C = 2.
L = B + C × 1,25 × P = 0,22 + 2 × 1,5 = **3,22 GB** → P ≤ 1,4 GB ⇒ **4g** (margen de ~1,7 GB sobre los 2,3 GB
medidos con dos Excel al tope).

## Validación

| Id | Prueba | Resultado |
|---|---|---|
| V-1 | `mem_limit`/`memswap_limit` 4g, concurrencia 2: C-tope2 y C-xlsx2 | Bien: anon 2343 y 2481 MB; 12 y 15 s, igual que sin tope; `oom_kill` 0 |
| V-2 | 1g, concurrencia 2: Excel al tope + `noop` de 40 s a la vez | Excel **`out_of_memory`** con el mensaje nuevo; `noop` **termina bien**; `oom_kill` 1; `RestartCount` 0 → 0 |
| V-3 | 1g, concurrencia 1: documentación 2000 tablas | **`out_of_memory`** a los 312 s; muere el job (VmHWM 800 MB), no un `dot` ni el worker; reinicios 0 → 0 |
| V-4 | `UBW_WORKER_MEM_LIMIT=0` (y el mismo valor en `memswap_limit`) | `HostConfig.Memory=0`, `MemorySwap=0`: sin tope, como antes |
| D-6 | `oom_score_adj` en el contenedor real (`cap_drop: ALL`, `read_only`) | Hijo del job 500; worker (PID 1), forkserver y `resource_tracker` 0 (`build/logs/worker_mem_oom_score_adj.txt`) |

Con D-5 el usuario ve: «El job superó la memoria del worker y el sistema lo detuvo. Prueba con menos datos (un fichero
más pequeño, CSV en lugar de Excel, menos tablas o formatos) o pide a un administrador que suba el tope de memoria del
worker (UBW_WORKER_MEM_LIMIT).»
