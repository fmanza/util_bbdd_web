# Notas de W-12: `forkserver` con precarga en el worker

## Decisiones aplicadas (D-1 a D-4, todas a)

- **D-1**: `JOB_PRELOAD = ("app.jobs.runner", "app.jobs.operations")` en `backend/app/jobs/worker.py`; util_bbdd,
  pandas y SQLAlchemy llegan con ellos. Los drivers no se precargan.
- **D-2**: `UBW_WORKER_START_METHOD` (`forkserver` por defecto, o `spawn`), en `backend/app/core/config.py`.
- **D-3**: `integrations/util_bbdd/isolated.py` sigue con `spawn`.
- **D-4**: en `develop`, sin versión propia (`[Unreleased]`).

## Cambios

- `job_context(method)`: `forkserver` con la precarga, o `spawn` si se pide o si la plataforma no tiene `forkserver`
  (Windows, con aviso en el log). Devuelve un `Protocol` (`JobProcesses`), porque `BaseContext` no declara `Process`
  en los tipos.
- `Worker.start` arranca el servidor (`forkserver.ensure_running()`). La precarga sigue en segundo plano: el primer job
  de la medición, lanzado justo después, tardó 3,3 s.
- Pruebas: `tests/conftest.py` fija `UBW_WORKER_START_METHOD=spawn`, porque cada prueba cambia su entorno
  (`UBW_DATA_DIR`…) y el servidor `forkserver`, único por proceso, congelaría el de la primera. Las pruebas nuevas
  están en `tests/unit/test_worker_start_method.py`:
  - precargar no abre hilos ni crea el motor, en cualquier plataforma;
  - en Linux, el hijo arranca con los módulos ya importados;
  - en Windows, se vuelve a `spawn`.

## AUDIT_CODE

- **ADR-002**: el hijo sigue recibiendo solo el `run_id`, y el log, la BD y los secretos siguen en el hijo.
- **Estado heredado**: comprobado que la precarga deja un hilo y ningún motor. La prueba lo vigila para imports
  futuros.
- **Cierre del worker**: el «Job detenido … interrupted» que aparece al apagar no sobrescribe un run ya terminado
  (`finalize_run(only_if_running=True)`). Ya pasaba con `spawn`.
- **Seguridad**: el servidor `forkserver` no recibe secretos (solo importa módulos).
- Veredicto: **GO**.

## Verificación

| Comprobación | Resultado | Log |
|---|---|---|
| Pruebas nuevas, Windows | 3 passed, 1 skipped (`forkserver`) | — |
| Pruebas nuevas, Linux (`backend-dev`) | 21 passed con las de W-11, 1 skipped (la de Windows) | — |
| Puerta: arranque con el worker real | mediana 3,36 s → 0,16 s (−95 %) | `build/logs/w12_medicion.txt` |
| Puerta: fugas en 200 jobs | worker 185 → 166 MB, servidor 129 → 107 MB, 0 zombis | `build/logs/w12_medicion.txt` |

Detalle de las mediciones: `MEDICION.md`.
