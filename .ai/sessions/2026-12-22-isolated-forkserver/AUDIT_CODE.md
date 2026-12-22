# AUDIT_CODE independiente — `18a98d3 refactor(backend): forkserver con precarga en la ejecución aislada`

Auditoría de solo lectura (2026-12-22), según `.github/prompts/audit_code.prompt.md`. Sin cambios en el código.

## PLAN

- **Alcance**: el commit `18a98d3` frente a `PLAN_AUDIT_PLAN.md` (D-1 a D-7) y `NOTAS.md` de esta sesión.
- **Archivos analizados**: `backend/app/core/processes.py` (nuevo), `backend/app/integrations/util_bbdd/isolated.py`,
  `backend/app/jobs/worker.py`, `backend/app/main.py`, `backend/app/core/config.py`, `backend/tests/conftest.py`,
  `backend/tests/unit/test_isolated_start_method.py`, `backend/tests/unit/_isolated_tasks.py`, `docker-compose.yml`,
  `docs/adr/ADR-002-ejecucion-de-jobs.md`; `multiprocessing/popen_forkserver.py` de CPython 3.15.3.

## AUDIT_PLAN

- **Funcionales**: tareas aisladas que fallan con `forkserver` (timeout, muerte del hijo, servidor caído); que los jobs
  pasen a `forkserver` sin quererlo; regresión del worker al mover su contexto a `core/processes.py`.
- **Técnicos**: estado heredado por la precarga (hilos, motor); tipado del `Protocol`; diferencias entre plataformas.
- **Seguridad**: que los `conn_params` (contraseña) pasen por el servidor `forkserver`, por argv o por el entorno
  (ADR-002).

## AUDIT_CODE

### Plan frente a commit

| Paso / decisión | Estado |
|---|---|
| Paso 0 / D-1: línea base y puerta del 50 % | ✅ Medida en `NOTAS.md`: −93 % (0,353 → 0,023 s), sin fugas ni zombis en 200 llamadas. No la he repetido |
| Paso 1 / D-4: `core/processes.py` usado por el worker y por `isolated` | ✅ `job_context` conserva el comportamiento (mismo aviso, misma precarga) |
| Paso 2 / D-3: `UBW_ISOLATED_START_METHOD` | ✅ `config.py`, `Literal["forkserver", "spawn"]` |
| Paso 3 / D-2: *forkserver* solo en la API, *spawn* en los jobs | ✅ Por diseño: solo el *lifespan* de la API llama a `configure`; sin él, `_current()` da *spawn* |
| Paso 4: *lifespan* con el arranque del servidor | ✅ `main.py` |
| D-5: precarga sin drivers | ✅ con la corrección documentada (se añade `util_bbdd`, que no es un driver); la prueba comprueba 1 hilo y ningún motor |
| Pasos 5–6: pruebas y documentación | ✅ |
| **Fuera del plan** | `docker-compose.yml` pasa `UBW_WORKER_START_METHOD` y `UBW_ISOLATED_START_METHOD`. Es una corrección justificada (sin ella la vuelta atrás de W-12 no llegaba al contenedor) y está en `NOTAS.md` y en el commit. Aceptable |

### Comprobaciones de esta auditoría

| Comprobación | Resultado |
|---|---|
| ADR-002 (argumentos por tubería directa al hijo) | ✅ **Confirmado** leyendo `popen_forkserver._launch` de CPython 3.15.3: el padre serializa `prep_data` y el `Process` y los escribe en `w`; el servidor solo recibe descriptores por `connect_to_new_process` |
| Reintento si el servidor murió (`_start`) | ✅ Seguro: si falla `connect_to_new_process` no se ha escrito nada; el reintento reutiliza `send`, que sigue abierto. `ensure_running` reinicia con la misma precarga (la prueba `after_kill` lo comprueba) |
| Pruebas (Windows, `.venv` local): `test_isolated_start_method.py`, `test_worker_start_method.py` | ✅ passed; las de *forkserver* se saltan en Windows (por diseño). Log: `build/logs/audit_code_web_pruebas.txt` |
| ruff de los ficheros del commit | ✅ sin incidencias |
| mypy | ❌ en Windows, ver F-1. En Linux (CI) pasa |
| CI | Run `50937843264` (cubre `18a98d3` y `aa64f83`, subidos juntos): todos los jobs en verde (`backend`, `frontend`, `docs`, `audit`, `image` y `e2e`). La anotación «exit code 1» del job `audit` es el paso «npm de desarrollo (aviso)», con `continue-on-error`, igual que en runs anteriores |
| Contrato HTTP | ✅ Sin cambios (no toca rutas ni esquemas) |

### Hallazgos

| # | Gravedad | Estado | Hallazgo | Dónde |
|---|---|---|---|---|
| F-1 | LOW | Confirmado | `mypy` (el comando de SHARED) falla en Windows: «Argument 2 to "_start" has incompatible type "PipeConnection[Any, Any]"; expected "Connection[Any, Any]"». En win32, typeshed tipa `multiprocessing.Pipe()` como `PipeConnection`, que no es subclase de `Connection`. Antes no pasaba porque la conexión iba directa a la tupla `args` (`object`). En Linux y en la CI pasa, pero rompe la verificación local en el equipo de desarrollo (Windows) | `backend/app/integrations/util_bbdd/isolated.py:169` (firma de `_start`) y `:192` (llamada) |
| F-2 | nit | Confirmado | `_start` reintenta ante cualquier `OSError` (también `EMFILE` o `ENOMEM`), no solo ante el servidor caído. El segundo intento fallaría igual y el error sale como antes, así que no es un bug; solo genera un aviso engañoso en el log | `isolated.py:175` |
| F-3 | nit | Hipótesis | El servidor `forkserver` y su precarga son únicos por proceso y los fija el primero que lo arranca. Hoy en la API solo lo usa `isolated`; si otra parte del proceso de la API (p. ej. la mitigación M-1 de Parquet, si se retoma) pidiera `forkserver` con otra precarga, heredaría la de `isolated` sin aviso. Conviene dejarlo escrito en `core/processes.py` (ya lo dice el docstring del módulo) o comprobarlo | `backend/app/core/processes.py:1-5` |

Sin hallazgos de autorización, secretos ni *path traversal*: el cambio no toca rutas HTTP ni datos.

**Veredicto:** `APROBADO CON CONDICIONES`. Condición: corregir F-1 (por ejemplo, tipar `send` en `_start` como
`Connection | PipeConnection` con una rama `sys.platform`, o como `Any`/`object` porque solo se pasa a `args`) para que
`mypy` pase también en Windows.

## VERSION

- Commit derivado: `fix(backend): tipado de la conexión de run_isolated en Windows (mypy)`.
- Pruebas sugeridas: ninguna nueva para F-1 (lo cubre `mypy` en Windows). Opcional: una prueba que compruebe que un
  `OSError` distinto del servidor caído no se reintenta (si se acota F-2).
