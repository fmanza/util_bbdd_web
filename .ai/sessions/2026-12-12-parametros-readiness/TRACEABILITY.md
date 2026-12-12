# TRACEABILITY

## Session metadata
- id: 2026-12-12-parametros-readiness
- fecha: 2026-12-12
- rama: `chore/util-bbdd-7.2.1` (sin cambios de código)
- skill: new_feature (PLAN + AUDIT_PLAN) con huecos de util_bbdd
- fase: análisis → PLAN + AUDIT_PLAN (GO_CONDICIONAL) → pendiente de decisiones D16-1 a D16-8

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
- [PLAN.md](PLAN.md): situación verificada (P1–P6 de parámetros, R1–R4 del readiness, firmas de 7.2.1 para W-15),
  diseño (vocabulario canónico, `get_connection_spec`, readiness con `locale`/`category`/`purposes` y comprobaciones
  de escritura por motor, W-15.1 y W-15.2), huecos G77–G82, entregas A (web 2.15.0), B (util_bbdd 8.0.0, ola 14) y
  C (web 3.0.0), tests, AUDIT_PLAN y decisiones D16-1 a D16-8.

## Artefactos generados

| Artefacto | Ruta | Estado |
|---|---|---|
| REQUEST | `.ai/sessions/2026-12-12-parametros-readiness/00_REQUEST.md` | emitido |
| PLAN + AUDIT_PLAN | `.ai/sessions/2026-12-12-parametros-readiness/PLAN.md` | pendiente de aprobación |

## Directrices para Futuras IAs
- **[conexiones]**: la web abre siempre `use_pool=False`, pero `get_sqlalchemy_engine()` aplica `pool_size`,
  `max_overflow`, `pool_timeout` y `pool_recycle` al pool del Engine (`factory/_pool_policy.py`), que usan la carga y
  el volcado paralelos: esos cuatro sí importan en la web.
- **[readiness]**: `finding.recommendation` está siempre en español; la traducción (`recommendation_in`) necesita un
  `Translator` de `util_bbdd._core.i18n` (privado): no importarlo desde la web, pedirlo como hueco (G80).
- **[bulk/W-15]**: `BulkCrud.preview(count_matches=False)` ya devuelve `update_strategy` en 7.2.x; `disable_indexes`
  solo existe en `bulk_insert_from_chunks` (y en `ParallelOptions`, más lento con varios hilos), no en `*_from_df`.

## Veredicto final
Veredicto: **GO_CONDICIONAL** (decisiones D16-1 a D16-8).
Pendientes al cierre:
- Respuesta del usuario a D16-1 … D16-8; después, IMPLEMENT de la Entrega A en una rama propia.
- Al aprobar: G77–G82 y el Grupo 14 en `docs/plan/UTIL_BBDD_GAPS{,_PLAN}.md`; sesión de la ola 14 en util_bbdd.
