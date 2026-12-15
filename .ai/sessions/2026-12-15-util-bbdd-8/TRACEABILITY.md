# TRACEABILITY

## Session metadata
- id: 2026-12-15-util-bbdd-8
- fecha: 2026-12-15
- rama: `feat/util-bbdd-8`
- skill: new_feature
- fase: PLAN + AUDIT_PLAN + IMPLEMENT + AUDIT_CODE + VERSION (`release: v3.0.0`)

## Prompt issued
«actualiza util_bbdd_web a la v8.0.0» → alcance «W-16.0 + W-16.1 aquí» → «Aprobar e implementar».

## Context supplied
- `docs/plan/UTIL_BBDD_GAPS_PLAN.md` § Grupo 14 y `.ai/sessions/2026-12-12-parametros-readiness/PLAN.md`.
- util_bbdd v8.0.0 (repo origen, solo lectura): `connection/spec.py`, `connection/migrate_params.py`,
  `connection/_advisory.py`, `connection/params.py`.

## AI output summary
- PLAN + AUDIT_PLAN (`PLAN.md`, veredicto GO); aprobado por el usuario.
- `c700a2d` W-16.0 `chore(backend)!: util_bbdd 8.0.0`: pin, wheel v8.0.0 y `uv.lock` (hash = sha256 publicado
  `0574a83a…`); `catalog.py` sobre `get_connection_spec`; fuera `KNOWN_PARAMS`; `with_timeouts` de SQL Server con
  `connect_timeout`; readiness con `error_code`; tests y e2e con `tls_mode`/`tls_key`/`lock_timeout`.
- `3d4ed6c` W-16.1 `feat(backend)!: …vocabulario de util_bbdd 8`: migración `0018` con copia congelada de
  `migrate_params`; `test_conn_params_migration.py` (comparación con `migrate_conn_params` en ~2000 combinaciones e
  idempotencia); test de BD 0017 → 0018 → 0017 → 0018 con auditoría sin valores; `/engines` con `groups`, `rules`,
  `label`/`help`/`unit`/`min`/`max` y opciones etiquetadas según `Accept-Language`; 422 `param_renamed`,
  `param_removed`, `param_range`; formulario y ficha del motor con etiqueta y ayuda; OpenAPI + `gen:api`.
- Validación: backend `ruff format --check`, `ruff check`, `mypy`, `export_openapi.py --check` OK; `pytest` con el
  banco Docker arriba 1113 passed, 12 skipped, 1 fallo (revisión de Alembic esperada en `test_backup.py`,
  corregido: 7 passed) (`build/logs/w16_1_run1.txt`); `tests/integration/test_bench_engines.py` 11 passed;
  frontend format, lint, typecheck, 342 tests y build OK; `zensical build --strict` sin incidencias.
- No ejecutado: e2e de Playwright (necesita `docker compose up` con la imagen nueva).
- «Seguir con W-16.2»: plan añadido a `PLAN.md` (AUDIT_PLAN GO). W-16.2 `feat(frontend): formulario de conexión por
  grupos`: un `Fieldset` por grupo de util_bbdd (`pool` = «Rendimiento (carga y volcado en paralelo)»), avanzados
  en un acordeón por grupo, contraseña en el grupo del parámetro `secret`; `one_of` como `SegmentedControl` (Oracle:
  servicio por defecto, solo se envía el elegido); `applies_when` oculta el campo o quita opciones; `requires` en
  Zod; unidades como sufijo y en la ayuda. Tests: `connectionSchema.test.ts` (5) y formulario de Oracle en
  `connections.test.tsx`; frontend format, lint, typecheck, 348 tests y build OK. Sin cambios de API ni backend.
- «Seguir con W-16.3»: plan añadido a `PLAN.md` (AUDIT_PLAN GO). W-16.3 `feat: readiness en el idioma del usuario,
  por categorías y propósito`: `readiness_task(locale)` con `current_lang()`; hallazgos con `code`, `check`,
  `category` y `purposes`; `ReadinessOut.reason` (código `READINESS_*`) y `detail` = texto de util_bbdd en el idioma
  de la petición; nuevo `GET /api/v1/engines/{db_type}/readiness-checks` (`readiness_catalog`, cacheado por motor e
  idioma). Frontend: informe agrupado por categoría con filtro «Para qué la usas» (en cliente, sin reconectar) y
  sección «Preparar la base de datos» en la ficha del motor; claves de consulta del catálogo con el idioma.
  Backend ruff, mypy, contrato y pytest con banco 1116 passed / 12 skipped (`build/logs/w16_3_run1.txt`, incluye
  readiness real es/en en los 5 motores); frontend format, lint, typecheck, 349 tests y build OK.
