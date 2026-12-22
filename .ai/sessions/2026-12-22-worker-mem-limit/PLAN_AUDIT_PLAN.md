# Tope de memoria del worker (`UBW_WORKER_MEM_LIMIT`) — PLAN + AUDIT_PLAN

Sesión `2026-12-22-worker-mem-limit` (web). Origen: S-2 de `2026-12-22-security-parquet-paginas` y D-4 de
`2026-12-22-security-parquet-cabeceras`, que dejó `worker` sin tope (`mem_limit: ${UBW_WORKER_MEM_LIMIT:-0}`) hasta
medir los jobs grandes. Esta sesión se detiene tras AUDIT_PLAN.

## PLAN

### Hechos verificados en el código (2026-12-22, `18a98d3` + cambios sin commit de `security-parquet-cabeceras`)

| Hecho | Dónde | Consecuencia |
|---|---|---|
| El tope de Compose es del **contenedor entero**: worker, servidor `forkserver`, un hijo por job (hasta `worker_concurrency`, 2 por defecto, máx. 32) y los nietos (`dot` de Graphviz, `graph_workers`, 2 por defecto) | `config.py:92,99`; `worker.py:294` | El valor depende de la concurrencia: base + C × pico por job |
| Base ya medida (W-12): worker ~166–185 MB RSS, servidor forkserver ~107–129 MB, PSS propio de cada hijo ~70 MB | `.ai/sessions/2026-12-21-w12-forkserver/MEDICION.md` | Base esperada ≈ 0,3–0,45 GB antes de los datos |
| `TMPDIR` va al volumen `workspace`, no al tmpfs `/tmp` | `docker/entrypoint.sh:12-17` | Los temporales grandes no cuentan como memoria (el tmpfs sí contaría) |
| Un hijo que muere sin cerrar su run (p. ej. `SIGKILL` del OOM) queda `failed` con `worker_crash`: «El proceso del job terminó de forma inesperada (código -9).» | `worker.py:194-208`; `i18n/catalog/jobs.py:15,175` | El usuario no sabe que fue la memoria ni qué hacer (D-5). `_stop_child` (cancelación/timeout) cierra el run él mismo, así que en `reap` un −9 es siempre externo |
| Si el núcleo matara al proceso principal (PID 1, `exec` del entrypoint, sin init) cae el contenedor: Docker lo reinicia (`unless-stopped`) y el worker nuevo cierra **todos** los jobs en curso como `interrupted` («El worker se detuvo…») | `worker.py:135-141`; `docker-compose.yml` | Peor que matar solo el job; D-6 lo evita |
| `error_code` es texto libre: `worker_crash` no está enumerado en `openapi/openapi.json` ni en el frontend; el mensaje sale del catálogo i18n del backend | grep | Un código nuevo no cambia el contrato HTTP |
| **Carga**: CSV, `.csv.gz` y Parquet se leen por bloques en cada pasada (2–3 pasadas) | `jobs/operations/bulk.py:99-118` | Pico bajo; medido en W-11/carga-1gb: +~125 MB con 2M filas en SQLite |
| **Excel** se lee entero con calamine y el `DataFrame` se reutiliza entre pasadas; lo acota `upload_max_uncompressed_mb` (300 MB por defecto, máx. 8192) | `bulk.py:107-117`; `files.py:363` | Candidato al mayor pico de la carga: medir a 1M de filas y al tope descomprimido |
| **Plan paralelo**: el INSERT va por bloques (un hilo y una transacción por bloque, util_bbdd ≥ 9.1.0); solo UPDATE/DELETE con plan de más de un hilo juntan el fichero (`pd.concat`; 1M filas de CSV de 143 MB → `DataFrame` de 327 MB) | `integrations/util_bbdd/bulk.py:723-760`; `2026-12-11-rendimiento-carga/PLAN.md:55` | El aviso `memory_warning` (`bulk.py:136-139`) y `deployment.md:233-235` aún dicen que todo plan paralelo junta el fichero: **desfasado para INSERT** (ver «Fuera de alcance») |
| **Volcado**: `chunk_size` hasta 100 000 filas, `max_parallel_tables` hasta 4, `max_chunk_mb` opcional (hasta 1024), `parallel_pk_ranges` | `domain/runs/operations.py:602-645` | Pico ≈ tablas en paralelo × lotes en vuelo × tamaño de lote; con LOB y sin `max_chunk_mb`, alto. Si el driver usa cursor de cliente (psycopg), PENDIENTE DE VERIFICAR si lee la tabla entera |
| **Documentación**: un job genera Word, Excel, HTML y Markdown a la vez, con diagramas de Graphviz (`graph_workers` procesos `dot`) | `jobs/operations/documentation.py:243-310` | python-docx y openpyxl mantienen el documento en memoria hasta guardar: crece con el número de tablas |
| **Grafo**, **comparación** y **plan de migración** trabajan sobre metadatos (snapshot por lotes, ADR-003) | `documentation.py:332`; `compare.py`; `migrate.py` | Pico esperado bajo; se miden por completitud con el esquema grande |

