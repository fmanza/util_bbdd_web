# TRACEABILITY

## Session metadata
- id: 2026-12-22-worker-mem-limit
- fecha: 2026-12-22
- rama: `claude/nice-franklin-8ba68e` (worktree; avanzada a `develop` `aa64f83` tras el commit de Parquet)
- skill: medición → `new_feature` acotado
- fase: PLAN + AUDIT_PLAN → aprobación → medición + IMPLEMENT → AUDIT_CODE (pruebas y validación en contenedor)

## Prompt issued
Sesión lanzada desde otra sesión de Claude Code: decidir con medidas un valor por defecto de `UBW_WORKER_MEM_LIMIT`
(hoy `0`), con inventario de jobs, plan de medición reproducible y qué ve el usuario si se supera. Aprobación del
usuario: «Aprobar y medir»; relayada por la sesión madre: «Aprobado D-1 a D-8 con las recomendaciones».

## Context supplied
- `.ai/sessions/2026-12-22-security-parquet-paginas` (S-2, S-4) y `2026-12-22-security-parquet-cabeceras` (D-4).
- `.ai/sessions/2026-12-21-w12-forkserver/MEDICION.md` (base del worker), `2026-12-11-rendimiento-carga`,
  `2026-12-21-w11-carga-gz-parquet/scripts/carga_1m.py` (esquema de 1M filas).

## AI output summary
- PLAN + AUDIT_PLAN (`PLAN_AUDIT_PLAN.md`): inventario de los 11 jobs, 15 escenarios + concurrencia, V-1 a V-4,
  D-1 a D-8, GO_CONDICIONAL.
- Medición en el proyecto Compose `ubw_mem` (`MEDICION.md`): mayor job dentro de los topes por defecto = Excel al tope
  descomprimido, 1,2 GB; dos a la vez 2,3 GB; base 0,22 GB → **4g**.
- IMPLEMENT: `docker-compose.yml` (`mem_limit` y `memswap_limit` del worker `${UBW_WORKER_MEM_LIMIT:-4g}`),
  `.env.example`, `deployment.md` (fórmula, tabla de picos, texto del plan paralelo corregido), ADR-002, CHANGELOG
  (Security + Added). D-5: `out_of_memory` en `Worker.reap` con `oom_kill` de `memory.events`
  (`backend/app/jobs/worker.py`, `i18n/catalog/jobs.py`). D-6: `raise_oom_score()` en `run_job`
  (`backend/app/jobs/runner.py`).
- Pruebas: `tests/unit/test_worker_oom.py` (6) y `test_child_killed_by_the_oom_killer_is_out_of_memory` en
  `tests/api/test_runs.py`. Validación en contenedor: V-1 a V-4 y `oom_score_adj` (ver `MEDICION.md`).
- AUDIT_CODE: `ruff format --check` y `ruff check` limpios; `pytest` completo 1271 passed, 14 skipped y 1 fallo de
  esta sesión (`test_worker_queues_a_restore_when_a_dump_process_dies` crea el `Worker` con `__new__`), corregido y
  repetido (16 passed en sus ficheros); `export_openapi.py --check` sin cambios; `zensical build --strict` sin
  incidencias (`build/logs/worker_mem_pytest.txt`, `worker_mem_docs.txt`).
- Integración en `develop`: rebase sobre `520f5b8`, que trae el tope **por job** de `2026-12-22-ajustes-web`
  (`UBW_JOB_MEMORY_LIMIT_MB`, `job_memory_limit`, pico por job en el log) y la concurrencia administrable. Conflictos
  resueltos conservando los dos mecanismos (`reap` registra el pico y clasifica `out_of_memory`); CHANGELOG sin
  secciones duplicadas; fila de `out_of_memory` en `troubleshooting.md` y nota en ADR-018. Pruebas del worker 63
  passed; ruff y mypy limpios.
- Limpieza: `docker compose -p ubw_mem down -v` y schema `ubw_mem` borrado del PostgreSQL del banco.

## Artefactos generados

| Artefacto | Ruta | Estado |
|---|---|---|
| Solicitud | `.ai/sessions/2026-12-22-worker-mem-limit/00_REQUEST.md` | emitido |
| PLAN + AUDIT_PLAN | `.ai/sessions/2026-12-22-worker-mem-limit/PLAN_AUDIT_PLAN.md` | aprobado |
| Medición | `.ai/sessions/2026-12-22-worker-mem-limit/MEDICION.md`, `scripts/` | completado |
| IMPLEMENT | `docker-compose.yml`, `.env.example`, `backend/app/jobs/{worker,runner}.py`, `backend/app/i18n/catalog/jobs.py`, pruebas, `docs/` | completado (`60f7d56`) |

## Directrices para Futuras IAs
- **[docker/memoria]**: el tope del worker es del contenedor entero; base medida 0,22 GB (worker + forkserver con
  precarga). Fórmula: 0,25 GB + `UBW_WORKER_CONCURRENCY` × 1,25 × pico del job.
- **[carga/memoria]**: un Excel cuesta ~4,1 MB de memoria por MB descomprimido (calamine + `DataFrame`); el tope
  `upload_max_uncompressed_mb` acota así la memoria del job. CSV, `.csv.gz` y Parquet con 1M filas: 0,27–0,43 GB.
- **[carga/paralelo]**: con util_bbdd 9.x, INSERT en PostgreSQL da plan de 1 hilo; solo UPDATE/DELETE con plan de más
  de un hilo juntan el fichero (0,49 GB con 1M filas). `memory_warning` aún avisa también en INSERT (pendiente).
- **[jobs/OOM]**: `memory.events` (`oom_kill`) del cgroup v2 distingue un OOM de otra muerte por señal; el contador
  sube antes de que el worker vea el hijo muerto: lee el contador **después** de listar los muertos y atribúyelo
  dentro de una ventana (`OOM_CLAIM_WINDOW`).
- **[jobs/OOM]**: escribir `/proc/self/oom_score_adj` (subirlo) funciona con `cap_drop: ALL` y `read_only`; el OOM
  del cgroup elige entonces el job y no el worker (PID 1), que se llevaría todos los jobs como `interrupted`.
- **[medición]**: `memory.peak` incluye caché de página (hasta +1,1 GB al escribir en el volumen); decide con `anon`
  de `memory.stat` y `VmHWM`. `docker cp` deja los ficheros de root: SQLite no puede escribirlos como el usuario de la
  app. Dos cargas no pueden escribir a la vez en la misma conexión (`runs.write_in_progress`). `noop` admite ≤ 20
  pasos. Los logs del worker van a stderr.
- **[docker/compose]**: `mem_limit: 0` y `memswap_limit: 0` siguen significando «sin tope» (`HostConfig.Memory=0`).

## Veredicto final
Veredicto: GO — valor por defecto 4g medido y validado; D-5 y D-6 implementados y verificados en contenedor.
Pendientes al cierre:
- Commit `60f7d56` en `claude/nice-franklin-8ba68e` (rebasado sobre `develop` `520f5b8`); integrado en `develop` por avance rápido; sin push.
- `memory_warning` de la vista previa avisa también en INSERT paralelo, que va por bloques (fuera de alcance).
