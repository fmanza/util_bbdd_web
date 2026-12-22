# `forkserver` en la ejecución aislada (`isolated.py`) — PLAN + AUDIT_PLAN

Sesión `2026-12-22-isolated-forkserver` (web, `refactor`). Origen: pendiente 5 de `util_bbdd/.ai/HANDOFF.md` § 3 y
D-3 de `2026-12-21-w12-forkserver/PLAN_AUDIT_PLAN.md`. Esta sesión se detiene tras AUDIT_PLAN.

## PLAN

### Hechos comprobados (código, 2026-12-22)

| Hecho | Dónde | Consecuencia |
|---|---|---|
| `run_isolated` fija `multiprocessing.get_context("spawn")` y pasa `(send, target, kwargs)` al hijo; el hijo importa `módulo:función` y desactiva log y salida estándar | `backend/app/integrations/util_bbdd/isolated.py:93-145` (`:118`) | Cada llamada paga el arranque de un intérprete y las importaciones: unos 2,5 s en W-12 para los módulos de los jobs (`MEDICION.md`). Para `isolated` no está medido |
| Quién la llama **en la API**: prueba de conexión y preparación del motor (`probe.check_connection`, `engine_readiness`; `domain/connections/service.py:426`), explorador de metadatos (`metadata.list_schemas`, `read_snapshot`, `:150`; `domain/explorer/metadata.py`) y SQL del explorador (`sql.py:232`, `:249`; `domain/explorer/sql.py`) | `backend/app/integrations/util_bbdd/{probe,metadata,sql}.py` | Son las acciones interactivas de la web: el usuario espera los ~2,5 s en cada una |
| Quién la llama **en los jobs**: `jobs/context.py:114` (`probe.check_connection` antes de operar), dentro del hijo del job, que con W-12 sale del servidor `forkserver` del worker | `backend/app/jobs/context.py` | `run_isolated` corre en dos tipos de proceso; en el hijo de un job no hay un `forkserver` propio en marcha |
| La API es **un solo proceso** de uvicorn (`--factory`, sin `--workers`), con hilos del *threadpool* para las rutas síncronas | `docker/Dockerfile:115` | Un servidor `forkserver` para toda la API. El servidor es un intérprete nuevo (no un `fork` de uvicorn): no hereda hilos ni sockets de uvicorn, sí el entorno |
| Los secretos llegan como ficheros (`secrets:` de Compose), no como variables de entorno | `docker-compose.yml:36`, `:71` | El servidor hereda el entorno sin secretos, como en W-12 |
| Con `forkserver`, los argumentos del `Process` se serializan y los escribe el **padre** en una tubería hacia el hijo; el servidor solo hace `fork` y pasa descriptores | `multiprocessing/popen_forkserver.py` (CPython) — **PENDIENTE DE VERIFICAR** en 3.15.3 | La contraseña de `conn_params` seguiría sin pasar por el servidor ni por argv/entorno (ADR-002). Se comprueba en IMPLEMENT leyendo el CPython de la imagen |
| W-12 dejó un patrón reutilizable: `job_context(method)` (con vuelta a `spawn` en Windows), `JobProcesses` (`Protocol`) y `ensure_running()` al arrancar | `backend/app/jobs/worker.py:65-92`, `:129-132` | `integrations/` no debe importar `jobs/` (capas): el contexto común se mueve a un módulo neutro (D-4) |
| Las pruebas fijan `UBW_WORKER_START_METHOD=spawn` porque el servidor `forkserver` congela el entorno de la primera prueba | `backend/tests/conftest.py:37` | Lo mismo hará falta para `isolated` |
| No hay pruebas unitarias de `run_isolated` con un proceso real, solo de `classify` (`tests/unit/test_classify.py`) y de integración (`tests/integration/test_bench_explorer.py`) | `backend/tests/` | Hacen falta pruebas de timeout, muerte del hijo y error público con el método nuevo |

### Riesgos propios de la API (los que D-3 de W-12 dejó por analizar)

| # | Riesgo | Mitigación prevista |
|---|---|---|
| R-1 | **Estado heredado**: la precarga no debe abrir hilos, motores ni conexiones (el servidor hace `fork` de sí mismo) | `ISOLATED_PRELOAD` solo con `probe`, `metadata` y `sql` de `integrations/util_bbdd` (traen util_bbdd y SQLAlchemy); los drivers no (como D-1 de W-12: `oracledb` en modo *thick* inicializa el cliente). Prueba: tras precargar, un hilo y ningún motor |
| R-2 | **`forkserver` dentro del hijo de un job**: el estado del `forkserver` del worker no vale en el hijo; pedir `forkserver` ahí arrancaría un servidor nuevo por job (con su precarga de ~3 s) o fallaría — **PENDIENTE DE VERIFICAR** | `isolated` usa `forkserver` solo en el proceso de la API; en los jobs sigue con `spawn` (D-2) |
| R-3 | **Servidor caído** (OOM, `kill`): `multiprocessing` lo vuelve a arrancar en la siguiente llamada (`ensure_running`), con su precarga | Prueba en Linux: matar el servidor y comprobar que la siguiente llamada funciona |
| R-4 | **Timeout y muerte del hijo**: `process.kill()`, `is_alive()` y el centinela funcionan igual con `forkserver` | Pruebas de timeout y de hijo que muere (las de hoy no existen: se añaden) |
| R-5 | **Entorno congelado**: el servidor hereda el entorno de uvicorn al arrancar | En producción no cambia; en pruebas, `spawn` por variable (como W-12) |
| R-6 | **Fugas**: hijos zombis o memoria del servidor que crece | Puerta de salida: 200 llamadas seguidas, memoria de uvicorn y del servidor, 0 zombis (como W-12) |

