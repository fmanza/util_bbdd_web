# TRACEABILITY

## Session metadata
- id: 2026-12-22-unificacion
- fecha: 2026-12-22
- rama: develop
- skill: audit_code + version_closure (coordinación de las sesiones del día)
- fase: PLAN + AUDIT_CODE + IMPLEMENT (F-1, F-2) + VERSION

## Prompt issued
«Quiero unificar todo el trabajo que se está realizando en esta nueva sesión, dame propuesta» y, tras la propuesta,
«Sí, aplícala».

## Context supplied
- Estado y transcripciones de las sesiones abiertas de util_bbdd_web; ramas, worktrees y árbol sin commit.
- `.ai/sessions/2026-12-22-*` y `CHANGELOG.md` › `[Unreleased]`.

## AI output summary
- Inventario y plan (`PLAN.md`); las otras sesiones paran y entregan su estado.
- M5 (notificaciones), implementada en otra sesión: verificada y en `4e01963`.
- AUDIT_CODE de M5: `APROBADO CON CONDICIONES`; F-1 y F-2 corregidos en `2869c17`.
- Cierre 3.6.0: versiones sincronizadas, tabla de revisiones de `docs/guides/deployment.md` al día (faltaban de la
  3.2.1 a la 3.5.0) e índice de sesiones.

## Contenido de la 3.6.0
| Bloque | Sesión | Commits |
|---|---|---|
| Límites administrables y memoria por job (ADR-018) | `2026-12-22-ajustes-web` | `5c40a6e`, `8244857` |
| Tope de memoria del worker y `out_of_memory` | `2026-12-22-worker-mem-limit` | `60f7d56`, `c5c7a91` |
| Tareas aisladas con `forkserver` | `2026-12-22-isolated-forkserver` | `18a98d3` |
| Seguridad de Parquet | `2026-12-22-security-parquet-*`, `2026-12-22-correcciones-auditoria` | `aa64f83`, `5c40a6e`, `34b4b69` |
| M6 límites de peticiones, M2 ejecuciones guardadas, M5 notificaciones | `2026-12-22-mejoras-opcionales` | `94b4454`, `2bbe9e1`, `4e01963`, `2869c17` |

## Artefactos generados
| Artefacto | Ruta | Estado |
|---|---|---|
| PLAN y registro | `PLAN.md` | completado |
| AUDIT_CODE | `AUDIT_CODE.md` | condiciones cumplidas |
| VERSION | `CHANGELOG.md` › 3.6.0 | publicada |

## Validaciones (3.6.0)
- Backend en Windows, con bench: 1353 passed, 14 skipped (`build/logs/cierre_360_pytest.txt`); ruff, mypy, lock y
  OpenAPI sin incidencias. Frontend: 389 passed y build. `zensical build --strict` sin incidencias.
- Imagen construida y arrancada en un proyecto Compose aparte: `/api/health` 200 con 3.6.0, BD en `0021`; bajada a la
  `0019` y subida de nuevo, con una base recién creada.
- E2E: el CI de `919c6c5` falló en 5 recorridos (selector ambiguo, solo en las pruebas); corregido y pasado en local
  contra la imagen 3.6.0 con el bench: 24 passed (`build/logs/e2e_360_local.txt`).

## Compatibilidad y rollback
- MINOR: API compatible (solo endpoints y campos nuevos). util_bbdd sigue en 9.3.0; Python 3.15 y Node >= 26.
- Migraciones `0020` y `0021`. Variables nuevas, todas con valor por defecto: `UBW_JOB_MEMORY_LIMIT_MB`,
  `UBW_WEB_MEM_LIMIT`, `UBW_WORKER_MEM_LIMIT` y `UBW_ISOLATED_START_METHOD`.
- Al actualizar, `web` pasa a tener un tope de 2 GB y `worker` de 4 GB: revisarlos si se subió la concurrencia.
- Vuelta a la 3.5.0: copia previa, `alembic downgrade 0019` con la imagen 3.6.0 (borra las ejecuciones guardadas y las
  notificaciones) y arrancar la imagen anterior.

## Directrices para Futuras IAs
- **[backend/notificaciones]**: `notify_run_finished` va en un SAVEPOINT y nunca propaga. Lo que se añada a
  `finalize_run` como efecto secundario debe aislarse igual: `Worker.reap` no captura excepciones y una pararía el worker.
- **[backend/sesiones]**: un sondeo automático de la SPA usa `PassiveSession`; con `CurrentSession` renovaría
  `last_seen_at` y anularía el cierre por inactividad.
- **[pruebas/bench]**: `pytest` completo en local incluye `tests/integration` si el bench está levantado; el recuento de
  *skipped* lo delata (14 con bench, 114 sin él). Dos suites a la vez contra el mismo bench fallan.
- **[pruebas/paralelo]**: la suite del backend se puede repartir en procesos de pytest (`tests/unit`, `tests/integration`
  entera en uno y `tests/api` en cuatro por tamaño): 4,5 min en vez de 21. La documentación, a la vez, con su propio
  `UV_PROJECT_ENVIRONMENT`.
- **[pruebas/frontend]**: no pasar Vitest a la vez que la suite del backend: `bulk` y `tableFilter` caen por timeout.
- **[pruebas/e2e]**: `getByRole` busca por subcadena: una pestaña nueva cuyo nombre contenga el de otra rompe los
  specs. Usar `exact: true`, y pasar la E2E en local antes de subir un cambio de pestañas o menús (Vitest no lo ve).
- **[cierre]**: al cerrar una versión hay que actualizar también la tabla de revisiones de Alembic de
  `docs/guides/deployment.md`; `sync.instructions.md` no la enumera.

- **[backend/programaciones]**: el worker lanza en nombre del dueño; `last_error` lo leen todos los miembros, así que
  un motivo nuevo se escribe en tercera persona en `schedules.*` (`domain/runs/schedules.py`), no con los textos «tu…».
- **[i18n/validadores]**: en `app/api` un validador lanza `PydanticCustomError(clave, clave)`; un `ValueError` llega
  como «Valor no válido». Lo vigila `tests/unit/test_i18n.py`; las acciones de auditoría, `auditActions.test.ts`.
- **[backend/únicos]**: comprobar y guardar deja un hueco entre dos peticiones: todo alta o cambio de un valor único va en
  `unique(...)` y los ajustes en `store_setting(...)` (`app/db/conflicts.py`); caso nuevo, en `tests/api/test_simultaneous.py`.
- **[seguridad/tokens]**: una ruta solo admite tokens de API con `@allow_token("<ámbito>")` (`app/api/deps.py`); marcar una
  nueva es una decisión de seguridad y exige añadirla a `ALLOWED` en `tests/api/test_tokens.py`.
- **[seguridad/dependencias]**: `UploadGuard` llama a `csrf_protect` y `api_token` fuera de FastAPI: al cambiar su firma,
  revisa `app/api/upload_guard.py`.
- **[pruebas/frontend]**: en una máquina con muchos núcleos, Vitest necesita `--maxWorkers=8` o menos.

## Veredicto final
Veredicto: GO
Pendientes al cierre:
- Ninguno de la 3.6.0: publicada (`v3.6.0`, `72c1b2b`).
- 3.7.0: M3 (`731241d`) y util_bbdd 9.4.0 (`11f1f23`).
- 3.8.0: M4 (`46ea0c0`). Después, en `[Unreleased]`: P-1 y P-2 de `SECURITY_REVIEW_M4.md`, el 500 (`IntegrityError`) de
  las altas y cambios simultáneos, y `memory_warning` en INSERT.
