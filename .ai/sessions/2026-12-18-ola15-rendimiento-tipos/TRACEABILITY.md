# TRACEABILITY

## Session metadata
- id: 2026-12-18-ola15-rendimiento-tipos
- fecha: 2026-12-18 (cierre 2026-12-20)
- rama: `feat/ola15-rendimiento-tipos` (desde `develop` `8370766`, 3.2.2), fusionada en `develop`
- skill: new_feature, coordinada desde util_bbdd
- fase: PLAN + AUDIT_PLAN + IMPLEMENT + VERSION

## Prompt issued
Coordinada desde util_bbdd: `../../../../util_bbdd/.ai/sessions/2026-12-18-ola15-rendimiento-tipos/00_REQUEST.md`.

## Context supplied
- Plan maestro: `../../../../util_bbdd/.ai/sessions/2026-12-18-ola15-rendimiento-tipos/PLAN_AUDIT_PLAN.md`
- Parte web: `PLAN.md` de esta carpeta

## AI output summary
- Parte A (util_bbdd 9.0.1): W-A1 `0ce5895` (IDENTITY de Oracle), W-A2 `3c4cdec` (`run_dump` sin `COUNT(*)`
  repetidos), W-A3 `73c774e` (sin conexión directa), W-A4 `84ed3ec` (recuentos en paralelo), W-A5 `5b76213` y
  `35d8946` (límite de 6 h), W-A7 `102458d` (hashes una vez), W-A6 `ff426c3` (opciones de rendimiento del volcado).
- Parte B (util_bbdd 9.1.0): W-B0 `e0e4a7f` (fijación), W-B1 `44e7003`, W-B2 `fc15a56`, W-B3 `8035af4`, W-B4
  `97db5f2`, W-B5 `f8d3c9a`, W-B6 `1e08ace`, W-B7 `c5f8ee3`.
- Release **3.3.0** `0e197e1`. Verificación con el wheel publicado: backend 1093 passed, 111 skipped; integración 99
  passed; frontend 361 tests, `build`, `format:check`, `lint` y `typecheck`; `zensical build --strict`.
- Continuación: util_bbdd 9.1.1 fijada en `36bd4bf` y release **3.3.1** `8a7bcee` (2026-12-20).
- Detalle de mediciones, decisiones y hallazgos: trazabilidad de util_bbdd
  (`../../../../util_bbdd/.ai/sessions/2026-12-18-ola15-rendimiento-tipos/TRACEABILITY.md`).

## Artefactos generados

| Artefacto | Ruta | Estado |
|---|---|---|
| PLAN (parte web) | `.ai/sessions/2026-12-18-ola15-rendimiento-tipos/PLAN.md` | aprobado y ejecutado |
| IMPLEMENT | `backend/…` · `frontend/…` (commits de arriba) | completado |
| VERSION | `CHANGELOG.md` 3.3.0 | publicada |

## Directrices para Futuras IAs
- **[banco/limpieza]**: los benchmarks de util_bbdd dejan tablas y vistas `zz_*` en los esquemas del banco; bórralas
  antes de `pytest tests/integration` (los tests de migración las meten en sus planes).
- **[commits/separación]**: no repartir fragmentos con `git apply --cached --unidiff-zero` entre historias que tocan
  los mismos ficheros; reconstruir cada fichero desde su versión completa y regenerar el contrato.

## Veredicto final
Veredicto: CLOSED
Pendientes al cierre:
- Lo aplazado (W-07, W-11, W-12) sigue en la ola 16: `../2026-12-19-ola16-plan-migracion-tipos/PLAN.md`.
