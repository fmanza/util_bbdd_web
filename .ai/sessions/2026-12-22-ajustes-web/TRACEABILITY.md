# TRACEABILITY

## Session metadata
- id: 2026-12-22-ajustes-web
- fecha: 2026-12-22
- rama: develop
- skill: new_feature
- fase: PLAN + AUDIT_PLAN + IMPLEMENT + AUDIT_CODE (sin VERSION)

## Prompt issued

«Cualquier variable del tipo UBW_WORKER_MEM_LIMIT, tiene que ser parametrizable desde la WEB, revisa que esto es así,
dame información» → «Sí, prepara el PLAN» → «Apruebo todas» (D-1 a D-7 de `PLAN_AUDIT_PLAN.md`).

## Context supplied
- `CLAUDE.md`, `.github/SHARED_INSTRUCTIONS.md`, `.github/prompts/new_feature.prompt.md`.
- `.ai/sessions/2026-12-22-security-parquet-paginas/NOTAS.md` (S-4: `setrlimit` descartado).

## AI output summary
- Inventario de las variables `UBW_*`: 12 administrables antes; los topes de Compose no pueden serlo.
- PLAN + AUDIT_PLAN (`GO_CONDICIONAL`); el usuario aprobó D-1 a D-7. La condición A-6 se cumplió con el commit
  `aa64f83` de la sesión Parquet antes de tocar ficheros compartidos.
- Verificado en la imagen 3.2.0 (uid 10001, `read_only`, `cap_drop ALL`, `no-new-privileges`): `/proc/*/stat`,
  `/proc/<pid>/statm` y `smaps_rollup` se leen.
- D-6 medido en `backend-dev` con la precarga real del worker: job recién creado RSS 103 MB / PSS 37 MB (precarga
  compartida ≈ 66 MB < 150 MB) → RSS de `statm` (0,009 ms por lectura).
- Backend: `core/memory.py`, `domain/setting_groups.py`, `domain/admin_settings.py`, `domain/explorer/limit_settings.py`,
  `domain/identity/policy_settings.py`, `api/v1/admin_session_policy.py` (nuevos); `config.py`, `deps.py`
  (`SettingsDep` efectivo, `RawSettingsDep`), `upload_guard.py`, `admin_run_limits.py`, `admin_storage.py`,
  `schemas_storage.py`, `runs/limit_settings.py`, `storage/settings.py`, `worker.py`, `runner.py`,
  `operations/documentation.py`, `cli.py`, `audit.py`, catálogos i18n, `models.py` (docstring).
- Contrato: `openapi/openapi.json` exportado y `frontend/src/api/schema.d.ts` regenerado.
- Frontend: `SettingNumberField.tsx`, `SessionPolicyCard.tsx` (nuevos); `RunLimitsPage.tsx`, `StoragePage.tsx`,
  `SessionsPage.tsx`, `useAdmin.ts`, i18n es/en; título inglés «Run limits».
- Pruebas nuevas: `tests/unit/test_job_memory.py` (7), `tests/api/test_admin_settings.py` (9), matriz de
  `test_admin.py`; frontend: capacidad/explorador, aviso sin `/proc`, plantillas y política de sesión.
- Documentación: ADR-018 (nuevo, en `zensical.toml`), remisiones en ADR-002/012/017, `architecture.md` (columna «Uso»
  con dónde se administra cada variable), `deployment.md`, `troubleshooting.md`, ayuda es/en, `.env.example`,
  `docker-compose.yml`, `CHANGELOG.md` `[Unreleased]`.
- `effective()` medido: ~0,95 ms por petición (Windows, con la suite en paralelo).

## Desviaciones respecto al PLAN
- `SettingsDep` pasa a ser efectivo en **todos** los routers (el PLAN preveía una dependencia nueva solo en algunos):
  elimina el riesgo A-1 (consumidores que siguen leyendo la variable) sin tocar cada endpoint. Las pantallas de
  administración usan `RawSettingsDep` porque necesitan el valor por defecto.
- `core/memory.py` en lugar de `jobs/memory.py`: la API (`memory_supported`) no puede importar `app.jobs`
  (`test_architecture.py`).
- `effective()` hace cinco consultas pequeñas (una por grupo), no una.
- La política de sesión se muestra debajo de la tabla de sesiones; el título de la página no cambia (lo usa el E2E).