- «Seguir con W-16.4»: plan añadido a `PLAN.md` (AUDIT_PLAN GO). W-16.4 `docs: conexiones y preparación de la base
  de datos por motor`: `docs/guides/conexiones.md` (bloques, reglas, notas por motor con los nombres de util_bbdd 8,
  «Parámetros renombrados en la 3.0.0», readiness por categoría y propósito, «Preparar la base de datos»),
  `deployment.md` (`oracle_client_mode`, `driver`/`odbc_driver`), ayuda es/en de conexiones y notas 3.0.0 en
  ADR-004. `zensical build --strict` sin incidencias (`build/logs/w16_4_docs.txt`); tests de la ayuda (11) OK.
- «Ejecutar los e2e»: imagen de la rama en un compose aislado (`-p ubw-e2e`, 127.0.0.1:18080, volúmenes propios;
  la instancia 2.13.2 del usuario no se tocó) con el bench PostgreSQL + MySQL. Primera pasada 22/24: dos selectores
  de `connections.spec.ts` ambiguos con la UI nueva (`tls_mode` también en la ayuda; una tabla por categoría).
  Ajustados (y ahora comprueban «Preparar la base de datos» y el filtro de uso): **24/24** (`build/logs/w16_e2e_run3.txt`).
  Compose, volúmenes e imagen `e2e` borrados después.

## Artefactos generados

| Artefacto | Ruta | Estado |
|---|---|---|
| PLAN + AUDIT_PLAN | `.ai/sessions/2026-12-15-util-bbdd-8/PLAN.md` | aprobado |
| Migración | `backend/alembic/versions/0018_conn_params_util_bbdd_8.py` | completado |
| Contrato | `openapi/openapi.json`, `frontend/src/api/schema.d.ts` | regenerado |

## Directrices para Futuras IAs
- **[migraciones]**: `0018` lleva una copia literal de `util_bbdd.connection.migrate_params` 8.0.0 (notas solo con
  su `code`); `tests/unit/test_conn_params_migration.py` la compara con `migrate_conn_params` y con
  `RENAMED`/`REMOVED`. Si util_bbdd cambia el mapa en otra MAJOR, se escribe una migración nueva, no se edita 0018.
- **[catálogo]**: los tipos de util_bbdd 8 (`str/enum/int/float/bool/dict`) se traducen en `catalog._TYPES` al
  vocabulario de la web (`string/integer/float/boolean/object`); `enum` es `string` con `options` `{value, label}`.
- **[idioma]**: `engine_detail(db_type, lang)` está cacheada por motor e idioma; la fachada `domain/engines` pasa
  `current_lang()`. La validación de conexiones no depende del idioma.
- **[nombres 7.x]**: `catalog.legacy_param` (vía `migrate_params.renamed_to/is_removed`) da el 422
  `connections.param_renamed`/`param_removed`; no hay alias en tiempo de ejecución.
- **[formulario]**: las reglas de util_bbdd se evalúan en el cliente con `whenMatches` (valor efectivo = escrito o
  `default`; igual, lista o `*`), igual que `ParamRule`; la elección de cada `one_of` vive en `choices` (clave =
  posición de la regla en `engine.rules`) y los parámetros ocultos no se envían. El servidor sigue validando.
- **[e2e]**: en Windows, `COMPOSE_FILE` necesita `COMPOSE_PATH_SEPARATOR=";"`; un proyecto compose aparte
  (`COMPOSE_PROJECT_NAME`, `UBW_PORT`, `UBW_TAG`) permite la E2E sin tocar la instancia local. El `SegmentedControl`
  de Mantine oculta el radio: en Playwright se pulsa su `label`.
- **[tests]**: con `UTIL_BBDD_BENCH_PASSWORD` definida, `pytest` incluye `tests/integration`; con el banco parado da
  ~108 fallos de conexión que no son regresiones.

## Veredicto final
Veredicto: GO (AUDIT_CODE)
Pendientes al cierre:
- Push de `feat/util-bbdd-8`, PR a `develop`, etiqueta `v3.0.0` y release de GitHub (no pedidos aún).
- VERSION: `release: v3.0.0` (MAJOR): versión en `backend/app/__init__.py`, `pyproject.toml`, `uv.lock`,
  `package.json`, `package-lock.json` y `openapi.json`; CHANGELOG 3.0.0; G77-G82 resueltos en `UTIL_BBDD_GAPS.md`;
  revisión `0018` y vuelta atrás en `deployment.md`. Validación: ruff, mypy, contrato, 349 tests del frontend,
  `zensical build --strict`, tests de versión y migración (26); la suite completa con bench (1116) y la E2E (24/24)
  se ejecutaron en W-16.3 y tras W-16.4, sin cambios de código después.
