# ADR-002 — Ejecución de jobs

- **Estado**: Aceptado (implementado en la Fase 3, 0.4.0; cola opción **b**)
- **Fecha**: 2026-10-19

## Contexto

Documentar, comparar, migrar, volcar y cargar en bulk pueden tardar minutos y consumir mucha memoria. util_bbdd no
ofrece callbacks de progreso ni cancelación (GAPS G1) y `DatabaseDocumentation` guarda estado en un atributo de clase
(GAPS G2). No se quiere añadir Redis.

## Decisión

1. Las operaciones de util_bbdd se ejecutan como **jobs** en un proceso **worker** separado de la API (mismo
   contenedor, otro comando: `python -m app.jobs.worker`).
2. **Un subproceso hijo por job**: cancelar es terminar el subproceso; además aísla memoria y estado de clase entre
   ejecuciones de usuarios distintos.
3. **Cola**: tabla `runs` en `config.db` como fuente de verdad (estado, parámetros, progreso). Opciones a confirmar en
   Fase 3: (a) Huey con almacenamiento SQLite como despachador, o (b) cola propia con `UPDATE … RETURNING` atómico
   sobre `runs`. Criterio: menor número de piezas con reintentos y *timeouts* fiables.
4. **Progreso por fases** (preparando, conectando, ejecutando, generando informes, terminado) escrito en `runs` de forma
   agrupada; la API lo emite por SSE.
5. Concurrencia del worker configurable (`UBW_WORKER_CONCURRENCY`, por defecto 2).

## Consecuencias

- Coste de arranque de un proceso por job (aceptable frente a la duración de las operaciones).
- Sin porcentaje real de progreso hasta que util_bbdd resuelva G1.

## Notas de implementación (Fase 3)

- **Cola propia (opción b)**: `runs` es la cola. El worker reclama con un único
  `UPDATE runs SET status='running' … WHERE id = (SELECT … WHERE status='queued' ORDER BY created_at LIMIT 1)
  AND status='queued' RETURNING id` (SQLite ≥ 3.35; la imagen trae 3.40). Huey se descartó: dependencia nueva y una
  pieza más para el mismo resultado.
- **Subproceso por job** con `multiprocessing` *spawn*: el hijo solo recibe el `run_id`, lee la BD y descifra los
  secretos que necesite. Escribe `run.json`, `logs/run.log` (JSON) y `outputs/`, y cierra el run (`finalize_run`).
- **El padre** emite latidos (`workers`, `runs.heartbeat_at`), aplica cancelaciones (`cancel_requested` →
  `terminate`/`kill` → `cancelled`) y timeouts (por operación y por inactividad, [ADR-017](ADR-017-limites-de-tiempo-de-los-jobs.md) → `job_timeout`, `job_idle_timeout`) y el tope de memoria por job ([ADR-018](ADR-018-ajustes-administrables-y-memoria-por-job.md) → `job_memory_limit`), cierra como
  `worker_crash` al hijo que muere sin estado final y, al arrancar y cada minuto, como `interrupted` los runs huérfanos: en curso, sin proceso en este
  worker y sin latido (30 s al arrancar; 5 min después, porque otro worker vivo puede retrasar los suyos). Un
  `database is locked` no lo para: lo registra y lo reintenta en la vuelta siguiente. Con SIGTERM termina sus jobs (`interrupted`) y se da de baja.