## Trabajo de otras sesiones en la misma carpeta (no es de esta)
- `2026-12-22-correcciones-auditoria`: `backend/app/domain/uploads/files.py` y `parquet_pages.py`.
- Otra sesión (confirmado por el usuario): límites de peticiones administrables (`RATE_LIMITS` en
  `domain/admin_settings.py`, `domain/ratelimit_settings.py`, `core/ratelimit.py`,
  `frontend/src/features/admin/RateLimitsCard.tsx`). D-5 los dejaba fuera de esta sesión; no se tocan ni se revierten.
  Entró en `94b4454`.

## Artefactos generados

| Artefacto | Ruta | Estado |
|---|---|---|
| PLAN + AUDIT_PLAN | `.ai/sessions/2026-12-22-ajustes-web/PLAN_AUDIT_PLAN.md` | aprobado |
| IMPLEMENT | `backend/…` · `frontend/…` · `docs/…` | completado, sin commit |
| ADR | `docs/adr/ADR-018-ajustes-administrables-y-memoria-por-job.md` | aceptado |

## Directrices para Futuras IAs
- **[backend/ajustes]**: `SettingsDep` (`api/deps.py`) ya entrega los ajustes con los cambios de los admins; usa
  `RawSettingsDep` solo donde haga falta el valor de la variable (pantallas de administración, CSRF). Fuera de la API,
  `domain/admin_settings.effective(db, settings)` es el único punto.
- **[backend/ajustes]**: un grupo nuevo de ajustes administrables sencillos es un `SettingGroup` (`domain/setting_groups.py`)
  con su `TypeAdapter` de rango web, añadido a `admin_settings.effective`; sin migración (`app_settings` es clave/valor).
- **[backend/arquitectura]**: la API no puede importar `app.jobs` (`tests/unit/test_architecture.py`); utilidades que
  compartan API y worker van en `app/core/`.
- **[backend/memoria]**: el tope de memoria por job lo aplica `Worker._enforce_memory` leyendo `/proc` (RSS del árbol);
  no uses `resource.setrlimit` con numpy/pyarrow (S-4). Un job recién creado ya marca ~100 MB de RSS por la precarga
  del forkserver.
- **[frontend/i18n]**: `toLocaleString('es-ES')` no agrupa números de 4 cifras (8192, no 8.192); no lo uses en textos
  que comprueban las pruebas.
- **[backend/pruebas]**: en Windows la suite completa tarda mucho más que en el CI; ejecuta en paralelo frontend y
  backend solo si aceptas fallos por tiempo de espera en Vitest (5 s).

## Validación (AUDIT_CODE)
- Imagen `backend-dev` (Linux): `ruff format --check`, `ruff check`, `mypy` (152 ficheros) y `export_openapi.py --check`
  sin incidencias. `zensical build --strict`: sin incidencias.
- pytest completo en la imagen: 1201 pasan, 114 saltadas, 7 fallos. 4 eran de esta sesión (procesos falsos de
  `test_run_progress.py` sin `pid`, que solo falla con `/proc`): corregidos, y la repetición pasa (46). Los otros 3
  son de otras sesiones que editaban a la vez: `isolated.py` a medias (`IndentationError`, ya resuelto),
  `RateLimitRules` sin definir aún, y `uploads/files.py:198` con un `PublicError` con texto (`test_i18n`, sigue
  fallando).
- Vitest completo: 379/381. Los 2 fallos son tiempos de espera de 5 s en `runs.test.tsx` y `tableFilter.test.tsx`
  (no tocados); aislados pasan 15/15.
- `effective()`: ~0,95 ms por petición. Árbol de procesos medido en Linux: 139 MB para un hijo de 80 MB y un nieto de
  40 MB.

## Veredicto final
Veredicto: GO_CONDICIONAL
Pendientes al cierre:
- La implementación entró en `5c40a6e` (y la ADR-018 se amplió en `94b4454`, límites de peticiones); la corrección de
  `test_run_progress.py` y esta trazabilidad, en un commit aparte. Falta VERSION.
- Repetir la suite completa cuando las otras sesiones hayan terminado (`test_i18n` depende de `uploads/files.py`).
