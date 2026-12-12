# TRACEABILITY

## Session metadata
- id: 2026-12-12-parametros-readiness
- fecha: 2026-12-12
- rama: `feat/carga-w15` (desde `chore/util-bbdd-7.2.1`; local, sin push)
- skill: new_feature (PLAN + AUDIT_PLAN) con huecos de util_bbdd → IMPLEMENT de la Entrega A → AUDIT_CODE → VERSION
- fase: cerrada para la Entrega A (web 2.15.0); B (util_bbdd 8.0.0, ola 14) y C (web 3.0.0) pendientes

## Prompt issued
«Revisión parámetros de los motores […] se puede romper el API, pero debe ser muy usable y directo para quien lo usa.
Readiness del motor […] ver los últimos cambios que pedía comprobaciones en bulk, puede buscar información en
internet. W-15.1 […] y W-15.2 […], pendientes en la web. Plan y audit_plan de todo».

## Context supplied
- `CLAUDE.md`, `.github/SHARED_INSTRUCTIONS.md`, `.github/prompts/new_feature.prompt.md`, `.claude/commands/new-feature.md`
- `.ai/sessions/2026-12-11-rendimiento-carga/{PLAN,TRACEABILITY}.md`, `docs/plan/{UTIL_BBDD_GAPS,UTIL_BBDD_GAPS_PLAN}.md`
- Web: `backend/app/integrations/util_bbdd/{catalog,probe,bulk}.py`, `backend/app/api/v1/{connections,schemas_bulk}.py`,
  `backend/app/domain/runs/operations.py`, `frontend/src/features/connections/{ConnectionFormPage.tsx,connectionSchema.ts,
  ConnectionDetailPage.tsx}`
- util_bbdd 7.2.1 (solo lectura): `data/database_types.json`, `connection/{builder,params,performance_advisor,_advisory}.py`,
  validadores `connection/*/_variables.py` y `mariadb/_readiness.py`, `factory/_pool_policy.py`,
  `bulk/{_models,crud}.py`, `bulk/_execution/{staging_update,parallel_loader}.py`,
  `.ai/sessions/2026-12-11-ola13-carga-bulk/{PLAN_AUDIT_PLAN,TRACEABILITY}.md`
- Documentación externa: PostgreSQL «Populating a Database», MySQL «Bulk Data Loading for InnoDB Tables», Microsoft
  Learn «Prerequisites for Minimal Logging in Bulk Import», python-oracledb «Batch Statement and Bulk Copy Operations»

## AI output summary
- Aprobación del usuario: «Sí, las recomendadas» (D16-1 a D16-8 con su recomendación).
- [PLAN.md](PLAN.md): situación verificada (P1–P6 de parámetros, R1–R4 del readiness, firmas de 7.2.1 para W-15),
  diseño (vocabulario canónico, `get_connection_spec`, readiness con `locale`/`category`/`purposes` y comprobaciones
  de escritura por motor, W-15.1 y W-15.2), huecos G77–G82, entregas A (web 2.15.0), B (util_bbdd 8.0.0, ola 14) y
  C (web 3.0.0), tests, AUDIT_PLAN y decisiones D16-1 a D16-8.

## Artefactos generados

| Artefacto | Ruta | Estado |
|---|---|---|
| REQUEST | `.ai/sessions/2026-12-12-parametros-readiness/00_REQUEST.md` | emitido |
| PLAN + AUDIT_PLAN | `.ai/sessions/2026-12-12-parametros-readiness/PLAN.md` | aprobado (recomendadas) |
| G77–G82, Grupo 14 | `docs/plan/UTIL_BBDD_GAPS{,_PLAN}.md` | b19778b |
| W-15.1 aviso del UPDATE | `integrations/util_bbdd/bulk.py` (`_update_hint`), `BulkPreviewViewer.tsx` | 6f2003b |
| W-15.2 índices desactivados | `domain/runs/{operations,bulks}.py`, `integrations/util_bbdd/bulk.py`, `jobs/operations/bulk.py`, `BulkTab.tsx`, `BulkPreviewViewer.tsx`, `BulkResultView.tsx`, ADR-010 | 21f3fd5 |
| Guía y ayuda | `docs/guides/carga.md`, `docs/help/{es,en}/carga.md`, GAPS G71/G72 | 3643e94 |
| Banco de integración | `backend/tests/integration/test_bench_bulk.py` (2 tests × 5 motores) | release |
| Cierre 2.15.0 | CHANGELOG, versiones, esta TRACEABILITY | release |