- **Memoria** (sesión `2026-12-22-worker-mem-limit`): el contenedor `worker` tiene tope (`UBW_WORKER_MEM_LIMIT`,
  [Despliegue › Ficheros grandes en la carga](../guides/deployment.md#ficheros-grandes-en-la-carga)). Cada hijo sube su
  `oom_score_adj` a 500 al arrancar, para que al superarlo el núcleo mate el job (y sus `dot`) y no el worker ni el
  servidor forkserver, que se llevarían los demás jobs. Un hijo muerto por una señal con un `oom_kill` reciente en
  `memory.events` del cgroup se cierra como `out_of_memory`, con un mensaje que dice qué hacer; sin cgroup v2,
  `worker_crash`.
- **Progreso por fases** (`preparing → connecting → running → reporting → done`) escrito como mucho una vez por
  segundo; la API lo emite por SSE con `EventSourceResponse` nativo de FastAPI (sin dependencias), comprobando el acceso
  antes de abrir el stream y soltando ahí la conexión a `config.db` (cada lectura abre la suya).
- `docker compose up` arranca `web` y `worker` (ya no es un perfil); `/api/health` informa `worker: ok|stale|absent`.

## Enmienda (2026-10-26): progreso y cancelación cooperativa con util_bbdd 4.1.0

util_bbdd 4.1.0 publica `util_bbdd.progress` (GAPS G1): las operaciones aceptan `on_progress` y `cancel_token`, avisan
de su avance por unidad de trabajo y paran entre unidades con `OperationCancelledError`.

- **Puente** `app/integrations/util_bbdd/progress.py` (`RunProgress`): cada evento se publica con `ctx.progress`
  (mensaje «Word: 3 de 12 (clientes)» y porcentaje repartido entre las fases) y, como mucho cada 2 s, se lee
  `runs.cancel_requested` (`JobContext.cancel_requested`); si está pedido, cancela el token.
- **Parada cooperativa**: la operación termina la unidad en curso y lanza `OperationCancelledError`; el job la
  convierte en `JobError("cancelled")` y el runner cierra el run como `cancelled`.
- **El worker** deja a las operaciones cooperativas (`COOPERATIVE_OPERATIONS`: `documentation` y
  `relationship_graph`; el grafo de una sola tabla es una unidad y no para a mitad)
  `COOPERATIVE_CANCEL_GRACE` (60 s) antes de terminar el subproceso; si no paran a tiempo, `terminate`/`kill` como
  antes. El resto de operaciones no cambia. El subproceso por job se mantiene (aislamiento de memoria y estado).
- Las demás operaciones se suman al conectar util_bbdd su progreso (plan de huecos, olas 2-5). Con util_bbdd 4.2.0
  se suma `compare` (fases `metadata`, `tables`, `views` y `routines`); los informes, que se generan después, no se
  interrumpen.

## Enmienda (2026-10-26): migración DDL con util_bbdd 4.3.0

`migrate_apply` usa el mismo puente (`RunProgress`, fase `statements`), pero **no** entra en `COOPERATIVE_OPERATIONS`:
va en `CANCEL_BETWEEN_STEPS_ONLY`, donde el worker no termina el subproceso al cancelar (cortaría una sentencia DDL a
medias). Solo el timeout de las ejecuciones lo termina (ADR-008).

## Enmienda (2026-10-27): volcado de datos con util_bbdd 4.4.0

`dump_apply` usa el puente con su propio porcentaje (`DumpProgress`: tablas terminadas más la parte escrita de la tabla
en curso) y entra también en `CANCEL_BETWEEN_STEPS_ONLY`: al cancelar, util_bbdd para entre lotes y reactiva las
constraints antes de salir; terminar el subproceso a mitad de un lote las dejaría desactivadas. Solo el timeout lo
termina (ADR-009).

## Enmienda (2026-10-27): carga bulk con util_bbdd 4.5.0

`bulk_apply` usa el puente (`RunProgress`, fase `rows`) y entra también en `CANCEL_BETWEEN_STEPS_ONLY`: al cancelar,
util_bbdd para entre lotes y deshace la transacción en curso (ADR-010). Las tres escrituras en una BD destino
(`migrate_apply`, `dump_apply`, `bulk_apply`) se cancelan en curso solo entre pasos y el worker nunca las termina por
una cancelación; ninguna operación queda ya sin cancelar en curso.

## Enmienda (2026-12-21): `forkserver` con precarga

Sesión `2026-12-21-w12-forkserver` (W-12). Con *spawn*, cada job empezaba importando util_bbdd, pandas, SQLAlchemy y
las operaciones: unos 2,5 s antes de hacer nada (12 s con la caché de disco fría). Medido con la imagen 3.4.0:

| Arranque | Por job | Memoria propia del hijo (PSS) |
|---|---|---|
| *spawn* | 2,5-2,7 s | 160 MB |
| *forkserver* sin precarga | 3,0 s | 156 MB |
| *forkserver* con precarga | 0,05-0,08 s | 70 MB |

Con el worker real (imagen nueva, `noop` de un paso, de `started_at` a `finished_at`): mediana de 3,36 s con *spawn* (20
jobs) y 0,16 s con *forkserver* (200 jobs; p90 0,22 s). En los 200 jobs, la memoria del worker y del servidor
*forkserver* no creció y no quedó ningún proceso zombi.

- **El worker arranca los jobs con *forkserver*** y precarga `app.jobs.runner` y `app.jobs.operations`
  (`JOB_PRELOAD`). El servidor *forkserver* se arranca con el worker (`Worker.start`) e importa los módulos una vez, en
  segundo plano (unos 3 s; un job que llegue antes los espera). Después hace `fork` de sí mismo para cada job. El contrato no cambia: el hijo solo recibe el `run_id`, lee la BD, descifra
  los secretos y configura su log.
- **Regla**: importar los módulos precargados no abre conexiones, hilos ni ficheros. El motor de SQLAlchemy es
  perezoso (`get_engine`). Si un import lo rompiera, todos los jobs heredarían ese estado;
  `tests/unit/test_worker_start_method.py` lo comprueba.
- **Entorno**: el hijo ve el entorno y `sys.path` del worker al arrancar. En un contenedor no cambian; para cambiarlos,
  se reinicia el worker, como para cambiar de código. Las pruebas usan *spawn* (`tests/conftest.py`), porque cada una
  cambia su entorno.
- **Vuelta atrás**: `UBW_WORKER_START_METHOD=spawn`, sin imagen nueva. Donde no hay *forkserver* (Windows), *spawn*
  con un aviso en el log.
- **Tareas aisladas de la API** (`integrations/util_bbdd/isolated.py`: prueba de conexión, readiness, explorador de
  metadatos y SQL) también arrancan con *forkserver* desde el 2026-12-22. El servidor es el del proceso de uvicorn:
  lo arranca `isolated.configure` en el *lifespan* de la app y precarga `util_bbdd` y los módulos `probe`, `metadata` y
  `sql` (`ISOLATED_PRELOAD`), sin drivers. Una tarea contra SQLite pasa de 0,35 s a 0,023 s (mediana de 200; sin
  crecer la memoria ni dejar zombis). Los argumentos, con la contraseña, los escribe el padre en una tubería directa al
  hijo: el servidor no los ve (`popen_forkserver`, CPython 3.15.3). Dentro de un job no se llama a `configure` y se
  sigue con *spawn*: el hijo de un job no tiene servidor propio. Si el servidor muere (OOM, `kill`), la primera
  conexión falla y `run_isolated` reintenta una vez, lo que lo vuelve a arrancar. Vuelta atrás:
  `UBW_ISOLATED_START_METHOD=spawn`. `tests/unit/test_isolated_start_method.py` comprueba la precarga y el
  comportamiento con *forkserver*.