### Pasos

| # | Qué | Dónde |
|---|---|---|
| 0 | **Condición de entrada: línea base** con la imagen de 3.5.0 en un contenedor desechable: latencia de `run_isolated` (tarea `noop` y `probe.test_task` contra SQLite) con `spawn` y con `forkserver` + precarga, primero y mediana de 5, y PSS del hijo. Si la mejora es < 50 %, se para | `scripts/medir_isolated.py`; log `build/logs/isolated_medicion.txt`; `MEDICION.md` |
| 1 | **Contexto común**: `process_context(method, preload)` y el `Protocol` en un módulo neutro, usado por el worker y por `isolated` | `backend/app/core/processes.py` (nuevo); `jobs/worker.py` lo importa (sin cambiar su comportamiento) |
| 2 | **Ajuste**: `isolated_start_method: Literal["forkserver", "spawn"] = "forkserver"` (`UBW_ISOLATED_START_METHOD`) o reutilizar `UBW_WORKER_START_METHOD` (D-3) | `backend/app/core/config.py`, `docs/guides/deployment.md` |
| 3 | **`run_isolated`** con el contexto de la API: `forkserver` + `ISOLATED_PRELOAD` en el proceso de uvicorn; `spawn` en los jobs y en Windows (D-2). La firma pública no cambia | `integrations/util_bbdd/isolated.py` |
| 4 | **Arranque**: `ensure_running()` en el arranque de la app (`create_app` no tiene hoy *lifespan*: se añade uno), para que la primera prueba de conexión no pague la precarga | `backend/app/main.py` |
| 5 | **Pruebas** (Linux, `skipif` en Windows): resultado, error público, timeout y hijo que muere con `forkserver`; precarga sin hilos ni motor; `spawn` dentro de un job; servidor reiniciado tras matarlo. `conftest.py` fija `spawn` para el resto | `backend/tests/unit/test_isolated_start_method.py` |
| 6 | **Documentación**: ADR-002 (también `isolated`), `deployment.md` (variable y vuelta atrás), CHANGELOG `[Unreleased]` | `docs/` |
| 7 | **Puerta de salida** con la imagen de la rama: latencia de la prueba de conexión desde la API (−50 % como mínimo) y fugas en 200 llamadas | `MEDICION.md` |
| 8 | Comprobaciones (comandos de desarrollo de SHARED: ruff, mypy, pytest, `export_openapi.py --check`) y commit `refactor(backend): forkserver con precarga en la ejecución aislada` | — |

### Riesgos de regresión

- Los de la tabla R-1 a R-6.
- **Contrato HTTP**: no cambia (mismos códigos y mensajes); `openapi.json` igual.
- **Vuelta atrás**: `UBW_ISOLATED_START_METHOD=spawn` sin imagen nueva.

## AUDIT_PLAN

### Decisiones para el usuario

| # | Decisión | Opciones | Recomendación |
|---|---|---|---|
| D-1 | Condición de entrada | a) medir la línea base (paso 0) y parar si la mejora es < 50 %; b) implementar sin medir | **a)**: como W-12; en W-12, `forkserver` sin precarga era peor que `spawn` |
| D-2 | Método dentro de los jobs | a) `spawn`, como hoy; b) `forkserver` también ahí | **a)**: el hijo del job no tiene servidor propio (R-2) y esa llamada ocurre una vez por job, frente a las interactivas de la API |
| D-3 | Variable de configuración | a) una propia, `UBW_ISOLATED_START_METHOD`; b) reutilizar `UBW_WORKER_START_METHOD` | **a)**: la API y el worker son contenedores distintos y se puede querer volver atrás en uno solo |
| D-4 | Dónde vive el contexto común | a) `backend/app/core/processes.py`, usado por `jobs/` e `integrations/`; b) duplicar 10 líneas en `isolated.py` | **a)**: un solo sitio para la vuelta a `spawn` en Windows y el `Protocol`; `core/` ya es la capa común |
| D-5 | Qué se precarga | a) `probe`, `metadata` y `sql` de `integrations/util_bbdd` (sin drivers); b) también los drivers | **a)**: como D-1 de W-12; un driver nativo cargado en el servidor es estado compartido por todos los hijos |
| D-6 | Relación con el pendiente 4 (Parquet) | a) hacer este primero: la mitigación M-1 de `2026-12-22-security-parquet-paginas` reutiliza el subproceso a ~0,05 s; b) independientes | **a)**: abarata validar cada subida en un subproceso acotado |
| D-7 | Versión | a) `develop`, `[Unreleased]`, sin versión propia; b) release propia | **a)**, como W-11 y W-12 |

### Cumplimiento

| Regla | Estado |
|---|---|
| ADR-002: argumentos por tubería, nunca por argv ni entorno; secretos solo en el hijo (verificación del paso 3 pendiente en 3.15.3) | ✅ con verificación |
| Capa anticorrupción: solo `integrations/util_bbdd/` importa util_bbdd; `core/processes.py` no la importa (los nombres de la precarga son texto) | ✅ |
| Sin cambio de contrato HTTP; `export_openapi.py --check` sin cambios | ✅ |
| Tipado estricto (`Protocol` en vez de `cast` a `BaseContext`) | ✅ |
| Pruebas deterministas; las de `forkserver` solo en Linux | ✅ |
| Logs de medición en `build/logs/` | ✅ |

### Veredicto

**GO_CONDICIONAL**: listo para IMPLEMENT al aprobar D-1 a D-7. Condición: la línea base del paso 0 muestra una mejora
≥ 50 % en la latencia de `run_isolated`; si no, se para y se informa.