### Inventario de jobs y riesgo de memoria

| Operación (`IMPLEMENTATIONS`) | Qué escala | Riesgo | Escenario |
|---|---|---|---|
| `bulk_preview` / `bulk_apply`, CSV / `.csv.gz` / Parquet | lote (50 000 filas) | bajo | E-1, E-2, E-3 |
| `bulk_preview` / `bulk_apply`, Excel | fichero entero (≤ `upload_max_uncompressed_mb`) | **alto** | E-4, E-4b |
| `bulk_apply` INSERT con plan paralelo | hilos × lotes en vuelo | medio | E-5 |
| `bulk_apply` UPDATE/DELETE con plan paralelo > 1 hilo | fichero entero (≤ `bulk_max_rows`) | **alto** | E-6 |
| `dump_preview` / `dump_apply` / `dump_restore` | tablas en paralelo × lote; LOB | medio–alto | E-11, E-12 |
| `documentation` | nº de tablas × formatos; `dot` | medio–alto | E-7, E-8 |
| `relationship_graph` | nº de tablas; `dot` | medio | E-9 |
| `compare` | nº de objetos × reporters | bajo–medio | E-10 |
| `migrate_plan` / `migrate_apply` | nº de objetos (DDL) | bajo | E-10b |
| `noop` | — | nulo | base |

Topes de la carga que acotan los escenarios: `upload_max_mb` 50 (máx. 2048), `upload_max_uncompressed_mb` 300 (máx.
8192), `bulk_max_rows` 1 000 000 (máx. 50 000 000). **El valor por defecto se calcula con los topes por defecto**; quien
los suba tiene que subir también el del worker (se documenta, D-3).

### Plan de medición

**Entorno (D-1)**: proyecto Compose aparte `ubw_mem` (puerto 8090, volúmenes propios), imagen construida desde
`develop` con los cambios de `security-parquet-cabeceras` confirmados. No toca el despliegue local ni el banco más que
para leer/escribir en schemas propios. Docker Desktop: 25 GB, cgroup v2, 32 CPU (`docker info`, 2026-12-22).

Override `build/mem/compose.mem.yml` (git-ignored, `build/`):

```yaml
services:
  web:
    ports: !override ["127.0.0.1:8090:8080"]
    extra_hosts: ["host.docker.internal:host-gateway"]
  worker:
    mem_limit: 12g          # medición: alto para no interferir; en V-1/V-2 el valor candidato
    memswap_limit: 12g
    extra_hosts: ["host.docker.internal:host-gateway"]
    environment:
      UBW_WORKER_CONCURRENCY: ${MEM_CONCURRENCY:-1}
```

**Instrumentación** (scripts en `.ai/sessions/2026-12-22-worker-mem-limit/scripts/`, se escriben en la fase de
medición):

