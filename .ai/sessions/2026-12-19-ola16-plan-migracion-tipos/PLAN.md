# PLAN + AUDIT_PLAN (parte web) · Ola 16: «Plan de migración DDL» con los tipos de util_bbdd 9.1.x

- **Plan maestro** (librería y web, con el detalle de L1–L5, las fases R y B y el AUDIT_PLAN completo):
  `../../../../util_bbdd/.ai/sessions/2026-12-19-ola16-plan-migracion-tipos/PLAN_AUDIT_PLAN.md`.
- **Versiones**: web 3.3.1 → **3.4.0** (MINOR), con util_bbdd 9.1.1 → **9.2.0**. Una sola subida en cada proyecto.
- **Rama**: `feat/ola16-plan-migracion-tipos` desde `develop` (`26ba317`).
- **Estado**: PLAN y AUDIT_PLAN aprobados el 2026-12-20 (recomendaciones de D-2 a D-7; D-1: L3 dentro) con
  autorización para modificar util_bbdd_web desde util_bbdd. IMPLEMENT hecho; VERSION 3.4.0 el 2026-12-20.

## 1. Coordinación con util_bbdd

| Hito | Qué | Cuándo |
|---|---|---|
| H0 | W-0: fijación a 9.1.1 y release 3.3.1 (`36bd4bf`, `8a7bcee`); nota «vuelve a planificar» y cabecera de huecos (`26ba317`) | Hecho |
| H3 · parte A | W-1 (`edaa157`) y W-2 (`f473244`): solo usan la API de util_bbdd 9.1.x | Hecho |
| H4 · validación | W-4, W-5 y W-6 (commits en `wip/ola16`; sus hashes cambian al rebasar en H6) contra la librería local en un entorno desechable, sin tocar `backend/pyproject.toml` ni `uv.lock` (ADR-006); rama local `wip/ola16` sin publicar | Hecho (2026-12-20) |
| H6 · parte B | W-3 (`chore(backend): util_bbdd 9.2.0`) y después W-4, W-5, W-6 y W-7 | Hecho (2026-12-20, tras la release 9.2.0; hotfix del estado de constraints recortado incluido) |
| H7 · VERSION | `release: v3.4.0 - …` | Al final |

## 2. Historias

En cada historia: suites de backend y frontend; contrato (`scripts/export_openapi.py` + `npm run gen:api`) si cambia
un `*Out` o un endpoint; i18n es/en.

| ID | Commit | Depende de | Cambios | Criterio de aceptación |
|---|---|---|---|---|
| W-1 | `feat: conversión de valores y versión mínima en los tipos elegibles` | — | `TypeChoices.tsx`: «convierte valores: …» por alternativa con `value_adapters`. `ColumnChoices.tsx`: busca la elección en `useTypeChoices` comparando `proposals` con `(default, *alternativas)`, y muestra conversión y versión mínima. i18n de los 5 adaptadores (`uuid_from_bytes`, `uuid_to_bytes`, `bool_to_char`, `timedelta_to_micros`, `timedelta_to_text`) | `RAW(16)` → `UUID` muestra la conversión; `TINYINT(1)` y `NVARCHAR(MAX)` casan; sin elección encontrada no se rompe |
| W-2 | `feat: tipo real de number_fallback y numeric_fallback` | — | `GET /api/v1/engines/migration/fallback-choices?target=` (`FallbackChoicesOut`, desde `integrations/util_bbdd/catalog.py`); contrato; etiquetas con el tipo del destino; test: claves = `Literal` de `MigratePlanParams` | Con MariaDB, `NUMERIC` se muestra como `DECIMAL(65,30)` |
| W-3 | `chore(backend): util_bbdd 9.2.0` | release 9.2.0 | `backend/pyproject.toml`, `uv lock --upgrade-package util-bbdd`, tests de versión, cabecera de `UTIL_BBDD_GAPS.md` | Hash = `.sha256` |
| W-4 | `feat: tipos elegibles según MAX_STRING_SIZE de Oracle` | L2 | Query `oracle_max_string_size` en `type-choices` hasta `catalog.py`; `useEngines.ts`, `TypeChoices.tsx`, `LaunchForm.tsx`; aviso visible al quitar una elección; contrato | Con `4000` no se ofrece `VARCHAR2(32767 CHAR)` |
| W-5 | `feat: aviso de longitud hacia Oracle con la alternativa EXTENDED` | L1, L4 | `planWarnings.ts`/`PlanViewer`: `ORACLE_LENGTH_EXCEEDED` traducido, con la propuesta EXTENDED; resumen agrupado por código | Plan de fixture con texto y binario, con y sin `proposals` |
| W-6 | `feat: motivos de las elecciones nuevas y ayuda de MAX_STRING_SIZE` | L3, L4, L5 | i18n de los motivos nuevos (`runs.types.reason.*`), ayuda de `oracle_max_string_size` (`RAW` hasta 32767), guía (`ENUM` con `CHECK`) | Las elecciones nuevas aparecen sin código propio |
| W-7 | `docs: huecos G90-G93 resueltos en util_bbdd 9.2.0` | W-3 | `docs/plan/UTIL_BBDD_GAPS.md` (G90–G93), `UTIL_BBDD_GAPS_PLAN.md`, `ROADMAP.md`, CHANGELOG | — |

## 3. Backlog de la web (Fase B del plan maestro; una sesión por elemento, no entra en 3.4.0)

| ID | Qué | Puerta |
|---|---|---|
| W-07 | Variante de la imagen Docker con ODBC (pyodbc) | Decisión de despliegue (D13-6) tras medir pymssql con OPENJSON |
| W-11 | `.csv.gz` y Parquet en la carga; `upload_max_mb` frente a `bulk_max_rows` | Plan propio |
| W-12 | Subproceso `spawn` por job (`forkserver`, `worker_concurrency`) | Arranque de job −50 % sin fugas de memoria |

## 4. Riesgos propios de la web

- W-4 quita en silencio (hoy) la elección que deja de valer: se añade un aviso visible.
- W-1: varias claves con las mismas `proposals` (`TEXT`, `MEDIUMTEXT`, `LONGTEXT`): mismo helper en la librería, mismos
  `min_version` y `value_adapters`; se toma la primera.
- Planes guardados con 9.1.x ofrecen `32767` con `4000` en «Tipos elegibles»: «Replanificar» da el error ya traducido
  (`jobs.migrate.type_override_needs_extended`).
