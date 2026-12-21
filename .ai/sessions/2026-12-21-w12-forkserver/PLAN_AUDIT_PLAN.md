# B-7 (W-12): `forkserver` con precarga en el worker — PLAN + AUDIT_PLAN

Sesión `2026-12-21-w12-forkserver` (web; spike → `new_feature`). Origen: B-7 de
`util_bbdd/.ai/sessions/2026-12-20-ola16-pendientes/PLAN_AUDIT_PLAN.md` § 4.

## PLAN

### Condición de entrada: cumplida

La línea base está en `MEDICION.md`:

- hoy, con `spawn`, un job tarda unos 2,5 s en arrancar (12 s en frío), y todo es importación;
- con `forkserver` y precarga, 0,05–0,08 s (−97 %);
- la memoria propia de cada hijo baja de 160 a 70 MB.

### Hechos comprobados

- `backend/app/jobs/worker.py:85` fija `multiprocessing.get_context("spawn")`. El hijo se lanza en `:276` con
  `target=run_job`.
- `run_job` (`backend/app/jobs/runner.py`):
  - lee la BD con `new_session()`;
  - configura su propio log (`_configure_child_logging`);
  - importa las operaciones dentro de la función.
- `app.db.session.get_engine` es perezoso (`lru_cache`): importar no crea motor ni conexiones. Tras precargar, el
  proceso tiene un solo hilo.
- Las operaciones leen variables de entorno al ejecutarse (`UBW_MERMAID_JS` en `compare` y `documentation`). Con
  `forkserver`, el hijo hereda el entorno del servidor `forkserver`, que es el del worker al arrancar. En producción el
  entorno del worker no cambia, pero en las pruebas sí (`monkeypatch.setenv`).
- `forkserver` no existe en Windows (desarrollo local): allí solo hay `spawn`.
- `backend/app/integrations/util_bbdd/isolated.py` (API: prueba de conexión y otras llamadas con timeout) también usa
  `spawn`, pero queda fuera de W-12 (D-3).

### Cambios

| Fichero | Cambio |
|---|---|
| `backend/app/core/config.py` | `worker_start_method: Literal["forkserver", "spawn"] = "forkserver"` (`UBW_WORKER_START_METHOD`). Permite volver a `spawn` sin imagen nueva (D-2) |
| `backend/app/jobs/worker.py` | Contexto según el ajuste. `forkserver` solo si está en `multiprocessing.get_all_start_methods()`; si no (Windows), `spawn` con un aviso en el log. Con `forkserver`: `set_forkserver_preload(JOB_PRELOAD)` antes del primer hijo, con `JOB_PRELOAD = ("app.jobs.runner", "app.jobs.operations")`; util_bbdd y pandas llegan con las operaciones. `ensure_running()` en `start()`, para que el coste de la precarga (2,5 s) se pague al arrancar el worker y no en el primer job |
| `backend/app/jobs/runner.py` | Sin cambios de lógica. Docstring de `run_job`: *spawn* o *forkserver* |
| `backend/tests/` | Las pruebas que lanzan el worker real siguen con `spawn` (fixture que fija `worker_start_method="spawn"`), porque cambian el entorno por prueba. Pruebas nuevas, solo en Linux (`skipif` en Windows): el worker usa `forkserver` con la precarga; un job se ejecuta y termina igual que con `spawn`; tras la precarga, `threading.active_count() == 1` y `get_engine.cache_info().currsize == 0` en un proceso limpio (protege la regla «precargar no conecta ni abre hilos») |
| `docs/adr/ADR-002-ejecucion-de-jobs.md` | Enmienda: `forkserver` con precarga, por qué, la regla anterior y la vuelta a `spawn` |
| `docs/guides/` (configuración del despliegue), `CHANGELOG.md` | `UBW_WORKER_START_METHOD`; `### Changed`: arranque de job −97 % |

### Puerta de salida: arranque −50 % sin fugas

Se mide en IMPLEMENT con una imagen construida en local (`util_bbdd_web:w12`, sin desplegar):

1. **Arranque**: con `scripts/arranque.py` sobre la imagen nueva, y con el worker real. Se lanzan 20 jobs ligeros
   (vista previa de una carga en SQLite) y se mide, con `spawn` y con `forkserver`, el tiempo de `queued` a
   `running` más el primer progreso.
2. **Fugas**: 200 jobs seguidos con `forkserver`, anotando:
   - RSS del worker y del servidor `forkserver` cada 20 jobs: no deben crecer más allá del ruido (±5 MB tras
     estabilizarse);
   - PSS de los hijos: estable;
   - procesos zombis: ninguno (`ps`).

### Riesgos

- **Estado heredado del servidor `forkserver`**: lo que haga un módulo al importarse queda en todos los jobs. Hoy no
  hay motor, ni hilos, ni sockets. La prueba nueva lo protege; un import futuro que abra conexiones haría fallar esa
  prueba, no la producción.
- **Entorno congelado**: el hijo ve el entorno del arranque del worker. Es el comportamiento esperado en un
  contenedor; se documenta en el ADR.
- **Código nuevo sin reiniciar el worker**: el servidor `forkserver` precarga una vez. Hoy ya hay que reiniciar el
  worker para cambiar de código (imagen nueva), así que no cambia nada.
- **Muerte del servidor `forkserver`**: `multiprocessing` lo relanza en el siguiente `Process.start()` (con la
  precarga). Se prueba matándolo a mano durante la medición de fugas.

## AUDIT_PLAN

### Decisiones para el usuario

| Id | Pregunta | Opciones | Recomendación |
|---|---|---|---|
| D-1 | Qué precargar | a) `app.jobs.runner` y `app.jobs.operations` (arrastran util_bbdd, pandas y SQLAlchemy); b) además, los drivers de todos los motores | **a)**: es lo medido (−97 %). Los drivers se cargan al conectar y cada job usa uno; precargarlos todos sube la memoria del servidor sin ganancia medida |
| D-2 | Vuelta atrás | a) `UBW_WORKER_START_METHOD=spawn`, sin imagen nueva; b) sin ajuste, solo `forkserver` | **a)**: un cambio en el modelo de procesos debe poder revertirse en caliente |
| D-3 | `isolated.py` (llamadas de la API con timeout) | a) fuera de W-12; b) también con `forkserver` | **a)**: W-12 habla de jobs, y en la API el `forkserver` viviría en el proceso de uvicorn, con otro análisis de riesgos. Se anota como siguiente candidato |
| D-4 | Release | a) en `develop`, sin versión propia, en la release de la web que fije util_bbdd 9.3.0; b) web 3.5.0 en cuanto esté | **a)**, como B-6 |

### Cumplimiento

- **ADR-002**: el contrato «el hijo solo recibe el `run_id`» se mantiene. Secretos, BD y log siguen en el hijo.
- **Seguridad**: el servidor `forkserver` no recibe secretos (solo importa módulos) y sus hijos son del mismo
  usuario. No hay superficie nueva.
- **Sin dependencias nuevas.**

### Verificaciones previstas

- Backend: ruff, ruff format, mypy y pytest completos (Windows: `spawn`; las pruebas de `forkserver` se ejecutan
  dentro de la imagen Linux).
- Imagen local: puerta de salida (arranque y fugas).
- E2E de la web con la imagen nueva (`docker/compose.e2e.yml`), si el banco está arriba.
- `zensical build --strict`.

### Veredicto

**GO_CONDICIONAL**: listo para IMPLEMENT cuando se aprueben D-1 a D-4.