| Script | Qué hace |
|---|---|
| `gen_datos.py <dir>` | 1M de filas con el esquema de W-11 (`carga_1m.py`: 8 columnas, textos): `m1.csv`, `m1.csv.gz`, `m1.parquet` (SNAPPY), `m1.xlsx` (1M filas) y `tope.xlsx` (tantas filas como quepan en 300 MB descomprimidos) |
| `gen_esquema.py <fichero> <N>` | SQLite con N tablas (PK, UNIQUE, FK a la anterior y a una tabla raíz, índice secundario, 8–15 columnas), N/10 vistas y 10 filas por tabla; N = 500 y 2000. `v2` con un 10 % de cambios para la comparación |
| `gen_volcado.py <fichero>` | SQLite origen del volcado «mediano»: 20 tablas × 100 000 filas con FK + una tabla con `TEXT` de 10 KB × 50 000 filas (~500 MB) |
| `muestreo.py` (se ejecuta dentro del worker con `docker exec -i … python - < muestreo.py`) | Cada 0,2 s: `memory.current`, `memory.stat` (`anon`, `file`, `shmem`) del cgroup y, de cada `/proc/<pid>`, `comm`, `VmHWM` y `VmRSS`. JSON por línea a la salida estándar |
| `medir_worker_mem.py` | Conduce la API como `scripts/load_test.py` (httpx2): sesión con el admin de medición, proyecto, conexiones, subida, lanzamiento (vista previa → aplicación con confirmación) y espera. Por escenario: `docker compose -p ubw_mem restart worker` (cgroup nuevo ⇒ `memory.peak` a cero), espera a «Worker iniciado» y la precarga, arranca `muestreo.py`, lanza, espera y lee `memory.peak` y `memory.events` (`oom_kill`). Resultado en `build/logs/worker_mem_<escenario>.jsonl` y una fila en `build/logs/worker_mem_resumen.txt` |

Por escenario se anotan: **pico del cgroup** (`memory.peak`, incluye caché de página), **anon máximo** muestreado (lo
que el núcleo no puede liberar), **VmHWM del hijo del job** (y de cada `dot`), base tras el reinicio, duración y
estado/código del run. El valor se decide con el anon y el VmHWM; `memory.peak` es la cota superior (la caché se libera
bajo el tope, cosa que V-1 confirma).

**Escenarios** (concurrencia 1 salvo E-13; destino SQLite salvo indicación):

| Id | Escenario | Datos | Notas |
|---|---|---|---|
| E-0 | Worker inactivo tras arrancar | — | Base B |
| E-1 | Carga INSERT, CSV 1M filas, sin plan paralelo: vista previa + carga | `m1.csv` (77 MB) | Referencia de streaming |
| E-2 | Igual con `.csv.gz` | `m1.csv.gz` (25 MB) | |
| E-3 | Igual con Parquet | `m1.parquet` (38 MB) | |
| E-4 | Igual con Excel 1M filas | `m1.xlsx` | Exige `upload_max_mb` suficiente (override de `UBW_UPLOAD_MAX_MB` si pasa de 50) |
| E-4b | Excel al tope descomprimido (300 MB) | `tope.xlsx` | Peor caso de la carga con los topes por defecto |
| E-5 | INSERT con plan paralelo, CSV 1M → PostgreSQL del banco | `m1.csv` | Anotar los hilos del plan; si da 1, se dice y E-5 no cuenta |
| E-6 | UPDATE con plan paralelo, CSV 1M → PostgreSQL del banco (tabla de E-5) | `m1.csv` | El caso que junta el fichero; si el plan da 1 hilo a 1M filas, se anota que el camino no se alcanza con los topes por defecto |
| E-7 | Documentación, 500 tablas, los 4 formatos, diagramas | `esquema_500.db` | `graph_workers` = 2 |
| E-8 | Igual con 2000 tablas | `esquema_2000.db` | Pendiente: lineal o peor |
| E-9 | Grafo de relaciones de todas las tablas, 500 y 2000 | ídem | |
| E-10 | Comparación 500 vs 500 `v2`, todos los reporters | `esquema_500*.db` | |
| E-10b | Plan de migración del schema `zz_md_500` (PostgreSQL del banco) a MariaDB | banco | Solo si el schema existe o D-2 a) |
| E-11 | Volcado SQLite → SQLite, por defecto (`chunk_size` 5000, 1 tabla) | `volcado.db` | |
| E-12 | Volcado, configuración máxima: `chunk_size` 100 000, `max_parallel_tables` 4, sin `max_chunk_mb`; y la misma con la tabla de LOB → PostgreSQL del banco | `volcado.db` | Peor caso permitido por la UI |
| E-13 | Concurrencia 2 (`MEM_CONCURRENCY=2`): los dos escenarios de mayor anon a la vez | — | Comprueba que el pico del contenedor ≈ B + suma de deltas |

