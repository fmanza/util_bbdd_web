# AUDIT_CODE — Entrega E2 (límites de tiempo de las ejecuciones)

- Fecha: 2026-11-30 · rama `feat/ejecuciones-resultados-e1` (sin commit)
- Alcance: `app/domain/runs/{limits,limit_settings}.py`, `app/api/v1/{admin_run_limits,operations}.py`,
  `app/jobs/worker.py`, `app/core/config.py`, catálogo, `docker-compose.yml`, `.env.example`,
  `features/admin/RunLimitsPage.tsx`, «Lanzar ejecución», i18n, docs (ADR-017, guías, G59–G61)

## Hallazgos corregidos en esta auditoría

| # | Severidad | Hallazgo | Corrección |
|---|---|---|---|
| A1 | Alta | `_track_progress` consultaba la BD en cada vuelta del worker sin capturar excepciones: un fallo puntual de SQLite (`database is locked`) salía de `tick()`, terminaba `run_forever` y `shutdown()` interrumpía **todas** las ejecuciones en curso | `try/except` con log; devuelve `False` y en esa vuelta no se juzga la inactividad (un progreso desactualizado no mata un grafo sano). Test `test_a_progress_read_failure_neither_stops_the_worker_nor_an_idle_graph` |
| A2 | Media | La primera versión auditaba cada operación que **hereda** el límite general (un cambio del general anotaba 9 operaciones) | Solo se anota lo que fija el admin (`_snapshot` compara lo fijado, no el valor efectivo); test en `test_run_limits.py` |
| A3 | Baja | Cabecera vacía en la columna de «Restablecer» (`empty-table-header` de axe) | Texto «Acciones» solo para lectores de pantalla |

## Revisión sin hallazgos bloqueantes

- **Autorización**: `GET`/`PATCH /admin/run-limits` exigen `runs.admin` (403) y sesión (401); el `PATCH` pasa por el
  CSRF del router `v1`. Tests de 401/403.
- **Validación**: límite general y por operación de 60 s a 7 días; inactividad de 0 a 24 h; operación desconocida →
  422 traducible (`api.unknown_operations`); `extra="forbid"`. Valores guardados fuera de rango o de operaciones
  retiradas se ignoran al leer (con aviso en el log), como ADR-012.
- **Precedencia coherente** entre API, catálogo y worker: los tres usan `effective_limits` + `job_timeout`/
  `idle_timeout`; `limits_state` calcula el valor por defecto de cada operación con la misma regla (test de catálogo,
  estado y worker sobre el mismo cambio).
- **Worker**: los límites se releen cada 10 s (`LIMITS_REFRESH`) con caché y respaldo ante fallo; `_progress_text`
  no impide parar; el límite por inactividad nunca se aplica a escrituras (`CANCEL_BETWEEN_STEPS_ONLY`) ni a
  documentación/comparación (`OperationSpec.idle_timeout` solo en el grafo).
- **Configuración**: `docker-compose.yml` con `${UBW_JOB_TIMEOUT_OVERRIDES:-{}}` (vacía no rompe el arranque;
  comprobado con `docker compose config` y JSON con comillas en `.env`). Un JSON mal formado en la variable hace
  fallar el arranque de forma explícita (preferible a ignorarlo en silencio).
- **Compatibilidad**: las ejecuciones antiguas conservan su motivo `jobs.timeout` (en segundos); los nuevos usan
  `jobs.timeout_after`/`jobs.idle_timeout`. Sin migración Alembic (`app_settings` ya existe).
- **Accesibilidad**: campos con etiqueta y ayuda debajo (regla de formularios), `aria-label` por operación en la
  tabla, «Restablecer» con nombre accesible, «Guardado» con `role="status"`.

## Observaciones no corregidas (aceptadas)

- O1: en el grafo de **todas** las tablas, util_bbdd lee primero los nombres y relaciones de todas las tablas sin
  avisar; en un catálogo enorme y lento esa fase cuenta para la inactividad (30 min por defecto: muy por encima de lo
  observado). Si ocurre, se sube o desactiva la parada en la página.
- O2: un admin puede bajar el límite por debajo de lo que lleva una ejecución en curso: se detiene en la siguiente
  vuelta. Es lo esperado y lo dice el texto de la página («se aplican… a las ejecuciones en curso»).
- O3: guardar para una operación el mismo valor que su valor por defecto la deja como «cambiada» (con
  «Restablecer»); inocuo.
- O4: sin E2E de Playwright para la página; cubren Vitest (3 tests), la API (3 tests) y una prueba de punta a punta
  manual en la imagen (guardar 480 min → catálogo 28800 s → auditoría → restablecer).

## Pruebas

- Backend: ruff, mypy, contrato y pytest 926 passed (`-m "not integration"`) antes de A1–A2; tras A1–A3, tests de
  límites y API 14/14, ruff y mypy OK (suite completa en el cierre de 2.5.0).
- Frontend: 303/303 antes de A3; tras A3, página e i18n 11/11, lint y tipos OK.
- Docs: `zensical build --strict` OK.
- Imagen `util_bbdd_web:e2`: capturas claro/oscuro/móvil sin scroll horizontal ni errores; prueba de punta a punta.

## Veredicto: **APROBADO**

Listo para VERSION 2.5.0 (con la suite completa en verde).