## Directrices para Futuras IAs
- **[conexiones]**: la web abre siempre `use_pool=False`, pero `get_sqlalchemy_engine()` aplica `pool_size`,
  `max_overflow`, `pool_timeout` y `pool_recycle` al pool del Engine (`factory/_pool_policy.py`), que usan la carga y
  el volcado paralelos: esos cuatro sí importan en la web.
- **[readiness]**: `finding.recommendation` está siempre en español; la traducción (`recommendation_in`) necesita un
  `Translator` de `util_bbdd._core.i18n` (privado): no importarlo desde la web, pedirlo como hueco (G80).
- **[bulk/W-15]**: `BulkCrud.preview(count_matches=False)` ya devuelve `update_strategy` en 7.2.x; `disable_indexes`
  solo existe en `bulk_insert_from_chunks` (y en `ParallelOptions`, más lento con varios hilos), no en `*_from_df`.

- **[bulk/W-15.2]**: los índices se desactivan solo en `bulk_insert_from_chunks(disable_indexes="secondary")`: la
  opción se valida en `BulkPreviewParams` (insert y sin «Paralelo») y la carga exige `accept_index_ddl` en
  `check_apply` (regla 6: es DDL en el destino). El resultado por índice sale de `crud.last_maintenance_result`.
- **[bulk/W-15.2]**: en MySQL/MariaDB InnoDB util_bbdd no toca los índices en la carga atómica (`DROP INDEX`
  confirmaría la transacción) y en SQLite no lo admite: la vista previa da `indexes_no_effect` en vez de ocultar la
  opción. En Oracle el DDL confirma: `sql/reconstruir_indices.sql` se escribe **antes** de cargar porque un subproceso
  muerto por el límite de tiempo deja los índices `UNUSABLE` y util_bbdd no llega a reconstruirlos.
- **[tests]**: con `UTIL_BBDD_BENCH_PASSWORD` en el entorno, `pytest` sin `-m` también ejecuta `tests/integration`
  contra los contenedores bench; no lances a la vez otro `pytest -m integration` (se pisan las tablas `ubw_it_*`).
- **[docs]**: un encabezado con tilde («Índices…») genera en Zensical el ancla `índices-…`; para enlazar con
  `#indices-…` añade antes un `<a id="…"></a>`.

## Veredicto final
Veredicto: **GO** para la Entrega A (web 2.15.0). AUDIT_CODE sin hallazgos bloqueantes: la opción solo llega a
util_bbdd por la carga atómica por bloques, la regla 6 gana `accept_index_ddl` (comprobado en `check_apply`, también en
el worker), los errores por índice salen saneados (`_clean`) y el contrato está al día.

Validación:
- Backend: ruff format/check, mypy (143 ficheros), `export_openapi.py --check`; pytest 1093 passed, 12 skipped, 1
  fallo de integración (`test_graph_of_the_parent_table[oracle]`) por correr a la vez que el banco de la carga; en
  solitario pasa (25 passed con `test_bench_bulk.py` en los 5 motores, incluidos los 2 tests nuevos de W-15.2).
- Frontend: format, lint, typecheck, 342 tests, build. Docs: `zensical build --strict` sin avisos.

Pendientes al cierre:
- Push de `feat/carga-w15` y PR a `develop` (a petición del usuario).
- Entrega B: util_bbdd 8.0.0 (ola 14) en su sesión, con PLAN + AUDIT_PLAN escritos y a la espera de D14-1 a D14-8.
- Entrega C: web 3.0.0 (W-16.0..4) tras la 8.0.0.