**Validación del valor candidato**:

| Id | Prueba | Se espera |
|---|---|---|
| V-1 | `mem_limit` = valor candidato (y `memswap_limit` según D-4), concurrencia 2: E-13 y el peor escenario | Terminan bien; tiempos parecidos a la medición (sin thrashing) |
| V-2 | `mem_limit` por debajo del peor escenario (≈ 70 % de B + su delta) | El núcleo mata **el hijo del job**, no el worker: run `failed`, `exitcode` −9, `oom_kill` +1 en `memory.events`, `RestartCount` del contenedor sin cambio, otro job concurrente (`noop` largo) termina bien. Con D-5/D-6 implementados: código `out_of_memory` |
| V-3 | Igual con E-7 (documentación) | Si la víctima es un `dot`, qué error sale (`graphviz_failed`) |
| V-4 | `mem_limit: 0` y `memswap_limit: 0` | Docker los acepta como «sin tope» (PENDIENTE DE VERIFICAR, condiciona D-4) |

Logs en `build/logs/worker_mem_*.txt|jsonl`; resultados y tabla final en `MEDICION.md` de la sesión. Duración
estimada: generación ~20 min, medición ~1,5 h. Se ejecuta en serie (el banco ocupa memoria de la misma VM).

**Comandos** (desde la raíz, con `.env` de medición `build/mem/.env`):

```bash
python scripts/generate_secrets.py                       # si no hay secrets/
docker compose -p ubw_mem -f docker-compose.yml -f build/mem/compose.mem.yml --env-file build/mem/.env up -d --build
printf '%s\n' "$UBW_MEM_ADMIN_PASSWORD" | docker compose -p ubw_mem exec -T web \
  python -m app.cli create-admin --username mem-admin --password-stdin
python .ai/sessions/2026-12-22-worker-mem-limit/scripts/gen_datos.py build/mem/datos
python .ai/sessions/2026-12-22-worker-mem-limit/scripts/gen_esquema.py build/mem/datos/esquema_500.db 500
docker cp build/mem/datos/. ubw_mem-web-1:/data/files/mem/
cd backend && uv run --frozen python ../.ai/sessions/2026-12-22-worker-mem-limit/scripts/medir_worker_mem.py \
  --base http://127.0.0.1:8090 --user mem-admin --scenarios all < ../build/mem/password.txt
docker compose -p ubw_mem down -v                        # al terminar
```

### Propuesta del valor (D-3)

Fórmula: **L = B + C × 1,25 × P**, con B la base (E-0), C la concurrencia y P el mayor delta (anon o VmHWM del hijo)
de los escenarios **dentro de los topes por defecto**; redondeo hacia arriba a 512 MB. Con C = 2 (por defecto):

| P medido | Valor por defecto |
|---|---|
| ≤ 1,4 GB | **4g** (candidato provisional) |
| 1,4–2,2 GB | 6g |
| > 2,2 GB | No se fija aún: se identifica el escenario (previsiblemente E-4b o E-6) y se decide si bajar su tope por defecto o mantener 0 |

Compose no admite aritmética: el valor por defecto es fijo y la fórmula se documenta para quien cambie la concurrencia o
los topes de la carga.

### Qué ve el usuario si se supera (D-5, D-6)

