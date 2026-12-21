# TRAZABILIDAD

## Metadatos de la sesión
- id: 2026-12-21-w12-forkserver
- fecha: 2026-12-21
- rama: develop
- skill: spike → new_feature (Fase B, B-7 del plan `util_bbdd/.ai/sessions/2026-12-20-ola16-pendientes/`)
- fase: medición + PLAN + AUDIT_PLAN + IMPLEMENT + AUDIT_CODE + VERSION (sin release propia: `[Unreleased]`)

## Solicitud recibida
1. «Sí, súbelo y sigue con B-6 y B-7 de la web» (2026-12-21).
2. «Sí, apruebo con tus recomendaciones e implementa B-6 y B-7».
3. «Sí, súbelo todo».

## Resumen de lo ejecutado por la IA
- Línea base con la imagen 3.4.0 (`MEDICION.md`): arranque de job de 2,5 s con `spawn`; 0,05–0,08 s con
  `forkserver` y precarga.
- PLAN + AUDIT_PLAN (`0d4134a`), D-1 a D-4 aprobados con la opción a.
- IMPLEMENT (`ddda04f`): `job_context`, `UBW_WORKER_START_METHOD` y pruebas.
- Puerta de salida con el worker real, en la imagen `backend-dev` de la rama:
  - arranque: mediana de 3,36 s a 0,16 s (−95 %);
  - 200 jobs sin crecimiento de memoria y sin zombis.

## Artefactos generados

| Artefacto | Ruta | Estado |
|---|---|---|
| Medición | `.ai/sessions/2026-12-21-w12-forkserver/MEDICION.md` | completado |
| PLAN + AUDIT_PLAN | `.ai/sessions/2026-12-21-w12-forkserver/PLAN_AUDIT_PLAN.md` | aprobado |
| Notas y AUDIT_CODE | `.ai/sessions/2026-12-21-w12-forkserver/NOTAS.md` | completado |
| Scripts | `.ai/sessions/2026-12-21-w12-forkserver/scripts/` (`arranque.py`, `test_medir_worker.py`) | usados |
| Worker | `backend/app/jobs/worker.py`, `backend/app/core/config.py` | completado |
| Pruebas | `backend/tests/unit/test_worker_start_method.py`, `backend/tests/conftest.py` | completado |

## Directrices para Futuras IAs
- **[jobs]**: `JOB_PRELOAD` (`backend/app/jobs/worker.py`) se hereda en todos los jobs. Un módulo precargado no debe
  abrir conexiones, hilos ni ficheros al importarse; `test_preloading_the_job_modules_opens_no_threads_nor_database_engine`
  lo vigila.
- **[jobs]**: el servidor `forkserver` es único por proceso y congela entorno y `sys.path` al arrancar.
  `set_forkserver_preload` después de arrancarlo no hace nada: para medir métodos, un proceso por método.
- **[jobs]**: `ensure_running()` no espera a la precarga; el primer job tras arrancar el worker la espera (unos 3 s).
- **[pruebas]**: las pruebas usan `spawn` (`tests/conftest.py`). La prueba de `forkserver` solo corre en Linux; en
  local, con la imagen `backend-dev`:
  `docker run --rm -w /src/backend -v <backend>:/src/backend util_bbdd_web:backend-dev uv run --frozen python -m pytest …`
  (`python -m` hace falta para `-p tests.conftest`).

## Veredicto final
Veredicto: GO (sin release propia; va en la release de la web que fije util_bbdd 9.3.0)
Pendientes: `isolated.py` (llamadas de la API con timeout) sigue con `spawn`; candidato para una sesión aparte.
