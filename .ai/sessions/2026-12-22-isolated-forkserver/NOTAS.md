# Notas: `forkserver` en la ejecución aislada (`isolated.py`)

## Decisiones aplicadas (aprobadas el 2026-12-22 «con las recomendaciones»)

- **D-1 a)**: línea base medida antes de cambiar nada (abajo); la puerta del 50 % se cumple.
- **D-2 a)**: dentro de los jobs, *spawn*. No hace falta detectar el proceso: solo la API llama a
  `isolated.configure`; sin esa llamada, `run_isolated` usa *spawn*.
- **D-3 a)**: `UBW_ISOLATED_START_METHOD` (`forkserver` por defecto, o `spawn`).
- **D-4 a)**: `backend/app/core/processes.py` (`Processes`, `has_forkserver`, `process_context`, `start_forkserver`),
  usado por `jobs/worker.py` y por `isolated.py`.
- **D-5 a), corregida por la medición**: el plan suponía que `probe`, `metadata` y `sql` traían util_bbdd al importarse.
  No es así: la importan dentro de cada tarea. Con solo esos tres módulos la mejora era del 40–45 % (no pasaba la
  puerta). `ISOLATED_PRELOAD` añade `util_bbdd` (que no es un driver: sin drivers, como pedía D-5) y la mejora pasa al
  93 %. Precargarla no abre hilos ni crea el motor (prueba nueva).
- **D-6 a)**: hecho antes que el pendiente 4 (Parquet). Su mitigación M-1 puede usar este subproceso a ~0,02 s.
- **D-7 a)**: en `develop`, `[Unreleased]` § Changed.

## Verificaciones pendientes del plan

- **Argumentos y contraseña**: leído `popen_forkserver._launch` del CPython 3.15.3 de la imagen. El padre serializa el
  `Process` y lo escribe en el extremo `w` de una tubería cuyo otro extremo recibe el hijo. El servidor solo recibe
  descriptores por el socket de control. Cumple ADR-002.
- **R-2** (*forkserver* dentro de un job): evitado por diseño (D-2). No se ha medido qué haría.
- **R-3** (servidor muerto): **hallazgo**. Tras un `SIGKILL` al servidor, la primera llamada falla con
  `ConnectionResetError` sin capturar (en la API sería un 500), y la segunda lo vuelve a arrancar. Por eso
  `isolated._start` reintenta una vez si el método es `forkserver`. La prueba nueva mata el servidor y comprueba que la
  llamada siguiente funciona.

## Medición (`scripts/medir_isolated.py`, imagen `backend-dev` de `develop`, Python 3.15.3)

Tarea `probe.test_task` contra SQLite en memoria, desde `Process.start()` hasta recibir la respuesta.

Paso 0, línea base (11 llamadas por modo, dos rondas; `build/logs/isolated_medicion.txt`):

| Modo | Primero | Mediana (resto) |
|---|---|---|
| `spawn` (hoy) | 0,41 / 0,42 s | 0,347 / 0,379 s |
| `forkserver` + `probe`, `metadata` y `sql` | 0,45 / 0,42 s | 0,194 / 0,220 s |
| `forkserver` + los anteriores y `util_bbdd` | 0,48 / 0,54 s | 0,024 / 0,025 s |

En las tareas aisladas, `spawn` cuesta 0,35 s y no los 2,5 s de los jobs, porque no importa pandas ni las operaciones.

Puerta de salida, `run_isolated` real tras `isolated.configure` (200 llamadas; `build/logs/isolated_puerta_salida.txt`):

| Método | Mediana | p90 | Memoria del padre (llamada 1 → 200) | Servidor | Zombis |
|---|---|---|---|---|---|
| `spawn` | 0,353 s | 0,403 s | 19 → 19 MB | — | 0 |
| `forkserver` | 0,023 s | 0,028 s | 24 → 24 MB | 44 → 44 MB | 0 |

Mejora: −93 % (la puerta pedía −50 %). Sin fugas.

## Cambios

| Fichero | Cambio |
|---|---|
| `backend/app/core/processes.py` (nuevo) | Contexto común de `multiprocessing` (antes `job_context` en el worker) |
| `backend/app/jobs/worker.py` | `job_context` usa `process_context`; `Worker.start` llama a `start_forkserver`. Mismo comportamiento |
| `backend/app/core/config.py` | `isolated_start_method` (`UBW_ISOLATED_START_METHOD`) |
| `backend/app/integrations/util_bbdd/isolated.py` | `ISOLATED_PRELOAD`, `configure()`, `start_method()`, `_start()` con un reintento; `run_isolated` usa el contexto configurado (*spawn* si no) y `multiprocessing.Pipe` |
| `backend/app/main.py` | *lifespan* que llama a `isolated.configure(settings.isolated_start_method)` |
| `backend/tests/conftest.py` | `UBW_ISOLATED_START_METHOD=spawn` |
| `backend/tests/unit/test_isolated_start_method.py`, `_isolated_tasks.py` (nuevos) | *spawn* hasta `configure`; vuelta a *spawn* en Windows; precarga sin hilos ni motor; con *forkserver* (intérprete limpio): resultado, error público, timeout, hijo que muere y servidor reiniciado tras matarlo |
| `docker-compose.yml` | Pasa `UBW_WORKER_START_METHOD` y `UBW_ISOLATED_START_METHOD` a los contenedores. El bloque `environment` solo pasa las variables que enumera, así que sin esto la vuelta atrás con `spawn` documentada en W-12 no llegaba al worker (hallazgo de esta sesión) |
| `docs/adr/ADR-002-ejecucion-de-jobs.md`, `docs/architecture.md`, `CHANGELOG.md` | Tareas aisladas con *forkserver*, variable nueva y vuelta atrás |

## Comprobaciones

| Comprobación | Resultado | Log |
|---|---|---|
| Pruebas de arranque (`test_isolated_start_method.py` + `test_worker_start_method.py`), Linux, 3 pasadas | 7 passed, 2 skipped (las de Windows), en las 3 | — |
| `zensical build --strict` | sin incidencias | `build/logs/isolated_zensical.txt` |
| Backend completo, Linux (`backend-dev`): ruff, `ruff format --check`, mypy (145 ficheros), `export_openapi.py --check` y `pytest` | sin incidencias; 1131 passed, 114 skipped (17 min con el código montado) | `build/logs/isolated_backend_checks.txt` |
| `docker compose config` con `UBW_ISOLATED_START_METHOD=spawn` | la variable llega a `web` y `worker` | — |

## Directrices para futuras IAs

- **[backend/integrations]**: `probe`, `metadata` y `sql` importan util_bbdd dentro de cada tarea, no al cargarse.
  Precargar esos módulos sin `util_bbdd` no acelera las tareas.
- **[backend/core/processes]**: el servidor `forkserver` es único por proceso. Si muere, la primera conexión da
  `ConnectionResetError` y la segunda lo rearranca. Quien lance hijos con `forkserver` debe reintentar una vez.
- **[backend/tests]**: las pruebas que arrancan un `forkserver` con una precarga distinta de la de los jobs corren en
  un intérprete aparte, porque la precarga la fija quien arranca el servidor primero.