Hoy: run `failed`, `worker_crash`, «El proceso del job terminó de forma inesperada (código -9).». Propuesta:

- En `reap` (`worker.py:194`), si `exitcode == -SIGKILL` y el contador `oom_kill` de `/sys/fs/cgroup/memory.events`
  subió desde la lectura anterior, el run se cierra con `error_code="out_of_memory"` y un mensaje nuevo
  (`jobs.out_of_memory`, es/en): «El job superó la memoria disponible del worker y el sistema lo detuvo. Prueba con un
  fichero más pequeño, CSV en lugar de Excel o sin plan paralelo; un administrador puede subir
  `UBW_WORKER_MEM_LIMIT`.». Sin cgroup v2 o sin el fichero: `worker_crash`, como hoy. Log `warning` con `run_id`,
  `exitcode` y `memory.peak`.
- Al arrancar el hijo (`runner.run_job`), `oom_score_adj` = 500 (subirlo no requiere capacidades; `/proc` no se ve
  afectado por `read_only`; PENDIENTE DE VERIFICAR en V-2): el núcleo elige el job (y sus `dot`) antes que el worker o
  el forkserver.
- Si es un volcado, `_restore_after` ya encola la restauración de constraints: no cambia.

### Ficheros afectados en IMPLEMENT (tras aprobación y medición)

| Fichero | Cambio |
|---|---|
| `docker-compose.yml` | `mem_limit: ${UBW_WORKER_MEM_LIMIT:-<valor>}` y, según D-4, `memswap_limit`; comentario con la medición |
| `.env.example` | `UBW_WORKER_MEM_LIMIT=<valor>` y la fórmula en el comentario |
| `backend/app/jobs/worker.py`, `runner.py`, `i18n/catalog/jobs.py` | D-5 y D-6 |
| `backend/tests/unit/…` | `reap` con `memory.events` simulado (ruta inyectable): −9 + `oom_kill` sube → `out_of_memory`; −9 sin subida → `worker_crash`; sin fichero → `worker_crash`. `oom_score_adj` con ruta inyectable |
| `docs/guides/deployment.md` | «Ficheros grandes en la carga»: valor del worker, fórmula, qué pasa al superarlo, tabla resumida de picos medidos; corregir «plan paralelo se lee entero» (solo UPDATE/DELETE) |
| `docs/adr/ADR-002-ejecucion-de-jobs.md` | Código `out_of_memory` junto a `worker_crash` |
| `CHANGELOG.md` | `[Unreleased]` › Changed: tope del worker por defecto; › Added: código `out_of_memory` |

## AUDIT_PLAN

### Decisiones para el usuario

| Id | Decisión | Opciones | Recomendación |
|---|---|---|---|
| D-1 | Dónde medir | a) proyecto Compose aparte `ubw_mem` con la imagen de `develop`; b) el despliegue local 3.5.0; c) `backend-dev` llamando a la integración (como `carga_1m.py`) | **a)**: mide el worker real (forkserver, hijos, `dot`) y el cgroup del contenedor, que es lo que limita `mem_limit`; b) toca el despliegue; c) no ve ni el forkserver ni el cgroup |
| D-2 | Esquema grande | a) generador SQLite propio (500 y 2000 tablas) y el banco PostgreSQL solo para E-5, E-6, E-10b y E-12; b) solo SQLite; c) `bench_metadata.py setup` de util_bbdd (crea `zz_md_<N>` en el banco) para todo | **a)**: reproducible sin banco para lo que no lo necesita; el plan paralelo y el volcado con driver de red solo se ven con un motor real |
| D-3 | Criterio del valor | a) valor fijo = fórmula con C = 2 y los topes por defecto, documentando la fórmula; b) mantener 0 y solo documentar la fórmula; c) tope por job con `setrlimit` | **a)**: protege la máquina por defecto sin matar jobs legítimos; c) descartado por S-4 (OpenBLAS y pyarrow fallan con `RLIMIT_AS`) |
| D-4 | Swap | a) `memswap_limit` igual al tope (sin swap: falla rápido y con mensaje); b) lo de Docker (swap hasta 2× el tope si el host tiene swap) | **a)** si V-4 confirma que `0`/`0` sigue significando «sin tope»; si no, b) y documentarlo |
| D-5 | Mensaje al superar el tope | a) código `out_of_memory` (−9 + `oom_kill` del cgroup) con mensaje que dice qué hacer; b) `worker_crash` y documentar que −9 es memoria; c) solo cambiar el texto de `worker_crash` con −9 | **a)**: el usuario sabe la causa y qué cambiar; sin cambio de contrato; cae a `worker_crash` donde no hay cgroup v2 |
| D-6 | Víctima del OOM | a) `oom_score_adj` = 500 en cada hijo; b) nada | **a)**: una línea; evita que caiga el worker y con él todos los jobs en curso. Se mantiene solo si V-2 confirma que se puede escribir con `cap_drop: ALL` y `read_only` |
| D-7 | Base de IMPLEMENT | a) esperar a que `security-parquet-cabeceras` confirme su cambio en `develop` y partir de ahí; b) incluir aquí el `mem_limit` de los dos servicios | **a)**: un solo autor por fichero; esta sesión solo cambia el valor del worker y añade D-5/D-6 |
| D-8 | Versión | a) `[Unreleased]`, junto al Security de cabeceras; b) parche propio | **a)**: es la continuación de S-2 |

### Fuera de alcance (se anota, no se hace aquí)

- `memory_warning` (`jobs/operations/bulk.py:136-139`) avisa de memoria con cualquier plan paralelo de más de 200 MB,
  pero desde util_bbdd 9.1.0 el INSERT paralelo va por bloques. Si E-5 lo confirma, el aviso debería limitarse a
  UPDATE/DELETE (cambio de backend con su prueba). En esta sesión solo se corrige el texto de `deployment.md`.
- `UBW_WEB_MEM_LIMIT` (2g) no se revisa: es de la sesión de cabeceras y ya está medido.

### Riesgos

| Riesgo | Mitigación |
|---|---|
| `memory.peak` incluye caché de página (salidas al volumen `workspace`) y sobrestima | Se decide con anon y VmHWM; V-1 confirma bajo el tope real |
| Datos sintéticos poco representativos (textos cortos) | Esquema de W-11 (textos) y Excel al tope descomprimido, que acota por bytes y no por filas |
| Docker Desktop (kernel WSL2) frente a un servidor Linux | Mismo cgroup v2 y OOM por cgroup; la base de Python no cambia |
| Muestreo a 0,2 s se pierde un `dot` breve | El pico del cgroup lo recoge; VmHWM del hijo es monótono |
| La medición ocupa la VM compartida con el banco | En serie, tope de medición de 12 GB, `down -v` al terminar |

### Cumplimiento

| Regla | Estado |
|---|---|
| No se modifica util_bbdd (solo se lee; `bench_metadata.py` no se ejecuta con D-2 a)) | ✅ |
| Sin cambio de contrato HTTP (`error_code` libre, no enumerado) | ✅ |
| Secretos: contraseña del admin de medición por la entrada estándar; las URL del banco del entorno, nunca impresas | ✅ |
| Logs en `build/logs/`; datos generados en `build/mem/` (git-ignored) | ✅ |
| Pruebas deterministas: la suite no mide memoria; `reap` y `oom_score_adj` con rutas inyectables | ✅ |
| Documentación (despliegue, ADR-002, `.env.example`, CHANGELOG) en el mismo cambio | ✅ |
| Sin commits ni push salvo petición; sin `git add -A` | ✅ |

### Veredicto

**GO_CONDICIONAL**: el plan de medición está listo para ejecutar al aprobar D-1 a D-4 y D-7. El valor por defecto
sale de la medición con la regla de D-3; D-5 y D-6 se implementan si se aprueban y V-2 los confirma. IMPLEMENT parte de
`develop` con el cambio de `security-parquet-cabeceras` confirmado (D-7).
